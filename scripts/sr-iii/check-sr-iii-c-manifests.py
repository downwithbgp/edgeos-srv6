#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Validate the SR-III-C gates, evidence hashes and traceability."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "sr-iii-c"
VALID = {"PASS", "FAIL", "BLOCKED", "NOT TESTED"}


def fail(msg):
    print(f"FAIL: {msg}")
    return 1


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    bad = 0
    try:
        gates = json.loads((MAN / "gates.json").read_text())
        artifacts = json.loads((MAN / "artifacts.json").read_text())
    except Exception as exc:  # noqa: BLE001
        return fail(f"invalid gate JSON: {exc}")
    for gid, gate in gates.get("gates", {}).items():
        if gate.get("status") not in VALID:
            bad += fail(f"{gid}: invalid status {gate.get('status')!r}")
        for sgid, sstatus in gate.get("subgates", {}).items():
            if sstatus not in VALID:
                bad += fail(f"{gid}/{sgid}: invalid status {sstatus!r}")
        for part in str(gate.get("evidence", "")).split(","):
            pattern = part.strip()
            if pattern and not (ROOT / pattern).exists():
                bad += fail(f"{gid}: missing evidence {pattern}")
    for name, item in artifacts.get("evidence", {}).items():
        path = ROOT / item.get("path", "")
        if not path.exists():
            bad += fail(f"evidence/{name}: missing {path}")
            continue
        if path.is_file() and sha256(path) != item.get("sha256"):
            bad += fail(f"evidence/{name}: sha256 mismatch")
    try:
        rows = list(csv.DictReader((MAN / "traceability.csv").open(newline="")))
    except Exception as exc:  # noqa: BLE001
        return fail(f"traceability: {exc}")
    required = {"requirement_id", "gate", "status", "evidence"}
    for i, row in enumerate(rows, 2):
        if not required.issubset(row):
            bad += fail(f"traceability.csv:{i}: missing columns")
            continue
        if row["status"] not in VALID:
            bad += fail(f"traceability.csv:{i}: invalid status")
        ev = row["evidence"].strip()
        if ev and not (ROOT / ev).exists():
            bad += fail(f"traceability.csv:{i}: missing evidence {ev}")
    if bad:
        print(f"SR-III-C manifest check failed ({bad} issue(s))")
        return 1
    print("SR-III-C manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
