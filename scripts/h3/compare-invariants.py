#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare H3 production-invariant captures without printing their content.

The capture directory contains production addressing and is private.  This
tool prints only file names and a PASS/FAIL verdict, so its output is safe to
publish.  Dynamic fields (route lifetimes, firewall counters, BGP uptime and
message counters, process IDs) are normalized away; the candidate module is
excluded from the module-set comparison because its presence is expected.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path

INFORMATIONAL = {"taint", "module_state", "resources", "SHA256SUMS",
                 "h3_netns", "h3_links"}
REQUIRED = {"identity", "config_hash", "routes4", "routes6", "rules4", "rules6",
            "links", "addrs4", "addrs6", "netns", "tunsrc", "sysctls",
            "firewall4", "firewall6", "bgp", "vxlan", "modules",
            "frr_processes"}
NONEMPTY = {"identity", "config_hash", "links", "sysctls", "bgp",
            "firewall4", "firewall6", "modules", "frr_processes"}
CANDIDATE = "srv6_core"


def normalize_routes(text: str) -> str:
    text = re.sub(r" expires \d+sec", "", text)
    text = re.sub(r" preferred \d+sec", "", text)
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def normalize_addrs(text: str) -> str:
    text = re.sub(r" valid_lft \d+sec", "", text)
    text = re.sub(r" preferred_lft \d+sec", "", text)
    text = re.sub(r" valid_lft forever", "", text)
    text = re.sub(r" preferred_lft forever", "", text)
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def normalize_firewall(text: str) -> str:
    lines = []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        line = re.sub(r"^\[[0-9]+:[0-9]+\] ", "", line)
        # iptables-save prints dynamic packet/byte counters on the chain
        # policy lines (`:INPUT ACCEPT [n:n]`) and, with -c, on rules.
        line = re.sub(r" \[[0-9]+:[0-9]+\]$", "", line)
        line = re.sub(r" \[[0-9]+:[0-9]+\] ", " ", line)
        line = line.rstrip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def normalize_vxlan(text: str) -> str:
    # EdgeOS 4.14 `ip -d link show type vxlan` reports several uninitialised
    # or dynamic fields (promiscuity, vxlan id, dstport, ageing, queue/GSO
    # numbers).  Keep the interface identity, MTU/state, MAC, remote/local
    # address, alias and flags; normalise only the garbage/dynamic numbers.
    patterns = (
        (r" promiscuity [0-9]+", ""),
        (r" vxlan id [0-9]+", " vxlan id <dynamic>"),
        (r" dstport [0-9]+", " dstport <dynamic>"),
        (r" ageing [0-9]+", " ageing <dynamic>"),
        (r" srcport [0-9]+ [0-9]+", " srcport <dynamic>"),
        (r" numtxqueues [0-9]+", " numtxqueues <dynamic>"),
        (r" numrxqueues [0-9]+", " numrxqueues <dynamic>"),
        (r" gso_max_size [0-9]+", " gso_max_size <dynamic>"),
        (r" gso_max_segs [0-9]+", " gso_max_segs <dynamic>"),
    )
    for pattern, replacement in patterns:
        text = re.sub(pattern, replacement, text)
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def normalize_modules(text: str) -> str:
    names = {line.strip() for line in text.splitlines() if line.strip()}
    names.discard(CANDIDATE)
    return "\n".join(sorted(names))


def normalize_bgp(text: str) -> str:
    """Reduce a BGP summary to neighbour + adjacency state.

    The last field is the state or the received-prefix count.  A numeric count
    means Established; every text state is a non-established adjacency and is
    folded to ``Down``.  A configured-but-never-established neighbour churns
    between Connect and Active as FRR retries, which is not a production
    change.  Uptime, message counters, table versions and queue depths are
    dropped.
    """
    entries = set()
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            neighbor = ipaddress.ip_address(parts[0])
        except ValueError:
            continue
        state = "Established" if parts[-1].isdigit() else "Down"
        entries.add(f"{neighbor} {state}")
    if not entries and text.strip():
        return text.strip()
    return "\n".join(sorted(entries))


def normalize_frr_procs(text: str) -> str:
    names = set()
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        name = Path(parts[-1]).name
        if name:
            names.add(name)
    return "\n".join(sorted(names))


NORMALIZERS = {
    "routes4": normalize_routes,
    "routes6": normalize_routes,
    "addrs4": normalize_addrs,
    "addrs6": normalize_addrs,
    "firewall4": normalize_firewall,
    "firewall6": normalize_firewall,
    "modules": normalize_modules,
    "bgp": normalize_bgp,
    "frr_processes": normalize_frr_procs,
    "vxlan": normalize_vxlan,
}


def normalized(directory: Path, name: str) -> str:
    path = directory / name
    text = path.read_text(encoding="utf-8", errors="replace")
    return NORMALIZERS.get(name, lambda value: value.strip())(text)


def compare(baseline: Path, candidate: Path) -> dict:
    base_files = {p.name for p in baseline.iterdir() if p.is_file()}
    cand_files = {p.name for p in candidate.iterdir() if p.is_file()}
    missing = sorted(REQUIRED - base_files) + sorted(REQUIRED - cand_files)
    unavailable = []
    for name in sorted(REQUIRED & base_files & cand_files):
        text = (baseline / name).read_text(encoding="utf-8", errors="replace")
        other = (candidate / name).read_text(encoding="utf-8", errors="replace")
        if text.lstrip().startswith("UNAVAILABLE") or other.lstrip().startswith("UNAVAILABLE"):
            unavailable.append(name)
        elif name in NONEMPTY and (not text.strip() or not other.strip()):
            unavailable.append(name)
    names = sorted(
        name for name in base_files & cand_files
        if name not in INFORMATIONAL and name not in REQUIRED
    )
    changed = []
    for name in names:
        if normalized(baseline, name) != normalized(candidate, name):
            changed.append(name)
    # Required files are compared too; they were excluded above only so that
    # missing/unavailable detection can run first.
    for name in sorted(REQUIRED & base_files & cand_files):
        if name not in unavailable and normalized(baseline, name) != normalized(candidate, name):
            changed.append(name)
    changed = sorted(set(changed))
    extras = sorted(
        name for name in cand_files - base_files
        if name not in INFORMATIONAL
    )
    return {"changed": changed, "missing": missing, "unavailable": unavailable,
            "extras": extras}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline", type=Path)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if not args.baseline.is_dir() or not args.candidate.is_dir():
        print("INVARIANTS ERROR missing capture directory", file=sys.stderr)
        return 2
    result = compare(args.baseline, args.candidate)
    ok = (not result["changed"] and not result["missing"]
          and not result["unavailable"] and not result["extras"])
    if args.json:
        print(json.dumps({"pass": ok, **result}, indent=2))
    elif ok:
        print("INVARIANTS PASS")
    else:
        detail = []
        if result["changed"]:
            detail.append("changed=" + ",".join(result["changed"]))
        if result["missing"]:
            detail.append("missing=" + ",".join(result["missing"]))
        if result["unavailable"]:
            detail.append("unavailable=" + ",".join(result["unavailable"]))
        if result["extras"]:
            detail.append("extras=" + ",".join(result["extras"]))
        print("INVARIANTS FAIL " + " ".join(detail))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
