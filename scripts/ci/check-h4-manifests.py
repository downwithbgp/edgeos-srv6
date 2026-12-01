#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H4 preparation manifests.

The phase is prepared off-device. The rehearsal is BLOCKED; the checker therefore
accepts a BLOCKED preparation package and rejects any claim of physical PASS or a
requested owner gate. A future physical phase must extend this checker with the
physical manifest and bidirectional forwarding evidence.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "h4"
CANDIDATE = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
FALLBACK = "5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486"
REQUIRED_GATES = {
    "H4_SPEC": "PASS",
    "H4_DISCOVERY": "PASS",
    "H4_TRANSPORT": "PREPARED",
    "H4_HARNESS": "PARTIAL",
    "H4_REHEARSAL": "BLOCKED",
    "H4_SECURITY": "PREPARED",
    "H4_RUNBOOK": "PREPARED",
    "H4_OWNER_GATE": "NOT REQUESTED",
    "H4_PHYSICAL": "NOT EXECUTED",
    "H4_DECISION": "NOT REACHED",
}


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(name: str) -> dict:
    with open(MAN / name, encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    bad = 0
    try:
        cand = load("candidate.json")
        gates = load("gates.json")
        rehearsal = load("rehearsal.json")
    except (OSError, json.JSONDecodeError) as exc:
        return fail(f"manifest load: {exc}")

    for name, obj in (("candidate", cand), ("gates", gates),
                      ("rehearsal", rehearsal)):
        if obj.get("schema_version") != "1.0" or obj.get("phase") != "H4":
            bad += fail(f"{name}: unexpected schema/phase")

    c = cand.get("candidate", {})
    if c.get("sha256") != CANDIDATE:
        bad += fail("candidate: unexpected sha256")
    if c.get("size") != 19452:
        bad += fail("candidate: unexpected size")
    if c.get("vermagic") != "4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT":
        bad += fail("candidate: unexpected vermagic")
    if c.get("changed") is not False:
        bad += fail("candidate: changed must be false")

    if cand.get("physical_execution") is not False:
        bad += fail("candidate: physical_execution must be false")
    if cand.get("security_waiver") is not False:
        bad += fail("candidate: security_waiver must be false")
    if cand.get("stock_core_residual") != "unwaived":
        bad += fail("candidate: stock-core residual must be unwaived")
    if cand.get("production_ready") is not False:
        bad += fail("candidate: production_ready must be false")
    if cand.get("h4_performed") is not False:
        bad += fail("candidate: h4_performed must be false")

    if gates.get("physical_execution") is not False:
        bad += fail("gates: physical_execution must be false")
    if gates.get("owner_authorized") is not False:
        bad += fail("gates: owner_authorized must be false")
    for key in ("security_waiver", "production_ready", "h5_started"):
        if gates.get(key) is not False:
            bad += fail(f"gates: {key} must be false")
    if gates.get("stock_core_residual") != "unwaived":
        bad += fail("gates: stock-core residual must be unwaived")
    if rehearsal.get("production_ready") is not False:
        bad += fail("rehearsal: production_ready must be false")
    if cand.get("h5_started") is not False:
        bad += fail("candidate: h5_started must be false")
    auth = cand.get("authorization", {})
    for key in ("physical_execution", "owner_confirmed", "maintenance_window",
                "observer", "recovery_rehearsed",
                "shared_overlay_single_peer_confirmed",
                "erx_production_firewall_authorized",
                "jayne_host_forward_authorized",
                "validator_residual_authorized"):
        if auth.get(key) is not False:
            bad += fail(f"candidate.authorization.{key} must be false")
    g = gates.get("gates", {})
    for name, status in REQUIRED_GATES.items():
        if g.get(name, {}).get("status") != status:
            bad += fail(f"gates: {name} must be {status}")

    if rehearsal.get("status") != "BLOCKED":
        bad += fail("rehearsal: status must be BLOCKED")
    if rehearsal.get("physical_authorized") is not False:
        bad += fail("rehearsal: physical_authorized must be false")
    if rehearsal.get("security_waiver") is not False:
        bad += fail("rehearsal: security_waiver must be false")
    if rehearsal.get("fallback", {}).get("module_sha256") != FALLBACK:
        bad += fail("rehearsal: unexpected fallback module")
    if rehearsal.get("exact_artifact_malta", {}).get("forced") is not False:
        bad += fail("rehearsal: exact artifact must not be forced")

    evidence = rehearsal.get("results", {})
    checks = (
        ("full_run", "pass", 37),
        ("full_run", "fail", 27),
    )
    for key, field, want in checks:
        if evidence.get(key, {}).get(field) != want:
            bad += fail(f"rehearsal: {key}.{field} must be {want}")

    for key in ("full_run", "exact_artifact_probe"):
        entry = evidence.get(key, {})
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing evidence {path}")
            continue
        if sha256(path) != entry.get("evidence_sha256"):
            bad += fail(f"rehearsal: evidence hash mismatch {path}")
    for key, marker in (
        ("full_run", "H4_REHEARSAL_RESULT pass=37 fail=27"),
        ("exact_artifact_probe", "PROBE_SRV6_RC=1"),
        ("exact_artifact_probe", "relocation overflow"),
    ):
        entry = evidence.get(key, {})
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if marker not in text:
            bad += fail(f"rehearsal: {path} missing marker {marker!r}")

    if bad:
        return 1
    print("H4 manifest check passed (prepared, rehearsal blocked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
