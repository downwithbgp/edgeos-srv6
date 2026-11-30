#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Validate the SR-III manifest, evidence references and recorded artifact hashes."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "sr-iii"
VALID_GATES = {"PASS", "FAIL", "BLOCKED", "NOT TESTED"}
VALID_ROWS = VALID_GATES | {"PARTIAL"}
GATE_IDS = {
    "G1_reproducible_build", "G2_vendor_abi_compatibility",
    "G3a_module_dataplane_backports", "G3b_complete_security_posture",
    "G4_functional_forwarding", "G5_connected_interoperability",
    "G6_isolation", "G7_lifecycle_concurrency", "G8_netfilter_boundary",
    "G9_frr", "G10_mips_runtime", "G11_stock_networking_regressions",
    "G12_residual_security",
}


def fail(msg):
    print(f"FAIL: {msg}")
    return 1


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_json(path):
    try:
        return json.loads(path.read_text())
    except Exception as exc:  # noqa: BLE001 - report and continue
        print(f"invalid JSON {path}: {exc}")
        return None


def main():
    bad = 0
    gates = check_json(MAN / "gates.json")
    artifacts = check_json(MAN / "artifacts.json")
    if not gates or not artifacts:
        return 1
    seen = set()
    for gid, gate in gates.get("gates", {}).items():
        seen.add(gid)
        if gate.get("status") not in VALID_GATES:
            bad += fail(f"{gid}: invalid status {gate.get('status')!r}")
        ev = gate.get("evidence")
        if ev:
            for part in str(ev).split(","):
                pattern = part.strip()
                if any(ch in pattern for ch in "*?["):
                    if not list(ROOT.glob(pattern)):
                        bad += fail(f"{gid}: no evidence matches {pattern}")
                elif not (ROOT / pattern).exists():
                    bad += fail(f"{gid}: missing evidence {pattern}")
        for sgid, sstatus in gate.get("subgates", {}).items():
            if sstatus not in VALID_GATES:
                bad += fail(f"{gid}/{sgid}: invalid status {sstatus!r}")
    missing = GATE_IDS - seen
    if missing:
        bad += fail(f"missing gates: {sorted(missing)}")

    for group in ("kernels", "modules", "initramfs", "evidence"):
        for name, item in artifacts.get(group, {}).items():
            path = item.get("path")
            digest = item.get("sha256")
            if path and (ROOT / path).exists() and digest:
                actual = sha256(ROOT / path)
                if actual != digest:
                    bad += fail(f"{group}/{name}: sha256 mismatch")
            elif path and digest:
                if path.startswith(".work/"):
                    print(f"WARN: {group}/{name}: build output not in this checkout: {path}")
                else:
                    bad += fail(f"{group}/{name}: missing {path}")

    rows = list(csv.DictReader((MAN / "traceability.csv").open(newline="")))
    required = {"requirement_id", "gate", "status", "evidence"}
    if not rows:
        bad += fail("empty traceability.csv")
    for i, row in enumerate(rows, 2):
        if not required.issubset(row):
            bad += fail(f"traceability.csv:{i}: missing columns")
            continue
        if row["status"] not in VALID_ROWS:
            bad += fail(f"traceability.csv:{i}: invalid status {row['status']!r}")
        ev = row.get("evidence", "").strip()
        if ev and not (ROOT / ev).exists():
            bad += fail(f"traceability.csv:{i}: missing evidence {ev}")

    for rel in (
        "docs/architecture/ADR-0003-security-and-runtime-qualification.md",
        "docs/phase-sr-iii/threat-model.md",
        "docs/phase-sr-iii/backport-ledger.md",
        "docs/phase-sr-iii/strategy-b-feasibility.md",
    ):
        if not (ROOT / rel).exists():
            bad += fail(f"missing deliverable {rel}")
    if bad:
        print(f"SR-III manifest check failed ({bad} issue(s))")
        return 1
    print("SR-III manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
