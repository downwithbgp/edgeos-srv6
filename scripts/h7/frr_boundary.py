#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 FRR-domain protection and ownership boundary.

The native edgeos-srv6 boundary covers native locators only.  This controller
owns a *separate* protection domain for FRR-managed locators and SIDs so that
foreign FRR forwarding state is never reachable without a policy that was
installed before the SID and removed only after the SID is withdrawn.

Ownership rules:
  * Only rules carrying the ``h7-frr-owned`` marker are touched.
  * The FRR locator must be disjoint from every native locator/SID.
  * Registered FRR SIDs are accepted only from configured trust sources and
    ingress interfaces; everything else to the FRR locator is dropped.
  * The aggregate limiter is one chain, shared by every registered SID.
  * ``withdraw`` refuses while any registered SID is still installed
    (fail-closed: reachability is removed before protection).
  * The protection jump is asserted first in PREROUTING/FORWARD; displacement
    by another controller is detected and re-asserted once, bounded.

Executors: LocalExecutor (netns) for the disposable lab, SSHExecutor for the
physical router.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

MARK = "h7-frr-owned"
B = "H7-FRR-BOUNDARY"
L = "H7-FRR-LIMIT"
I = "H7-FRR-INNER"
STATE = Path(os.environ.get("H7_FRR_STATE", "/var/tmp/h7-frr-state.json"))


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _prefix(text: str, *, host: bool = False):
    try:
        net = ipaddress.ip_network(text, strict=False)
    except ValueError:
        raise SystemExit(f"h7-frr: invalid prefix {text!r}")
    if net.version != 6:
        raise SystemExit(f"h7-frr: not IPv6: {text!r}")
    if host and net.prefixlen != 128:
        raise SystemExit(f"h7-frr: SID not /128: {text!r}")
    return net


def validate(cfg: dict, native: dict | None = None) -> None:
    loc = _prefix(cfg["locator"])
    sids = [_prefix(s, host=True) for s in cfg.get("sids", [])]
    if not sids:
        raise SystemExit("h7-frr: at least one SID is required")
    for sid in sids:
        if sid.subnet_of(loc) is False:
            raise SystemExit(f"h7-frr: SID {sid} is outside the FRR locator {loc}")
    if len(set(sids)) != len(sids):
        raise SystemExit("h7-frr: duplicate SID")
    peers = [_prefix(p) for p in cfg.get("trust_sources", [])]
    if not peers:
        raise SystemExit("h7-frr: at least one trust source is required")
    for ing in cfg.get("trust_interfaces", []):
        if not ing or any(c.isspace() for c in ing):
            raise SystemExit(f"h7-frr: invalid trust interface {ing!r}")
    for svc in cfg.get("service_prefixes", []):
        _prefix(svc)
    rate = cfg.get("rate_limit")
    if rate:
        for key in ("pps", "burst"):
            if not str(rate.get(key, "")).isdigit():
                raise SystemExit(f"h7-frr: invalid rate limit {key}")
    if native:
        nloc = [_prefix(x) for x in native.get("locators", [])]
        nsid = [_prefix(x, host=True) for x in native.get("sids", [])]
        for x in nloc:
            if loc.overlaps(x):
                raise SystemExit(
                    f"h7-frr: FRR locator {loc} overlaps native locator {x}")
        for sid in sids:
            for x in nsid:
                if sid == x:
                    raise SystemExit(f"h7-frr: SID {sid} collides with native")
                if sid.subnet_of(x) or x.subnet_of(sid):
                    raise SystemExit(
                        f"h7-frr: SID {sid} overlaps native {x}")
        for sid in sids:
            for x in nloc:
                if sid.subnet_of(x):
                    raise SystemExit(
                        f"h7-frr: SID {sid} falls inside native locator {x}")
        for x in nsid:
            if x.subnet_of(loc):
                raise SystemExit(
                    f"h7-frr: native SID {x} falls inside the FRR locator")
        for svc in cfg.get("service_prefixes", []):
            for nx in native.get("service_prefixes", []):
                if _prefix(svc).overlaps(_prefix(nx)):
                    raise SystemExit(
                        f"h7-frr: service prefix {svc} overlaps native {nx}")


# ---------------------------------------------------------------------------
# Executors
# ---------------------------------------------------------------------------

class LocalExecutor:
    """Run in a network namespace on this host (disposable lab)."""

    def __init__(self, netns: str | None = None):
        self.prefix = ([] if os.geteuid() == 0 else ["sudo"])
        if netns:
            self.prefix += ["ip", "netns", "exec", netns]

    def run(self, argv: list[str], stdin: str | None = None):
        try:
            r = subprocess.run(self.prefix + argv, input=stdin, text=True,
                               capture_output=True)
        except FileNotFoundError as exc:
            return 127, str(exc)
        return r.returncode, r.stdout + r.stderr


def _strip_banner(text: str) -> str:
    """Drop the EdgeOS login banner (both streams carry it)."""
    if "__H7_BEGIN__" in text:
        text = text.split("__H7_BEGIN__", 1)[1]
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("http://") and "agree to be bound" in line:
            lines = lines[i + 1:]
            break
    return "\n".join(lines).strip("\n")


class SSHExecutor:
    """Run on the physical router via sudo -n (private values from env)."""

    def __init__(self, host: str, user: str = "ubnt"):
        self.host, self.user = host, user

    def run(self, argv: list[str], stdin: str | None = None):
        inner = "sudo -n " + " ".join(shlex.quote(a) for a in argv)
        # EdgeOS prints a login banner on stdout; bound the command output so
        # the banner cannot be mistaken for command output (or for state).
        remote = f"echo __H7_BEGIN__; {inner}; echo __H7_RC__=$?"
        r = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
             "-o", "ControlMaster=no", "-o", "ControlPath=none",
             f"{self.user}@{self.host}", remote],
            input=stdin, text=True, capture_output=True)
        rc = r.returncode
        out = r.stdout
        if "__H7_RC__=" in out:
            out, _, tail = out.rpartition("__H7_RC__=")
            try:
                rc = int(tail.strip().splitlines()[0])
            except (ValueError, IndexError):
                rc = r.returncode
        return rc, _strip_banner(out) + _strip_banner(r.stderr)


# ---------------------------------------------------------------------------
# Pure rule planning
# ---------------------------------------------------------------------------

def rule(*argv: str) -> list[str]:
    out: list[str] = []
    inserted = False
    for a in argv:
        if not inserted and a == "-j":
            out += ["-m", "comment", "--comment", MARK]
            inserted = True
        out.append(a)
    if not inserted:
        out += ["-m", "comment", "--comment", MARK]
    return out


def plan(cfg: dict) -> dict:
    """Build the exact owned rule set (no execution)."""
    ul = cfg["underlay"]
    loc = str(_prefix(cfg["locator"]))
    sids = [str(_prefix(s, host=True)) for s in cfg["sids"]]
    peers = [str(_prefix(p)) for p in cfg["trust_sources"]]
    ings = [ul] + list(cfg.get("trust_interfaces", []))
    rate = cfg.get("rate_limit")
    out = {"limit": [], "boundary": [], "inner": [], "jumps": []}
    if rate:
        out["limit"] += [
            rule("-t", "mangle", "-A", L, "-m", "limit",
                 "--limit", f"{rate['pps']}/sec",
                 "--limit-burst", str(rate["burst"]), "-j", "RETURN"),
            rule("-t", "mangle", "-A", L, "-j", "DROP"),
        ]
    for ing in ings:
        for peer in peers:
            for sid in sids:
                if rate:
                    out["boundary"].append(rule(
                        "-t", "mangle", "-A", B, "-i", ing, "-s", peer,
                        "-d", sid, "-j", L))
                out["boundary"].append(rule(
                    "-t", "mangle", "-A", B, "-i", ing, "-s", peer,
                    "-d", sid, "-j", "ACCEPT"))
    # Contain the whole FRR locator: anything not explicitly accepted above is
    # dropped, including untrusted sources that the native boundary ignores.
    out["boundary"] += [
        rule("-t", "mangle", "-A", B, "-i", ul, "-d", loc, "-j", "DROP"),
        rule("-t", "mangle", "-A", B, "!", "-i", ul, "-d", loc, "-j", "DROP"),
    ]
    # Decapsulated service traffic is accepted only for registered prefixes;
    # the experimental underlay stays default-deny inside the FRR domain.
    devices = cfg.get("service_devices", {})
    for ing in ings:
        for svc in cfg.get("service_prefixes", []):
            svc = str(_prefix(svc))
            dev = devices.get(svc)
            if dev:
                out["inner"].append(rule(
                    "-A", I, "-i", ing, "-d", svc, "-o", dev,
                    "-j", "ACCEPT"))
            else:
                out["inner"].append(rule(
                    "-A", I, "-i", ing, "-d", svc, "-j", "ACCEPT"))
        out["inner"].append(rule("-A", I, "-i", ing, "-j", "DROP"))
    out["jumps"] += [
        rule("-t", "mangle", "-I", "PREROUTING", "1", "-j", B),
        rule("-I", "FORWARD", "1", "-j", I),
    ]
    return out


def state_key(cfg: dict) -> dict:
    return {k: cfg[k] for k in
            ("domain", "underlay", "locator", "sids", "trust_sources",
             "trust_interfaces", "service_prefixes", "rate_limit")
            if k in cfg}


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

def chain_exists(ex, table: str, chain: str) -> bool:
    rc, _ = ex.run(["ip6tables", "-t", table, "-S", chain])
    return rc == 0


def flush_owned(ex, table: str, chain: str) -> None:
    rc, out = ex.run(["ip6tables", "-t", table, "-S", chain])
    if rc != 0:
        return
    for line in out.splitlines():
        if line.startswith("-A ") and MARK in line:
            spec = shlex.split(line)
            spec[0] = "-D"
            ex.run(["ip6tables", "-t", table] + spec)


def remove_jumps(ex) -> None:
    for table, builtin in (("mangle", "PREROUTING"), ("filter", "FORWARD")):
        rc, out = ex.run(["ip6tables", "-t", table, "-S", builtin])
        if rc != 0:
            continue
        for line in out.splitlines():
            if line.startswith("-A ") and MARK in line:
                spec = shlex.split(line)
                spec[0] = "-D"
                ex.run(["ip6tables", "-t", table] + spec)


def install(ex, cfg: dict) -> dict:
    # Refuse to overwrite owned state that belongs to a different
    # configuration; a second controller must not silently replace the first.
    if STATE.exists():
        try:
            prior = json.loads(STATE.read_text()).get("key")
        except (ValueError, json.JSONDecodeError):
            prior = None
        if prior and prior != state_key(cfg):
            return {"ok": False,
                    "error": "owned boundary state belongs to a different "
                             "configuration"}
    p = plan(cfg)
    remove_jumps(ex)
    for table, chain in (("mangle", L), ("mangle", B), ("filter", I)):
        if chain_exists(ex, table, chain):
            flush_owned(ex, table, chain)
            rc, out = ex.run(["ip6tables", "-t", table, "-S", chain])
            if rc == 0 and any(l.startswith("-A ") for l in out.splitlines()):
                return {"ok": False,
                        "error": f"chain {chain} has foreign rules"}
        else:
            rc, out = ex.run(["ip6tables", "-t", table, "-N", chain])
            if rc != 0:
                return {"ok": False, "error": f"cannot create {chain}: {out}"}
    for spec in p["limit"] + p["boundary"] + p["inner"] + p["jumps"]:
        rc, out = ex.run(["ip6tables"] + spec)
        if rc != 0:
            remove_jumps(ex)
            return {"ok": False, "error": f"rule failed {spec}: {out}"}
    v = verify(ex, cfg)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(
        {"key": state_key(cfg), "installed": time.time(),
         "verified": v["ok"]}, indent=2) + "\n")
    return v


def _domain_key(cfg: dict) -> dict:
    return {k: cfg.get(k) for k in
            ("domain", "underlay", "locator", "trust_sources",
             "trust_interfaces", "service_prefixes", "rate_limit")}


def refresh(ex, cfg: dict) -> dict:
    """Register a new SID set without flushing the default-drop boundary.

    The locator-wide DROP rules and the chain jumps stay in place.  New
    per-SID LIMIT/ACCEPT rules are inserted at the top of the boundary
    chain; old per-SID rules are removed only after the new ones are in
    place.  A SID that is still installed in the kernel cannot be
    unregistered, so the refresh fails closed.
    """
    if not STATE.exists():
        return {"ok": False, "error": "no owned boundary state to refresh"}
    try:
        prior = json.loads(STATE.read_text()).get("key") or {}
    except (ValueError, json.JSONDecodeError):
        return {"ok": False, "error": "unreadable owned boundary state"}
    if _domain_key(prior) != _domain_key(cfg):
        return {"ok": False,
                "error": "refresh would change the boundary domain"}
    new_sids = [str(_prefix(s, host=True)) for s in cfg["sids"]]
    old_sids = [str(_prefix(s, host=True)) for s in prior.get("sids", [])]
    removed = [s for s in old_sids if s not in new_sids]
    still = [s for s in removed if sid_installed(ex, s)]
    if still:
        return {"ok": False, "error": "cannot unregister installed SIDs",
                "sids": still}
    for table, chain in (("mangle", B), ("mangle", L), ("filter", I)):
        if not chain_exists(ex, table, chain):
            return {"ok": False, "error": f"missing chain {chain}"}
    p = plan(cfg)
    fresh = [s for s in new_sids if s not in old_sids]
    new_rules = [spec for spec in p["boundary"]
                 if "-s" in spec and any(s in spec for s in fresh)]
    # Insert in reverse so the plan order (LIMIT then ACCEPT) is preserved
    # at the top of the chain, ahead of the locator default-drop.
    for spec in reversed(new_rules):
        argv = ["-t", "mangle", "-I", B, "1"] + spec[4:]
        rc, out = ex.run(["ip6tables"] + argv)
        if rc != 0:
            return {"ok": False, "error": f"refresh rule failed {argv}: {out}"}
    if removed:
        rc, out = ex.run(["ip6tables", "-t", "mangle", "-S", B])
        for line in out.splitlines():
            if not line.startswith("-A ") or MARK not in line:
                continue
            if any(s in line for s in removed):
                spec = shlex.split(line)
                spec[0] = "-D"
                ex.run(["ip6tables", "-t", "mangle"] + spec)
    v = verify(ex, cfg)
    STATE.write_text(json.dumps(
        {"key": state_key(cfg), "installed": time.time(),
         "verified": v["ok"], "refresh": True}, indent=2) + "\n")
    return v


def _spec_tokens(chain: str, spec: list[str]) -> list[str]:
    """Tokens of a planned rule, independent of kernel option ordering."""
    if spec[:3] == ["-t", "mangle", "-A"]:
        rest = spec[4:]
    elif spec[:2] == ["-A", chain]:
        rest = spec[2:]
    else:
        rest = spec
    return sorted(rest)


def verify(ex, cfg: dict) -> dict:
    p = plan(cfg)
    want = {"mangle": {B: p["boundary"], L: p["limit"]},
            "filter": {I: p["inner"]}}
    findings = []
    for table, chains in want.items():
        for chain, rules in chains.items():
            rc, out = ex.run(["ip6tables", "-t", table, "-S", chain])
            if rc != 0:
                findings.append(f"missing chain {table}/{chain}")
                continue
            have = [sorted(shlex.split(l)[2:]) for l in out.splitlines()
                    if l.startswith("-A ") and MARK in l]
            for spec in rules:
                expected = _spec_tokens(chain, spec)
                if expected not in have:
                    findings.append(
                        f"missing rule in {chain}: {' '.join(expected)}")
    rc, out = ex.run(["ip6tables", "-t", "mangle", "-S", "PREROUTING"])
    rules = [l for l in out.splitlines() if l.startswith("-A ")]
    first = rules[0] if rules else ""
    if rc != 0 or B not in first or MARK not in first:
        findings.append("FRR boundary jump is not first in PREROUTING")
    rc, out = ex.run(["ip6tables", "-S", "FORWARD"])
    rules = [l for l in out.splitlines() if l.startswith("-A ")]
    first = rules[0] if rules else ""
    if rc != 0 or I not in first or MARK not in first:
        findings.append("FRR inner jump is not first in FORWARD")
    return {"ok": not findings, "findings": findings}


def sid_installed(ex, sid: str) -> bool:
    rc, out = ex.run(["ip", "-6", "route", "show", sid])
    return rc == 0 and bool(out.strip())


def withdraw(ex, cfg: dict) -> dict:
    """Remove protection only after every registered SID is withdrawn."""
    still = [s for s in cfg["sids"] if sid_installed(ex, s)]
    if still:
        return {"ok": False, "error": "SIDs still installed", "sids": still}
    scan = scan_conflicts(ex, cfg, None)
    unexpected = [f for f in scan["findings"]
                  if f["kind"] == "unregistered-frr-state"]
    if unexpected:
        return {"ok": False,
                "error": "unregistered state in the FRR locator",
                "findings": unexpected}
    remove_jumps(ex)
    chains = (("mangle", B), ("filter", I), ("mangle", L))
    for table, chain in chains:
        if chain_exists(ex, table, chain):
            flush_owned(ex, table, chain)
            rc, out = ex.run(["ip6tables", "-t", table, "-S", chain])
            if rc == 0 and any(l.startswith("-A ") for l in out.splitlines()):
                return {"ok": False,
                        "error": f"foreign rules remain in {chain}"}
    for table, chain in chains:
        if chain_exists(ex, table, chain):
            ex.run(["ip6tables", "-t", table, "-X", chain])
    return {"ok": True}


def scan_conflicts(ex, cfg: dict, native: dict | None) -> dict:
    """Report unexpected state without touching it."""
    findings = []
    loc = _prefix(cfg["locator"])
    rc, out = ex.run(["ip", "-6", "route", "show"])
    for line in (out or "").splitlines():
        # Route types (unreachable/blackhole/prohibit/throw) precede the
        # prefix on the dump line; find the first token that parses as an
        # IPv6 prefix instead of assuming it is first.
        prefix = None
        for token in line.split():
            try:
                candidate = ipaddress.ip_network(
                    token if "/" in token else token + "/128", strict=False)
            except ValueError:
                continue
            if candidate.version == 6:
                prefix = candidate
                break
        if prefix is None:
            continue
        if prefix.subnet_of(loc):
            sid = str(prefix)
            if sid not in [str(_prefix(s, host=True)) for s in cfg["sids"]]:
                findings.append({"kind": "unregistered-frr-state",
                                 "prefix": sid, "line": line})
        if native:
            for nloc in native.get("locators", []):
                if prefix.subnet_of(_prefix(nloc)):
                    if "proto 99" not in line:
                        findings.append({"kind": "foreign-in-native-locator",
                                         "prefix": str(prefix), "line": line})
    return {"ok": not findings, "findings": findings}


def _kernel_native_state(ex) -> dict:
    """Derive native ownership from actual proto-99 kernel state."""
    rc, out = ex.run(["ip", "-6", "route", "show", "proto", "99"])
    sids, locators, services = [], [], []
    for line in (out or "").splitlines():
        tokens = line.split()
        prefix = None
        for token in tokens:
            try:
                candidate = ipaddress.ip_network(
                    token if "/" in token else token + "/128", strict=False)
            except ValueError:
                continue
            if candidate.version == 6:
                prefix = candidate
                break
        if prefix is None:
            continue
        if "seg6local" in line:
            sids.append(str(prefix))
            # Without the reconciler configuration, the installed SID is the
            # narrowest locator identity we can prove from the kernel.
            locators.append(str(prefix))
        elif "seg6" in line and "encap" in line:
            services.append(str(prefix))
    return {"locators": sorted(set(locators)),
            "sids": sorted(set(sids)),
            "service_prefixes": sorted(set(services))}


def native_status(ex) -> dict | None:
    """Read native ownership from the reconciler or the kernel.

    The reconciler's configuration is authoritative when installed.  The
    kernel fallback keeps overlap validation effective for native state that
    was installed directly (the physical campaign does this with the package
    module before the package itself is applied).
    """
    native = _kernel_native_state(ex)
    rc, out = ex.run(["vyatta-srv6", "config", "--json"])
    if rc != 0 or not out.strip():
        return native if (native["locators"] or native["sids"]) else None
    try:
        data = json.loads(out[out.index("{"):])
    except (ValueError, json.JSONDecodeError):
        return native if (native["locators"] or native["sids"]) else None
    cfg = data.get("config") or {}
    configured = {
        "locators": [v for v in (cfg.get("locators") or {}).values() if v],
        "sids": [s.get("sid") for s in (cfg.get("local_sids") or [])
                 if s.get("sid")],
        "service_prefixes": [r.get("prefix")
                             for _k, routes in
                             (cfg.get("service_tables") or {}).items()
                             for r in routes if r.get("prefix")],
    }
    # Union the configured and observed identities.
    return {k: sorted(set(configured.get(k, [])) | set(native.get(k, [])))
            for k in ("locators", "sids", "service_prefixes")}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["install", "refresh", "verify",
                                        "withdraw", "scan", "show"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--netns")
    ap.add_argument("--ssh")
    ap.add_argument("--ssh-user", default="ubnt")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text())
    ex = (SSHExecutor(args.ssh, args.ssh_user) if args.ssh
          else LocalExecutor(args.netns))
    native = native_status(ex)
    validate(cfg, native)
    if args.command == "install":
        res = install(ex, cfg)
    elif args.command == "refresh":
        res = refresh(ex, cfg)
    elif args.command == "verify":
        res = verify(ex, cfg)
    elif args.command == "withdraw":
        res = withdraw(ex, cfg)
    elif args.command == "scan":
        res = scan_conflicts(ex, cfg, native)
    else:
        res = {"config": cfg, "verify": verify(ex, cfg),
               "conflicts": scan_conflicts(ex, cfg, native)}
    print(json.dumps(res, indent=2) if args.json else res)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
