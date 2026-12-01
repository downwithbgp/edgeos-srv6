#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H3 candidate, rehearsal and physical-result manifests.

The phase begins as an off-device preparation. Once physical execution is
claimed, the checker requires a machine-readable physical manifest and
publication-safe evidence with matching hashes and execution markers. A
successful insertion or route installation alone is never accepted as PASS.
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
REQUIRED_GATES = (*PHYSICAL, "H3_DECISION", "H3_SPEC", "H3_HARNESS",
                  "H3_REHEARSAL", "H3_EDGEOS_COMPAT", "H3_INVARIANT_TOOLING",
                  "H3_RUNBOOK", "H3_PREFLIGHT_PRESERVE_DRILL",
                  "H3_PREFLIGHT_OFF_DEVICE", "H3_PREFLIGHT_PRODUCTION",
                  "H3_OWNER_GATE")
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


def require_markers(path: Path, markers: tuple[str, ...], label: str) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    bad = 0
    for marker in markers:
        if marker not in text:
            bad += fail(f"{label}: missing marker {marker!r}")
    return bad


def replay_checks(cand: dict, gates: dict) -> int:
    bad = 0
    if cand.get("schema_version") != "1.0" or cand.get("phase") != "H3":
        bad += fail("candidate: unexpected schema/phase")
    if gates.get("schema_version") != "1.0" or gates.get("phase") != "H3":
        bad += fail("gates: unexpected schema/phase")

    c = cand.get("candidate", {})
    if c.get("sha256") != CANDIDATE:
        bad += fail("candidate: unexpected candidate sha256")
    if c.get("size") != 19452:
        bad += fail("candidate: unexpected candidate size")
    if c.get("vermagic") != "4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT":
        bad += fail("candidate: unexpected vermagic")
    if c.get("changed") is not False:
        bad += fail("candidate: candidate.changed must be false")

    deps = cand.get("module_dependencies", {})
    if "veth" not in deps or "dummy" not in deps:
        bad += fail("candidate.module_dependencies: veth/dummy record missing")
    if deps.get("additional_module_loads") != "none":
        bad += fail("candidate.module_dependencies.additional_module_loads must be none")

    for name, value in cand.get("tools", {}).items():
        if name == "builder":
            if not (ROOT / str(value)).is_file():
                bad += fail(f"candidate.tools.builder missing: {value}")
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", str(value)):
            bad += fail(f"candidate.tools.{name}: invalid sha256")

    rehearsal = cand.get("rehearsal", {})
    if rehearsal.get("status") != "PASS":
        bad += fail("candidate.rehearsal.status must be PASS")
    if rehearsal.get("preserve_drill_result") != "PASS":
        bad += fail("candidate.rehearsal.preserve_drill_result must be PASS")
    main_markers = (
        "H3_MAIN_RC=0",
        "H3_OVERALL_RESULT pass=146 fail=0 skip=6",
        "H3_TEARDOWN_RESULT PASS",
        "H3_ABORT_DRILL PASS",
        "H3_PRESERVE_DRILL PASS",
        "H3_PRESERVE_RC=0",
        "H3_INIT_RMMOD PASS",
        "H3_IP_VERSION ip utility, iproute2-ss171113",
        "H3_VETH_GRAMMAR=primary",
    )
    abort_markers = (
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
    for key, field, markers in (
            ("evidence", "evidence_sha256", main_markers),
            ("abort_drill_evidence", "abort_drill_sha256", abort_markers),
            ("preserve_drill_evidence", "preserve_drill_sha256", preserve_markers)):
        path = ROOT / str(rehearsal.get(key, ""))
        if not path.is_file():
            bad += fail(f"candidate.rehearsal: missing {key} {path}")
            continue
        if sha256(path) != rehearsal.get(field):
            bad += fail(f"candidate.rehearsal: {key} sha256 mismatch")
        bad += require_markers(path, markers, f"candidate.rehearsal.{key}")
    return bad


def physical_checks(cand: dict) -> int:
    bad = 0
    if cand.get("physical_execution") is not True or cand.get("h3_performed") is not True:
        bad += fail("candidate: physical execution and H3 performed must be true")
    auth = cand.get("authorization", {})
    for key in ("physical_execution", "owner_confirmed", "maintenance_window", "observer"):
        if auth.get(key) is not True:
            bad += fail(f"candidate.authorization.{key} must be true")
    if auth.get("recovery_rehearsed") is not False:
        bad += fail("candidate.authorization.recovery_rehearsed must be false")

    checkpoints = cand.get("checkpoints", {})
    for gate in ("P0", "P1", "H3-A", "H3-B", "H3-C", "H3-D", "H3-E", "teardown"):
        if checkpoints.get(gate) != "PASS":
            bad += fail(f"candidate.checkpoints.{gate} must be PASS")
    if checkpoints.get("decision") != "PASS":
        bad += fail("candidate.checkpoints.decision must be PASS")

    preflight = cand.get("preflight", {})
    for key, value in preflight.items():
        if "PASS" not in str(value):
            bad += fail(f"candidate.preflight.{key} must report PASS")

    phys_path = ROOT / str(cand.get("physical_manifest", ""))
    if not phys_path.is_file():
        return bad + fail(f"candidate: missing physical manifest {phys_path}")
    try:
        phys = json.loads(phys_path.read_text())
    except Exception as exc:  # noqa: BLE001
        return bad + fail(f"physical: invalid JSON: {exc}")
    if phys.get("schema_version") != "1.0" or phys.get("phase") != "H3":
        bad += fail("physical: unexpected schema/phase")
    if not re.fullmatch(r"[0-9a-f]{40}", str(phys.get("execution_head", ""))):
        bad += fail("physical: execution_head is not a full commit hash")
    pc = phys.get("candidate", {})
    if pc.get("sha256") != CANDIDATE or pc.get("size") != 19452 or \
            pc.get("vermagic") != "4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT":
        bad += fail("physical: candidate identity mismatch")
    if pc.get("router_verified") is not True:
        bad += fail("physical: candidate was not router-verified")

    checks = phys.get("checkpoints", {})
    expected = {"H3-A": 9, "H3-B": 23, "H3-C": 38, "H3-D": 43, "H3-E": 19}
    for cp, count in expected.items():
        entry = checks.get(cp, {})
        if entry.get("status") != "PASS" or entry.get("pass") != count or entry.get("fail") != 0:
            bad += fail(f"physical.checkpoints.{cp}: expected PASS {count}/0")
        if entry.get("invariants") != "PASS":
            bad += fail(f"physical.checkpoints.{cp}: invariants must be PASS")
    for cp in ("teardown", "removal"):
        entry = checks.get(cp, {})
        if entry.get("status") != "PASS":
            bad += fail(f"physical.checkpoints.{cp} must be PASS")
    if checks.get("post_invariants") != "PASS":
        bad += fail("physical.checkpoints.post_invariants must be PASS")
    overall = checks.get("overall", {})
    if overall.get("pass") != 151 or overall.get("fail") != 0 or overall.get("skip") != 0:
        bad += fail("physical.checkpoints.overall must be 151/0/0")
    if phys.get("decision") != "PASS":
        bad += fail("physical.decision must be PASS")
    for key in ("production_ready", "security_waiver", "h4_started"):
        if phys.get(key) is not False:
            bad += fail(f"physical.{key} must be false")
    if phys.get("stock_core_residual") != "unwaived":
        bad += fail("physical.stock_core_residual must be unwaived")
    if phys.get("recovery_rehearsed") is not False:
        bad += fail("physical.recovery_rehearsed must be false")
    if phys.get("hardware_offload") != "NOT TESTED":
        bad += fail("physical.hardware_offload must be NOT TESTED")
    if phys.get("performance") != "NOT TESTED":
        bad += fail("physical.performance must be NOT TESTED")

    ev = phys.get("evidence", {})
    log = ROOT / str(ev.get("log", ""))
    if not log.is_file() or sha256(log) != ev.get("log_sha256"):
        bad += fail("physical.evidence.log missing or hash mismatch")
    else:
        bad += require_markers(log, (
            "H3_A_RESULT PASS pass=9 fail=0",
            "H3_B_RESULT PASS pass=23 fail=0",
            "H3_C_RESULT PASS pass=38 fail=0",
            "H3_D_RESULT PASS pass=43 fail=0",
            "H3_E_RESULT PASS pass=19 fail=0",
            "H3_HOOK checkpoint=H3-A",
            "H3_HOOK checkpoint=H3-B",
            "H3_HOOK checkpoint=H3-C",
            "H3_HOOK checkpoint=H3-D",
            "H3_HOOK checkpoint=H3-E",
            "H3_TEARDOWN_RESULT PASS",
            "H3_TEARDOWN_READY_FOR_RMMOD refs=0",
            "H3_REFS_AT_TEARDOWN=0",
            "H3_COMPLETE",
            "H3_OVERALL_RESULT pass=151 fail=0 skip=0",
        ), "physical.log")
        text = log.read_text(encoding="utf-8", errors="replace")
        if "FAIL:" in text or "H3_ABORTED" in text:
            bad += fail("physical.log contains a failure/abort marker")

    observer = ROOT / str(ev.get("observer", ""))
    if not observer.is_file() or sha256(observer) != ev.get("observer_sha256"):
        bad += fail("physical.evidence.observer missing or hash mismatch")
    else:
        otext = observer.read_text(encoding="utf-8", errors="replace")
        if "DOWN" in otext or "router=up" not in otext or "internet=up" not in otext:
            bad += fail("physical.evidence.observer does not show continuous up state")

    env = ROOT / str(ev.get("environment", ""))
    if not env.is_file() or sha256(env) != ev.get("environment_sha256"):
        bad += fail("physical.evidence.environment missing or hash mismatch")
    else:
        etext = env.read_text(encoding="utf-8", errors="replace")
        for marker in ("iproute2-ss171113", "4.14.54-UBNT", CANDIDATE):
            if marker not in etext:
                bad += fail(f"physical.evidence.environment missing {marker}")

    packets_manifest = ROOT / str(ev.get("packets_manifest", ""))
    if not packets_manifest.is_file() or \
            sha256(packets_manifest) != ev.get("packets_manifest_sha256"):
        bad += fail("physical.evidence.packets_manifest missing or hash mismatch")
    packet_text = ""
    for entry in ev.get("packets", []):
        path = ROOT / str(entry.get("file", ""))
        if not path.is_file() or sha256(path) != entry.get("sha256"):
            bad += fail(f"physical.evidence packet missing/hash mismatch: {entry.get('file')}")
        else:
            packet_text += path.read_text(encoding="utf-8", errors="replace")
    for marker in ("SRH", "INNER_IPV6", "ICMPV6 type=2", "ICMPV6 type=1"):
        if marker not in packet_text:
            bad += fail(f"physical.evidence packets do not contain {marker}")

    kd = phys.get("kernel_diagnostics", {})
    if kd.get("severe") != 0:
        bad += fail("physical.kernel_diagnostics.severe must be 0")
    if kd.get("taint_before") != 4097 or kd.get("taint_after") != 4097:
        bad += fail("physical.kernel_diagnostics taint must be 4097 before/after")
    if kd.get("module_taint") != "O":
        bad += fail("physical.kernel_diagnostics.module_taint must be O")

    pi = phys.get("production_invariants", {})
    for key in ("p1", "checkpoints", "post"):
        if pi.get(key) != "PASS":
            bad += fail(f"physical.production_invariants.{key} must be PASS")
    if pi.get("observer_down_intervals") != 0:
        bad += fail("physical.production_invariants.observer_down_intervals must be 0")
    return bad


def prep_checks(cand: dict) -> int:
    bad = 0
    if cand.get("physical_execution") is not False or cand.get("h3_performed") is not False:
        bad += fail("candidate: physical execution or H3 performed must be false")
    auth = cand.get("authorization", {})
    for key in ("physical_execution", "owner_confirmed", "maintenance_window",
                "observer", "recovery_rehearsed"):
        if auth.get(key) is not False:
            bad += fail(f"candidate.authorization.{key} must be false")
    checkpoints = cand.get("checkpoints", {})
    for gate in ("P0", "P1", "H3-A", "H3-B", "H3-C", "H3-D", "H3-E", "teardown"):
        if checkpoints.get(gate) != "NOT TESTED":
            bad += fail(f"candidate.checkpoints.{gate} must be NOT TESTED")
    if checkpoints.get("decision") != "NOT REACHED":
        bad += fail("candidate.checkpoints.decision must be NOT REACHED")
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
    return bad


def gate_checks(gates: dict, physical: bool) -> int:
    bad = 0
    decision = ROOT / str(gates.get("decision_gate", ""))
    if not decision.is_file():
        bad += fail(f"gates: missing decision gate {decision}")
    cand_manifest = ROOT / str(gates.get("candidate", {}).get("manifest", ""))
    if not cand_manifest.is_file():
        bad += fail(f"gates: missing candidate manifest {cand_manifest}")
    if gates.get("candidate", {}).get("sha256") != CANDIDATE:
        bad += fail("gates: candidate sha256 does not match the exact candidate")
    if gates.get("security_waiver") is not False:
        bad += fail("gates.security_waiver must be false")
    if gates.get("stock_core_residual") != "unwaived":
        bad += fail("gates: stock-core residual must be unwaived")
    if gates.get("production_ready") is not False:
        bad += fail("gates: production_ready must be false")

    gate_map = gates.get("gates", {})
    for gid in REQUIRED_GATES:
        if gid not in gate_map:
            bad += fail(f"gates: missing required gate {gid}")
    if physical:
        if gates.get("decision") != "h3_pass_isolated_experiment":
            bad += fail("gates: unexpected physical decision")
        for key in ("h3_performed", "physical_execution", "owner_confirmed"):
            if gates.get(key) is not True:
                bad += fail(f"gates.{key} must be true")
        if gates.get("recovery_rehearsed") is not False:
            bad += fail("gates.recovery_rehearsed must be false")
        if gates.get("physical_mt7621") != "PERFORMED":
            bad += fail("gates.physical_mt7621 must be PERFORMED")
    else:
        if gates.get("decision") != "prepared_awaiting_owner_authorization":
            bad += fail("gates: unexpected preparation decision")
        for key in ("h3_performed", "physical_execution", "owner_confirmed",
                    "recovery_rehearsed"):
            if gates.get(key) is not False:
                bad += fail(f"gates.{key} must be false")
        if gates.get("physical_mt7621") != "NOT PERFORMED":
            bad += fail("gates.physical_mt7621 must be NOT PERFORMED")

    for gid, gate in gate_map.items():
        status = gate.get("status")
        if status not in VALID:
            bad += fail(f"gates.{gid}: invalid status {status!r}")
        if physical:
            if gid in PHYSICAL and status != "PASS":
                bad += fail(f"gates.{gid}: physical gate must be PASS")
            if gid == "H3_DECISION" and status != "PASS":
                bad += fail("gates.H3_DECISION must be PASS")
            if gid in ("H3_PREFLIGHT_PRODUCTION", "H3_OWNER_GATE") and status != "PASS":
                bad += fail(f"gates.{gid} must be PASS")
            if gid in ("H3_INVARIANT_TOOLING", "H3_RUNBOOK") and status != "PASS":
                bad += fail(f"gates.{gid} must be PASS")
        else:
            if gid in PHYSICAL and status != "NOT TESTED":
                bad += fail(f"gates.{gid}: physical gate must be NOT TESTED")
            if gid == "H3_DECISION" and status != "NOT REACHED":
                bad += fail("gates.H3_DECISION must be NOT REACHED")
            if gid in ("H3_PREFLIGHT_PRODUCTION", "H3_OWNER_GATE") and \
                    status != "AWAITING_OWNER_ACTION":
                bad += fail(f"gates.{gid} must be AWAITING_OWNER_ACTION")
            if gid in ("H3_INVARIANT_TOOLING", "H3_RUNBOOK") and status != "PREPARED":
                bad += fail(f"gates.{gid} must be PREPARED")
        for part in str(gate.get("evidence", "")).split(","):
            path = part.strip()
            if path and not (ROOT / path).exists():
                bad += fail(f"gates.{gid}: missing evidence {path}")
    return bad


def main() -> int:
    try:
        cand = json.loads((MAN / "candidate.json").read_text())
        gates = json.loads((MAN / "gates.json").read_text())
    except Exception as exc:  # noqa: BLE001
        return fail(f"invalid H3 JSON: {exc}")

    physical = cand.get("physical_execution") is True
    bad = replay_checks(cand, gates)
    if physical:
        bad += physical_checks(cand)
    else:
        bad += prep_checks(cand)
    bad += gate_checks(gates, physical)
    if bad:
        return 1
    print(f"H3 manifest check passed ({'physical' if physical else 'preparation'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
