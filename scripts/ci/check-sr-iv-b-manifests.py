#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the SR-IV-B candidate and gate manifests."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "sr-iv-b"
VALID = {"PASS", "FAIL", "BLOCKED", "NOT TESTED", "NOT EXECUTED", "PARTIAL",
         "PREPARED", "AWAITING_OWNER_ACTION", "PENDING"}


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
        cand = json.loads((MAN / "candidate.json").read_text())
        gates = json.loads((MAN / "gates.json").read_text())
    except Exception as exc:  # noqa: BLE001
        return fail(f"invalid SR-IV-B JSON: {exc}")

    if cand.get("schema_version") != "1.0" or cand.get("phase") != "SR-IV-B":
        bad += fail("candidate: unexpected schema/phase")
    vendor = cand.get("vendor_candidate", {})
    for key in ("sha256", "size", "vermagic", "kernel_config_sha256"):
        if not vendor.get(key):
            bad += fail(f"candidate vendor_candidate: missing {key}")
    if len(str(vendor.get("sha256", ""))) != 64:
        bad += fail("candidate vendor_candidate.sha256 is not a full SHA-256")
    for name, art in cand.get("runtime_artifacts", {}).items():
        if len(str(art.get("sha256", ""))) != 64:
            bad += fail(f"candidate runtime_artifacts.{name}: invalid sha256")
        if not art.get("vermagic"):
            bad += fail(f"candidate runtime_artifacts.{name}: missing vermagic")
    for name, suite in cand.get("suites", {}).items():
        path = ROOT / str(suite.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"candidate suite {name}: missing evidence {path}")
            continue
        if sha256(path) != suite.get("sha256"):
            bad += fail(f"candidate suite {name}: evidence sha256 mismatch")

    if gates.get("schema_version") != "1.0" or gates.get("phase") != "SR-IV-B":
        bad += fail("gates: unexpected schema/phase")
    decision = ROOT / str(gates.get("decision_gate", ""))
    if not decision.is_file():
        bad += fail(f"gates: missing decision gate {decision}")
    cand_manifest = ROOT / str(gates.get("candidate", {}).get("manifest", ""))
    if not cand_manifest.is_file():
        bad += fail(f"gates: missing candidate manifest {cand_manifest}")
    if gates.get("candidate", {}).get("sha256") != vendor.get("sha256"):
        bad += fail("gates: candidate sha256 does not match candidate.json")
    for gid, gate in gates.get("gates", {}).items():
        status = gate.get("status")
        if status not in VALID:
            bad += fail(f"gates.{gid}: invalid status {status!r}")
        for part in str(gate.get("evidence", "")).split(","):
            path = part.strip()
            if path and not (ROOT / path).exists():
                bad += fail(f"gates.{gid}: missing evidence {path}")
    for key in ("h2_performed", "recovery_rehearsed", "security_waiver"):
        if gates.get(key) is not False:
            bad += fail(f"gates: {key} must be false")
    if gates.get("stock_core_residual") != "unwaived":
        bad += fail("gates: stock-core residual must be unwaived")
    if gates.get("decision") != "technically_eligible_awaiting_owner_authorization":
        bad += fail("gates: unexpected decision")

    if bad:
        return 1
    print("SR-IV-B manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
