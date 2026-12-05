#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H4 off-device rehearsal manifests.

The phase is prepared off-device. The checker accepts a PASS rehearsal package
only when the full run and the repeat run both have zero failures, the
candidate is unchanged, the exact vendor artifact was not forced, and the
physical/owner/security gates remain closed. It rejects any claim of physical
execution, production readiness or a security waiver.
"""
from __future__ import annotations

import hashlib
import json
import re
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
    "H4_HARNESS": "PASS",
    "H4_REHEARSAL": "PASS",
    "H4_SECURITY": "PREPARED",
    "H4_RUNBOOK": "PREPARED",
    "H4_OWNER_GATE": "PREPARED — AWAITING OWNER",
    "H4_PHYSICAL": "NOT EXECUTED",
    "H4_DECISION": "NOT REACHED",
}
PHYSICAL_GATES = {
    "H4_SPEC": "PASS",
    "H4_DISCOVERY": "PASS",
    "H4_TRANSPORT": "PASS",
    "H4_HARNESS": "PASS",
    "H4_REHEARSAL": "PASS",
    "H4_SECURITY": "PASS",
    "H4_RUNBOOK": "PASS",
    "H4_OWNER_GATE": "PASS",
    "H4_PHYSICAL": "FAIL",
    "H4_DECISION": "FAIL",
}
PHYSICAL_EXECUTION_HEAD = "d95587805bb66e4237f650fd93df0473aae15bbd"


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_evidence(label: str, entry: dict, marker: str | None = None) -> int:
    path = ROOT / str(entry.get("evidence", ""))
    if not path.is_file():
        return fail(f"{label}: missing evidence {path}")
    bad = 0
    if sha256(path) != entry.get("evidence_sha256"):
        bad += fail(f"{label}: evidence hash mismatch {path}")
    if marker is not None:
        text = path.read_text(encoding="utf-8", errors="replace")
        if marker not in text:
            bad += fail(f"{label}: missing marker {marker!r}")
    return bad


def load(name: str) -> dict:
    with open(MAN / name, encoding="utf-8") as fh:
        return json.load(fh)


REQUIRED_MUTATION_FIELDS = (
    "id", "target", "namespace", "object", "identity", "before", "intended",
    "ownership", "security", "cleanup", "failure", "authorization",
    "rehearsal", "evidence",
)
REQUIRED_OBJECT_CLASSES = (
    "kernel-module", "sysctl", "tunnel-source", "interface", "namespaces+veths",
    "address", "route", "firewall", "link-mtu",
)
REQUIRED_DRILLS = (
    "route_removal_failure", "sysctl_restoration_failure",
    "boundary_set_mismatch", "module_reference_not_drained", "partial_setup",
    "abort_mode", "preserve_mode", "drain_failure",
)


def check_mutations(bad: int, physical: bool = False) -> int:
    """Validate the machine-readable physical mutation manifest."""
    try:
        man = load("mutations.json")
    except (OSError, json.JSONDecodeError) as exc:
        return bad + fail(f"mutations: load: {exc}")
    if man.get("schema_version") != "1.0" or man.get("phase") != "H4":
        bad += fail("mutations: unexpected schema/phase")
    if physical:
        if man.get("physical_executed") is not True:
            bad += fail("mutations: physical_executed must be true")
    elif man.get("physical_executed") is not False:
        bad += fail("mutations: physical_executed must be false")
    if man.get("candidate", {}).get("sha256") != CANDIDATE:
        bad += fail("mutations: candidate mismatch")

    transport = man.get("transport", {})
    if transport.get("vxlan_configuration_changed") is not False:
        bad += fail("mutations: the VXLAN configuration must be unchanged")
    for key in ("initial_ns_forwarding_changed", "initial_ns_default_route_changed",
                "initial_ns_accept_ra_changed", "initial_ns_sid_or_locator_routes",
                "h4_hostfwd_chain"):
        if transport.get(key) is not False:
            bad += fail(f"mutations: transport.{key} must be false")
    if "macvlan" not in str(transport.get("selected", "")):
        bad += fail("mutations: the selected transport must be the macvlan attach")

    mutations = man.get("mutations", [])
    if not isinstance(mutations, list) or not mutations:
        return bad + fail("mutations: no entries")
    seen = set()
    classes = set()
    for entry in mutations:
        mid = entry.get("id", "<unnamed>")
        if mid in seen:
            bad += fail(f"mutations: duplicate id {mid}")
        seen.add(mid)
        classes.add(entry.get("object", ""))
        for field in REQUIRED_MUTATION_FIELDS:
            if not entry.get(field):
                bad += fail(f"mutations: {mid} missing {field}")
        evidence = ROOT / str(entry.get("evidence", ""))
        if not evidence.is_file():
            bad += fail(f"mutations: {mid} evidence missing {evidence}")
        if entry.get("target") not in ("erx", "jayne"):
            bad += fail(f"mutations: {mid} target must be erx or jayne")
    for klass in REQUIRED_OBJECT_CLASSES:
        if klass not in classes:
            bad += fail(f"mutations: no entry covers {klass}")

    # Every firewall entry must carry its exact rule set, and each rule's
    # comment must appear in the executable harness so the manifest cannot
    # drift from the implementation.
    harness = ""
    for name in ("test/h4/h4-legacy.sh", "scripts/h4/run-rehearsal.py"):
        path = ROOT / name
        if path.is_file():
            harness += path.read_text(encoding="utf-8", errors="replace")
    rule_entries = [e for e in mutations if e.get("object") == "firewall"]
    if not rule_entries:
        bad += fail("mutations: no firewall rule set recorded")
    for entry in rule_entries:
        rules = entry.get("rules", [])
        if not rules:
            bad += fail(f"mutations: {entry.get('id')} has no rules")
            continue
        for jump in entry.get("jumps", []):
            chain = jump.rsplit("-j ", 1)[-1].strip()
            if chain not in harness:
                bad += fail(f"mutations: {entry.get('id')} jump to {chain} "
                            "absent from the harness")
        for rule in rules:
            if "--comment" not in rule:
                bad += fail(f"mutations: {entry.get('id')} rule without comment")
                continue
            comment = rule.split("--comment", 1)[1].strip().split()[0].strip('"')
            family = comment.rsplit("-", 1)[0] if comment.count("-") > 1 else comment
            if comment not in harness and family not in harness:
                bad += fail(f"mutations: {entry.get('id')} rule {comment} "
                            "absent from the harness")
        # Every chain named in the identity must have its exact rules present.
        identity = entry.get("identity", "")
        for chain in sorted(set(re.findall(r"H4_[A-Z_]+", identity))):
            if not any(chain in rule for rule in rules):
                bad += fail(f"mutations: {entry.get('id')} declares {chain} "
                            "without its rules")
        # The recorded order must preserve the executable policy: for one
        # ingress interface an ACCEPT may not follow a terminal DROP, and the
        # source-containment rule must be the final rule in the set.
        dropped: set[str] = set()
        for rule in rules:
            ingress = re.search(r"(?<!! )-i\s+(\S+)", rule)
            target = re.search(r"-j\s+(\S+)", rule)
            iface = ingress.group(1) if ingress else ""
            action = target.group(1) if target else ""
            if iface and action == "DROP":
                dropped.add(iface)
            elif iface and action == "ACCEPT" and iface in dropped:
                bad += fail(f"mutations: {entry.get('id')} ACCEPT after DROP "
                            f"for ingress {iface}")
        if any("h4-source-contain" in rule for rule in rules) and \
                "h4-source-contain" not in rules[-1]:
            bad += fail(f"mutations: {entry.get('id')} source containment "
                        "is not the final rule")

    assertions = man.get("assertions", [])
    if len(assertions) < 5:
        bad += fail("mutations: expected at least five assertions")
    for entry in assertions:
        for field in ("id", "target", "object", "identity", "claim", "evidence"):
            if not entry.get(field):
                bad += fail(f"mutations: assertion {entry.get('id')} missing {field}")

    behavior = man.get("failure_behaviour", {})
    for drill in REQUIRED_DRILLS:
        if not behavior.get(drill):
            bad += fail(f"mutations: failure_behaviour missing {drill}")

    failure_evidence = man.get("failure_evidence", {})
    for drill in REQUIRED_DRILLS:
        rel = failure_evidence.get(drill)
        if not rel:
            bad += fail(f"mutations: failure_evidence missing {drill}")
            continue
        path = ROOT / str(rel)
        if not path.is_file():
            bad += fail(f"mutations: failure evidence missing for {drill}: {path}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"(?m)^H4_REHEARSAL_RESULT ", text):
            bad += fail(f"mutations: failure evidence for {drill} "
                        "lacks a rehearsal result")

    order = man.get("cleanup_order", [])
    if len(order) < 10:
        bad += fail("mutations: cleanup_order must have the full ordered sequence")
    if not any("never forced" in str(step) or "normal module removal" in str(step)
               for step in order):
        bad += fail("mutations: cleanup_order must state normal module removal")
    return bad


def check_physical(bad: int, cand: dict, gates: dict) -> int:
    """Validate the publication-safe physical execution record."""
    try:
        p = load("physical.json")
    except (OSError, json.JSONDecodeError) as exc:
        return bad + fail(f"physical: load: {exc}")
    if p.get("schema_version") != "1.0" or p.get("phase") != "H4":
        bad += fail("physical: unexpected schema/phase")
    if p.get("mode") != "physical":
        bad += fail("physical: mode must be physical")
    if p.get("execution_head") != PHYSICAL_EXECUTION_HEAD:
        bad += fail("physical: unexpected execution head")
    c = p.get("candidate", {})
    if (c.get("sha256") != CANDIDATE or c.get("size") != 19452
            or c.get("changed") is not False):
        bad += fail("physical: candidate identity mismatch")
    h = p.get("harness", {})
    archive = ROOT / "manifests/h4/evidence/h4-legacy.physical.sh"
    if h.get("sha256") != sha256(archive):
        bad += fail("physical: archived harness hash mismatch")
    if "macvlan" not in str(p.get("transport", "")):
        bad += fail("physical: transport must record the macvlan attach")

    auth = p.get("authorization", {})
    for key in ("owner_confirmed", "maintenance_window", "owner_present",
                "local_power_access", "independent_wired_recovery",
                "independent_observer", "single_peer_overlay_confirmed",
                "recovery_package_verified"):
        if auth.get(key) is not True:
            bad += fail(f"physical.authorization.{key} must be true")
    if auth.get("recovery_rehearsed") is not False:
        bad += fail("physical.authorization.recovery_rehearsed must be false")

    m = p.get("module", {})
    if m.get("insmod") != "PASS" or m.get("rmmod") != "PASS":
        bad += fail("physical: one normal insmod and rmmod must pass")
    if m.get("forced") is not False or m.get("refs_at_removal") != 0:
        bad += fail("physical: module removal must be normal with zero references")

    expected = {
        "H4-A": (16, 1, 0),
        "H4-B": (7, 0, 0),
        "H4-C": (7, 0, 0),
        "H4-D": (5, 0, 0),
        "H4-E": (27, 0, 0),
        "H4-F": (15, 0, 0),
        "H4-G": (30, 0, 4),
        "teardown": (25, 0, 0),
    }
    cps = p.get("checkpoints", {})
    for name, (pass_n, fail_n, obs_n) in expected.items():
        entry = cps.get(name, {})
        if (entry.get("pass") != pass_n or entry.get("fail") != fail_n
                or entry.get("observations", 0) != obs_n):
            bad += fail(f"physical: {name} counts mismatch")
    t = p.get("totals", {})
    if (t.get("pass") != 132 or t.get("fail") != 1
            or t.get("observations") != 4):
        bad += fail("physical: totals must be 132/1/4")

    f = p.get("failure", {})
    if (f.get("checkpoint") != "H4-A"
            or f.get("classification") != "HARNESS_INVOCATION_PORTABILITY"):
        bad += fail("physical: failure must record the H4-A invocation failure")
    if f.get("mandatory_assertion_satisfied") is not False:
        bad += fail("physical: the failed H4-A assertion must not be satisfied")
    if p.get("decision") != "FAIL":
        bad += fail("physical: decision must be FAIL")
    if p.get("teardown") != "PASS" or p.get("production_invariants") != "PASS":
        bad += fail("physical: teardown and production invariants must pass")
    inv = p.get("invariants", {})
    if (inv.get("erx_pre_post") != "INVARIANTS PASS"
            or inv.get("observer_down_intervals") != 0):
        bad += fail("physical: invariant comparison or observer record mismatch")
    res = p.get("resources", {})
    for key in ("mem_available_kb_min", "rootfs_free_kb_min",
                "tmp_free_kb_min", "load_max"):
        if not isinstance(res.get(key), (int, float)):
            bad += fail(f"physical: resources.{key} missing")
    if "MemAvailable" not in str(res.get("floor_breach", "")):
        bad += fail("physical: the memory-floor breach must be recorded")
    for key in ("security_waiver", "production_ready", "h5_started"):
        if p.get(key) is not False:
            bad += fail(f"physical: {key} must be false")
    if p.get("stock_core_residual") != "unwaived":
        bad += fail("physical: stock-core residual must be unwaived")
    if len(p.get("observations", [])) != 4:
        bad += fail("physical: exactly four classified observations must be recorded")
    return bad


def main() -> int:
    bad = 0
    try:
        cand = load("candidate.json")
        gates = load("gates.json")
        rehearsal = load("rehearsal.json")
    except (OSError, json.JSONDecodeError) as exc:
        return fail(f"manifest load: {exc}")

    physical = cand.get("physical_execution") is True

    bad += check_mutations(0, physical)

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

    if physical:
        if cand.get("physical_execution") is not True:
            bad += fail("candidate: physical_execution must be true")
        if cand.get("h4_performed") is not True:
            bad += fail("candidate: h4_performed must be true")
        if cand.get("h4_decision") != "FAIL":
            bad += fail("candidate: h4_decision must be FAIL")
        if gates.get("physical_execution") is not True:
            bad += fail("gates: physical_execution must be true")
        if gates.get("owner_authorized") is not True:
            bad += fail("gates: owner_authorized must be true")
        if gates.get("decision") != "FAIL":
            bad += fail("gates: decision must be FAIL")
    else:
        if cand.get("physical_execution") is not False:
            bad += fail("candidate: physical_execution must be false")
        if cand.get("h4_performed") is not False:
            bad += fail("candidate: h4_performed must be false")
        if gates.get("physical_execution") is not False:
            bad += fail("gates: physical_execution must be false")
        if gates.get("owner_authorized") is not False:
            bad += fail("gates: owner_authorized must be false")
    if cand.get("security_waiver") is not False:
        bad += fail("candidate: security_waiver must be false")
    if cand.get("stock_core_residual") != "unwaived":
        bad += fail("candidate: stock-core residual must be unwaived")
    if cand.get("production_ready") is not False:
        bad += fail("candidate: production_ready must be false")
    if cand.get("h5_started") is not False:
        bad += fail("candidate: h5_started must be false")

    for key in ("security_waiver", "production_ready", "h5_started"):
        if gates.get(key) is not False:
            bad += fail(f"gates: {key} must be false")
    if gates.get("stock_core_residual") != "unwaived":
        bad += fail("gates: stock-core residual must be unwaived")

    auth = cand.get("authorization", {})
    if physical:
        for key in ("off_device_preparation", "physical_execution",
                    "owner_confirmed", "maintenance_window", "observer",
                    "shared_overlay_single_peer_confirmed",
                    "erx_production_firewall_authorized",
                    "jayne_macvlan_attach_authorized",
                    "validator_residual_authorized"):
            if auth.get(key) is not True:
                bad += fail(f"candidate.authorization.{key} must be true")
        if auth.get("recovery_rehearsed") is not False:
            bad += fail("candidate.authorization.recovery_rehearsed must be false")
    else:
        for key in ("physical_execution", "owner_confirmed",
                    "maintenance_window", "observer", "recovery_rehearsed",
                    "shared_overlay_single_peer_confirmed",
                    "erx_production_firewall_authorized",
                    "jayne_macvlan_attach_authorized",
                    "validator_residual_authorized"):
            if auth.get(key) is not False:
                bad += fail(f"candidate.authorization.{key} must be false")
    g = gates.get("gates", {})
    for gate_name, gate in g.items():
        for rel in str(gate.get("evidence", "")).split(","):
            rel = rel.strip()
            if rel and not (ROOT / rel).exists():
                bad += fail(f"gates: {gate_name} missing evidence {rel}")
    required_gates = PHYSICAL_GATES if physical else REQUIRED_GATES
    for name, status in required_gates.items():
        if g.get(name, {}).get("status") != status:
            bad += fail(f"gates: {name} must be {status}")
    if physical:
        bad += check_physical(bad, cand, gates)

    if rehearsal.get("status") != "PASS":
        bad += fail("rehearsal: status must be PASS")
    if rehearsal.get("physical_authorized") is not False:
        bad += fail("rehearsal: physical_authorized must be false")
    if rehearsal.get("security_waiver") is not False:
        bad += fail("rehearsal: security_waiver must be false")
    if rehearsal.get("production_ready") is not False:
        bad += fail("rehearsal: production_ready must be false")
    if rehearsal.get("candidate_changed") is not False:
        bad += fail("rehearsal: candidate_changed must be false")
    if rehearsal.get("root_cause", {}).get("implementation_changed") is not False:
        bad += fail("rehearsal: root_cause.implementation_changed must be false")
    if rehearsal.get("fallback", {}).get("module_sha256") != FALLBACK:
        bad += fail("rehearsal: unexpected fallback module")
    if rehearsal.get("exact_artifact_malta", {}).get("forced") is not False:
        bad += fail("rehearsal: exact artifact must not be forced")

    evidence = rehearsal.get("results", {})
    for key in ("full_run", "repeat_run"):
        entry = evidence.get(key, {})
        pass_n = entry.get("pass")
        fail_n = entry.get("fail")
        other_n = entry.get("other", 0)
        if not isinstance(pass_n, int) or pass_n < 80:
            bad += fail(f"rehearsal: {key}.pass must be an integer >= 80")
        if fail_n != 0:
            bad += fail(f"rehearsal: {key}.fail must be 0")
        if not isinstance(other_n, int) or other_n < 0:
            bad += fail(f"rehearsal: {key}.other must be a non-negative integer")
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing evidence {path}")
            continue
        if sha256(path) != entry.get("evidence_sha256"):
            bad += fail(f"rehearsal: evidence hash mismatch {path}")
        marker = (f"H4_REHEARSAL_RESULT pass={pass_n} fail=0 "
                  f"other={other_n}")
        if marker not in path.read_text(encoding="utf-8", errors="replace"):
            bad += fail(f"rehearsal: {path} missing marker {marker!r}")

    pre = evidence.get("pre_hardening_runs", {})
    for key in ("full_run", "repeat_run"):
        entry = pre.get(key, {})
        pass_n = entry.get("pass")
        if not isinstance(pass_n, int) or entry.get("fail") != 0:
            bad += fail(
                f"rehearsal: pre_hardening_runs.{key} must pass with 0 fail")
            continue
        bad += check_evidence(
            f"rehearsal: pre_hardening_runs.{key}", entry,
            f"H4_REHEARSAL_RESULT pass={pass_n} fail=0 other=4")

    stress = evidence.get("receiver_stress", {})
    if stress.get("iterations") != 12:
        bad += fail("rehearsal: receiver_stress.iterations must be 12")
    if stress.get("checkpoint_records") != 180:
        bad += fail("rehearsal: receiver_stress.checkpoint_records must be 180")
    if stress.get("teardown_records") != 4:
        bad += fail("rehearsal: receiver_stress.teardown_records must be 4")
    pass_n = stress.get("pass")
    if not isinstance(pass_n, int) or stress.get("fail") != 0:
        bad += fail("rehearsal: receiver_stress must pass with 0 fail")
    if pass_n != stress.get("checkpoint_records", 0) + \
            stress.get("teardown_records", 0):
        bad += fail("rehearsal: receiver_stress pass must equal "
                    "checkpoint_records + teardown_records")
    bad += check_evidence(
        "rehearsal: receiver_stress", stress,
        f"H4_REHEARSAL_RESULT pass={pass_n} fail=0 other=0")
    stress_path = ROOT / str(stress.get("evidence", ""))
    if stress_path.is_file():
        text = stress_path.read_text(encoding="utf-8", errors="replace")
        if text.count("H4_F_ITERATION") != 12:
            bad += fail("rehearsal: receiver_stress must contain 12 "
                        "H4_F_ITERATION markers")

    repro = evidence.get("flake_reproduction", {})
    if repro.get("delay_seconds") != 12:
        bad += fail("rehearsal: flake_reproduction.delay_seconds must be 12")
    driver = ROOT / str(repro.get("driver", ""))
    if not driver.is_file():
        bad += fail(f"rehearsal: flake_reproduction driver missing {driver}")
    bad += check_evidence("rehearsal: flake_reproduction", repro,
                          "H4F_DELAY_REPRO")
    repro_path = ROOT / str(repro.get("evidence", ""))
    if repro_path.is_file():
        text = repro_path.read_text(encoding="utf-8", errors="replace")
        if "timeout_in_poll=False" not in text:
            bad += fail("rehearsal: flake_reproduction must record "
                        "timeout_in_poll=False")
        if "H4F_DELAY_REPRO reproduced=True" not in text:
            bad += fail("rehearsal: flake_reproduction must record "
                        "reproduced=True")

    minimal = evidence.get("minimal_reproduction", {})
    for stage in ("t0", "t1", "probe"):
        entry = minimal.get(stage, {})
        pass_n = entry.get("pass")
        if not isinstance(pass_n, int) or entry.get("fail") != 0:
            bad += fail(f"rehearsal: minimal {stage} must pass with 0 fail")
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing minimal evidence {path}")
            continue
        if sha256(path) != entry.get("evidence_sha256"):
            bad += fail(f"rehearsal: minimal evidence hash mismatch {path}")
        marker = f"MINIMAL_RESULT stage={stage} pass={pass_n} fail=0"
        if marker not in path.read_text(encoding="utf-8", errors="replace"):
            bad += fail(f"rehearsal: {path} missing marker {marker!r}")

    abort = evidence.get("abort_drill", {})
    if not isinstance(abort.get("pass"), int):
        bad += fail("rehearsal: abort pass must be an integer")
    if abort.get("fail") != abort.get("expected_fail", 1):
        bad += fail("rehearsal: abort fail must equal expected_fail")
    path = ROOT / str(abort.get("evidence", ""))
    if not path.is_file():
        bad += fail(f"rehearsal: missing abort evidence {path}")
    else:
        if sha256(path) != abort.get("evidence_sha256"):
            bad += fail(f"rehearsal: abort evidence hash mismatch {path}")
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in ("H4_ABORTED checkpoint=H4-B",
                       "teardown (all experimental state removed)"):
            if marker not in text:
                bad += fail(f"rehearsal: {path} missing abort marker {marker!r}")

    preserve = evidence.get("preserve_drill", {})
    if preserve:
        if preserve.get("exit_status") != 3:
            bad += fail("rehearsal: the preserve drill must record exit status 3")
        path = ROOT / str(preserve.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing preserve evidence {path}")
        else:
            if sha256(path) != preserve.get("evidence_sha256"):
                bad += fail(f"rehearsal: preserve evidence hash mismatch {path}")
            text = path.read_text(encoding="utf-8", errors="replace")
            for marker in preserve.get("markers", []):
                if marker not in text:
                    bad += fail(f"rehearsal: {path} missing preserve marker "
                                f"{marker!r}")
        snapshot = ROOT / str(preserve.get("state_snapshot", ""))
        if not snapshot.is_file():
            bad += fail(f"rehearsal: missing preserved-state snapshot {snapshot}")
        elif sha256(snapshot) != preserve.get("state_snapshot_sha256"):
            bad += fail(f"rehearsal: preserved-state snapshot hash mismatch "
                        f"{snapshot}")

    for name, entry in evidence.get("drills", {}).items():
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing drill evidence {path}")
            continue
        if sha256(path) != entry.get("evidence_sha256"):
            bad += fail(f"rehearsal: drill evidence hash mismatch {path}")
        text = path.read_text(encoding="utf-8", errors="replace")
        marker = (f"H4_REHEARSAL_RESULT pass={entry.get('pass')} "
                  f"fail={entry.get('fail')}")
        if marker not in text:
            bad += fail(f"rehearsal: {path} does not record {marker!r}")

    for key in ("full_run", "repeat_run"):
        entry = evidence.get(key, {})
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in (
            "UNSUPPORTED: G: trusted SRH-bearing raw injection",
            "UNSUPPORTED: G: trusted SRH-less raw injection",
            "NATIVE_REJECTION:",
            "NOT_QUALIFIED:",
        ):
            if marker not in text:
                bad += fail(f"rehearsal: {path} missing observation {marker!r}")

    for label, key in (("sysctl matrix", "sysctl_matrix"),
                       ("transport selection", "transport_selection")):
        entry = evidence.get(key, {})
        if not entry:
            continue
        path = ROOT / str(entry.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing {label} evidence {path}")
            continue
        if sha256(path) != entry.get("evidence_sha256"):
            bad += fail(f"rehearsal: {label} evidence hash mismatch {path}")
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in entry.get("markers", []):
            if marker not in text:
                bad += fail(f"rehearsal: {path} missing {label} marker "
                            f"{marker!r}")

    for flake in rehearsal.get("flakes", []):
        path = ROOT / str(flake.get("evidence", ""))
        if not path.is_file():
            bad += fail(f"rehearsal: missing flake evidence {path}")
            continue
        if sha256(path) != flake.get("evidence_sha256"):
            bad += fail(f"rehearsal: flake evidence hash mismatch {path}")
        if flake.get("fail", 0) < 1:
            bad += fail("rehearsal: a classified flake must record at least one failure")
        if "negative-receiver" not in str(flake.get("classification", "")):
            bad += fail("rehearsal: flake classification missing")

    probe = evidence.get("exact_artifact_probe", {})
    path = ROOT / str(probe.get("evidence", ""))
    if not path.is_file():
        bad += fail(f"rehearsal: missing evidence {path}")
    else:
        if sha256(path) != probe.get("evidence_sha256"):
            bad += fail(f"rehearsal: evidence hash mismatch {path}")
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in ("PROBE_SRV6_RC=1", "relocation overflow"):
            if marker not in text:
                bad += fail(f"rehearsal: {path} missing marker {marker!r}")

    if bad:
        return 1
    if physical:
        print("H4 manifest check passed (physical execution FAIL at H4-A; "
              "H4-B through H4-G PASS; teardown/invariants PASS; "
              "decision FAIL)")
    else:
        print("H4 manifest check passed (off-device rehearsal PASS; "
              "physical owner gate awaiting authorization)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
