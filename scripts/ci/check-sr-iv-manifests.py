#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the SR-IV gate, candidate and traceability manifests."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "sr-iv"
VALID = {"PASS", "FAIL", "BLOCKED", "NOT TESTED", "NOT EXECUTED", "PARTIAL", "PREPARED"}


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    bad = 0
    try:
        gates = json.loads((MAN / "gates.json").read_text())
        candidate = json.loads((MAN / "candidate.json").read_text())
    except Exception as exc:  # noqa: BLE001
        return fail(f"invalid SR-IV JSON: {exc}")

    for gid, gate in gates.get("gates", {}).items():
        status = gate.get("status")
        if status not in VALID:
            bad += fail(f"{gid}: invalid status {status!r}")
        for part in str(gate.get("evidence", "")).split(","):
            path = part.strip()
            if path and not (ROOT / path).exists():
                bad += fail(f"{gid}: missing evidence {path}")

    cand = candidate.get("candidate", {})
    for key in ("source_commit", "module_sha256", "vermagic", "kernel_config_sha256"):
        if not cand.get(key):
            bad += fail(f"candidate: missing {key}")
    if len(str(cand.get("module_sha256", ""))) != 64:
        bad += fail("candidate: module_sha256 is not a full SHA-256")

    for rel, expected in cand.get("source_hashes", {}).items():
        path = ROOT / rel
        if not path.is_file():
            bad += fail(f"candidate source {rel}: missing")
        elif sha256(path) != expected:
            bad += fail(f"candidate source {rel}: sha256 mismatch")
    config_path = ROOT / "research" / "kernel-config" / "4.14.54-UBNT.config"
    if sha256(config_path) != cand.get("kernel_config_sha256"):
        bad += fail("candidate kernel config: sha256 mismatch")

    for name, item in candidate.get("evidence", {}).items():
        path = ROOT / item.get("path", "")
        if not path.is_file():
            bad += fail(f"candidate evidence {name}: missing {path}")
            continue
        listed = item.get("sha256", "")
        if sha256(path) != listed:
            bad += fail(f"candidate evidence {name}: sha256 mismatch")

    try:
        rows = list(csv.DictReader((MAN / "traceability.csv").open(newline="")))
    except Exception as exc:  # noqa: BLE001
        return fail(f"traceability: {exc}")
    required = {"requirement_id", "requirement", "gate", "status", "evidence"}
    for i, row in enumerate(rows, 2):
        if not required.issubset(row):
            bad += fail(f"traceability.csv:{i}: missing columns")
            continue
        if row["status"] not in VALID:
            bad += fail(f"traceability.csv:{i}: invalid status {row['status']!r}")
        ev = row["evidence"].strip()
        if ev and not (ROOT / ev).exists():
            bad += fail(f"traceability.csv:{i}: missing evidence {ev}")

    if bad:
        print(f"SR-IV manifest check failed ({bad} issue(s))")
        return 1
    print("SR-IV manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
