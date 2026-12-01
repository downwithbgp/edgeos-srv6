#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H3 candidate and gate manifests.

H3 is an off-device preparation phase.  The checker must fail if any physical
checkpoint is promoted, if physical execution is claimed, or if the rehearsal
evidence hash does not match the committed evidence.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "h3"
CANDIDATE = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
PHYSICAL = ("H3_P0", "H3_P1", "H3_A", "H3_B", "H3_C", "H3_D", "H3_E",
            "H3_TEARDOWN")
VALID = {"PASS", "FAIL", "BLOCKED", "NOT TESTED", "NOT EXECUTED", "PARTIAL",
         "PREPARED", "AWAITING_OWNER_ACTION", "PENDING", "NOT REACHED"}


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
        return fail(f"invalid H3 JSON: {exc}")

    if cand.get("schema_version") != "1.0" or cand.get("phase") != "H3":
        bad += fail("candidate: unexpected schema/phase")
    if gates.get("schema_version") != "1.0" or gates.get("phase") != "H3":
        bad += fail("gates: unexpected schema/phase")
    if cand.get("physical_execution") is not False or cand.get("h3_performed") is not False:
        bad += fail("candidate: physical execution or H3 performed must be false")
    if cand.get("security_waiver") is not False:
        bad += fail("candidate: security waiver must be false")
    if cand.get("stock_core_residual") != "unwaived":
        bad += fail("candidate: stock-core residual must be unwaived")
    auth = cand.get("authorization", {})
    for key in ("physical_execution", "owner_confirmed", "maintenance_window",
                "observer", "recovery_rehearsed"):
        if auth.get(key) is not False:
            bad += fail(f"candidate.authorization.{key} must be false")

    c = cand.get("candidate", {})
    if c.get("sha256") != CANDIDATE:
        bad += fail("candidate: unexpected candidate sha256")
    if c.get("size") != 19452:
        bad += fail("candidate: unexpected candidate size")
    if c.get("vermagic") != "4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT":
        bad += fail("candidate: unexpected vermagic")
    if c.get("changed") is not False:
        bad += fail("candidate: candidate.changed must be false")

    checkpoints = cand.get("checkpoints", {})
    for gate in ("P0", "P1", "H3-A", "H3-B", "H3-C", "H3-D", "H3-E", "teardown"):
        if checkpoints.get(gate) != "NOT TESTED":
            bad += fail(f"candidate.checkpoints.{gate} must be NOT TESTED")
    if checkpoints.get("decision") != "NOT REACHED":
        bad += fail("candidate.checkpoints.decision must be NOT REACHED")

    rehearsal = cand.get("rehearsal", {})
    if rehearsal.get("status") != "PASS":
        bad += fail("candidate.rehearsal.status must be PASS")
    main_markers = (
        "H3_MAIN_RC=0",
        "H3_OVERALL_RESULT pass=146 fail=0 skip=6",
        "H3_TEARDOWN_RESULT PASS",
        "H3_ABORT_DRILL PASS",
        "H3_INIT_RMMOD PASS",
        "H3_IP_VERSION ip utility, iproute2-ss171113",
        "H3_VETH_GRAMMAR=primary",
        "H3_PRESERVE_DRILL PASS",
        "H3_PRESERVE_RC=0",
    )
    drill_markers = (
        "H3_B_RESULT FAIL",
        "H3_ABORTED checkpoint=H3-B",
        "H3_OVERALL_RESULT pass=49 fail=1 skip=3",
        "H3_TEARDOWN_RESULT PASS",
    )
    preserve_markers = (
        "H3_PRESERVE_DRILL PASS",
        "H3_DRILL_PRESERVE_TRIGGERED checkpoint=H3-B",
        "H3_B_RESULT FAIL",
        "H3_ABORT_MODE preserve",
        "H3_ABORTED checkpoint=H3-B",
        "H3_OVERALL_RESULT pass=30 fail=1 skip=3",
        "H3_PRESERVE_RC=0",
    )
    if rehearsal.get("preserve_drill_result") != "PASS":
        bad += fail("candidate.rehearsal.preserve_drill_result must be PASS")
    preflight = cand.get("preflight", {})
    for key in ("preserve_mode_drill", "make_check", "candidate_identity_manifest",
                "candidate_artifact", "harness_audit", "invariant_tooling_self_test"):
        if "PASS" not in str(preflight.get(key, "")):
            bad += fail(f"candidate.preflight.{key} must report PASS")
    for key in ("fresh_production_baseline", "kernel_capabilities_and_module_dependencies",
                "concurrency_resource_and_name_checks"):
        if not str(preflight.get(key, "")).startswith("BLOCKED"):
            bad += fail(f"candidate.preflight.{key} must report BLOCKED")
    if preflight.get("owner_authorization_gate") != "AWAITING_OWNER_ACTION":
        bad += fail("candidate.preflight.owner_authorization_gate must be AWAITING_OWNER_ACTION")
    for key, field, markers in (
            ("evidence", "evidence_sha256", main_markers),
            ("abort_drill_evidence", "abort_drill_sha256", drill_markers),
            ("preserve_drill_evidence", "preserve_drill_sha256", preserve_markers)):
        path = ROOT / str(rehearsal.get(key, ""))
        if not path.is_file():
            bad += fail(f"candidate.rehearsal: missing {key} {path}")
            continue
        if sha256(path) != rehearsal.get(field):
            bad += fail(f"candidate.rehearsal: {key} sha256 mismatch")
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in markers:
            if marker not in text:
                bad += fail(f"candidate.rehearsal: {key} missing marker {marker!r}")
    for name, value in cand.get("tools", {}).items():
        if name == "builder":
            if not (ROOT / str(value)).is_file():
                bad += fail(f"candidate.tools.builder missing: {value}")
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", str(value)):
            bad += fail(f"candidate.tools.{name}: invalid sha256")
    deps = cand.get("module_dependencies", {})
    if "veth" not in deps or "dummy" not in deps:
        bad += fail("candidate.module_dependencies: veth/dummy record missing")
    if deps.get("additional_module_loads") != "none":
        bad += fail("candidate.module_dependencies.additional_module_loads must be none")

    decision = ROOT / str(gates.get("decision_gate", ""))
    if not decision.is_file():
        bad += fail(f"gates: missing decision gate {decision}")
    cand_manifest = ROOT / str(gates.get("candidate", {}).get("manifest", ""))
    if not cand_manifest.is_file():
        bad += fail(f"gates: missing candidate manifest {cand_manifest}")
    if gates.get("candidate", {}).get("sha256") != CANDIDATE:
        bad += fail("gates: candidate sha256 does not match the exact candidate")
    if gates.get("decision") != "prepared_awaiting_owner_authorization":
        bad += fail("gates: unexpected decision")
    for key in ("h3_performed", "physical_execution", "owner_confirmed",
                "recovery_rehearsed", "security_waiver"):
        if gates.get(key) is not False:
            bad += fail(f"gates.{key} must be false")
    if gates.get("stock_core_residual") != "unwaived":
        bad += fail("gates: stock-core residual must be unwaived")
    if gates.get("production_ready") is not False:
        bad += fail("gates: production_ready must be false")
    if gates.get("physical_mt7621") != "NOT PERFORMED":
        bad += fail("gates: physical_mt7621 must be NOT PERFORMED")

    gate_map = gates.get("gates", {})
    for gid in (*PHYSICAL, "H3_DECISION", "H3_SPEC", "H3_HARNESS",
                "H3_REHEARSAL", "H3_EDGEOS_COMPAT", "H3_INVARIANT_TOOLING",
                "H3_RUNBOOK", "H3_PREFLIGHT_PRESERVE_DRILL",
                "H3_PREFLIGHT_OFF_DEVICE", "H3_PREFLIGHT_PRODUCTION",
                "H3_OWNER_GATE"):
        if gid not in gate_map:
            bad += fail(f"gates: missing required gate {gid}")
    for gid, gate in gate_map.items():
        status = gate.get("status")
        if status not in VALID:
            bad += fail(f"gates.{gid}: invalid status {status!r}")
        if gid in PHYSICAL and status != "NOT TESTED":
            bad += fail(f"gates.{gid}: physical gate must be NOT TESTED")
        if gid == "H3_DECISION" and status != "NOT REACHED":
            bad += fail("gates.H3_DECISION must be NOT REACHED")
        if gid == "H3_PREFLIGHT_PRESERVE_DRILL" and status != "PASS":
            bad += fail("gates.H3_PREFLIGHT_PRESERVE_DRILL must be PASS")
        if gid == "H3_PREFLIGHT_OFF_DEVICE" and status != "PASS":
            bad += fail("gates.H3_PREFLIGHT_OFF_DEVICE must be PASS")
        if gid in ("H3_PREFLIGHT_PRODUCTION", "H3_OWNER_GATE") and \
                status != "AWAITING_OWNER_ACTION":
            bad += fail(f"gates.{gid} must be AWAITING_OWNER_ACTION")
        for part in str(gate.get("evidence", "")).split(","):
            path = part.strip()
            if path and not (ROOT / path).exists():
                bad += fail(f"gates.{gid}: missing evidence {path}")

    if bad:
        return 1
    print("H3 manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
