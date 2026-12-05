#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H8-II verdict manifest and its evidence anchors.

Two increments are executed: the real Cilium one-cluster datapath and
the independent PMTUD reproduction, then the two-site Kubernetes
fabric, service lifecycle/convergence and application-MTU
qualification.  The PMTUD root cause, the standalone reproducer and
independent condition B remain NOT_TESTED.  This checker fails closed
on an overclaim, a missing evidence anchor, a changed PMTUD verdict, or
a release/physical/production boundary that was accidentally enabled.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "manifests" / "h8-ii" / "verdicts.json"
DATAPATH = ROOT / "manifests" / "h8-ii" / "evidence" / "h8ii-cilium-datapath.log"
PMTUD_A = ROOT / "manifests" / "h8-ii" / "evidence" / "h8ii-pmtud-a.log"
PMTUD_B = ROOT / "manifests" / "h8-ii" / "evidence" / "h8ii-pmtud-b.log"
TWOSITE = ROOT / "manifests" / "h8-ii" / "evidence" / "h8ii-twosite.log"
LIFECYCLE = ROOT / "manifests" / "h8-ii" / "evidence" / "h8ii-lifecycle.log"
MTU = ROOT / "manifests" / "h8-ii" / "evidence" / "h8ii-mtu.log"
H8 = ROOT / "manifests" / "h8" / "verdicts.json"
ALLOWED = {"PASS", "FAIL", "PARTIAL", "BLOCKED", "NOT_TESTED", "EVALUATED"}


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def main() -> int:
    if not MANIFEST.is_file():
        return fail(f"missing {MANIFEST.relative_to(ROOT)}")
    try:
        data = json.loads(MANIFEST.read_text())
    except ValueError as exc:
        return fail(f"unreadable H8-II manifest: {exc}")

    bad = 0
    if data.get("schema_version") != "1.0":
        bad += fail("schema_version is not 1.0")
    if data.get("phase") != "H8-II":
        bad += fail("phase is not H8-II")
    if data.get("status") != "two-increments-executed-off-device":
        bad += fail("unexpected H8-II status")

    dp = data.get("datapath") or {}
    if not DATAPATH.is_file():
        bad += fail("missing datapath evidence")
    else:
        text = DATAPATH.read_text(errors="replace")
        if dp.get("result_line", "") not in text:
            bad += fail("datapath evidence lacks the recorded result line")
    if dp.get("verdict") != "PASS":
        bad += fail("datapath verdict is not PASS")
    if dp.get("pass") != 31 or dp.get("fail") != 0:
        bad += fail("datapath counts are not 31/0")
    if dp.get("manual_remote_service_route") is not False:
        bad += fail("manual remote service route is not false")
    if "vip" not in dp or "source_behavior" not in dp:
        bad += fail("datapath VIP/source behavior is missing")

    ts = data.get("two_site_core") or {}
    if not TWOSITE.is_file():
        bad += fail("missing two-site evidence")
    else:
        ttext = TWOSITE.read_text(errors="replace")
        if ts.get("result_line", "") not in ttext:
            bad += fail("two-site evidence lacks the recorded result line")
    if ts.get("verdict") != "PASS":
        bad += fail("two-site core verdict is not PASS")
    if ts.get("pass") != 88 or ts.get("fail") != 0:
        bad += fail("two-site core counts are not 88/0")
    if ts.get("manual_remote_service_route") is not False:
        bad += fail("two-site manual remote service route is not false")
    if "two independent IPv6-only kind clusters" not in ts.get("scope", ""):
        bad += fail("two-site scope is incomplete")
    if "decoy rejection" not in ts.get("scope", ""):
        bad += fail("two-site scope omits the isolation/decoy checks")

    iso = data.get("isolation") or {}
    if iso.get("verdict") != "PASS":
        bad += fail("isolation verdict is not PASS")
    if not iso.get("boundary"):
        bad += fail("isolation boundary is not recorded")
    if "none" not in (iso.get("global_table_fallback") or ""):
        bad += fail("isolation global-table fallback is not absent")

    lc = data.get("lifecycle") or {}
    if not LIFECYCLE.is_file():
        bad += fail("missing lifecycle evidence")
    else:
        ltext = LIFECYCLE.read_text(errors="replace")
        if lc.get("result_line", "") not in ltext:
            bad += fail("lifecycle evidence lacks the recorded result line")
        for anchor in ("CONVERGENCE service-deletion-to-vpn-withdrawal",
                       "CONVERGENCE service-deletion-to-encap-withdrawal",
                       "CONVERGENCE cilium-agent-restart-to-delivery",
                       "CONVERGENCE pe-bgpd-restart-to-delivery",
                       "CONVERGENCE locator-withdrawal-to-nondelivery",
                       "LC_ENDPOINT_DRIVEN_WITHDRAWAL=retained",
                       "LC_FIB_STATE_DURING_LOCATOR_WITHDRAWAL=withdrawn-unresolved-locator"):
            if anchor not in ltext:
                bad += fail(f"lifecycle evidence lacks {anchor}")
    if lc.get("verdict") != "PASS":
        bad += fail("lifecycle verdict is not PASS")
    if lc.get("pass") != 17 or lc.get("fail") != 0:
        bad += fail("lifecycle counts are not 17/0")
    if len(lc.get("convergence_seconds") or {}) < 10:
        bad += fail("lifecycle convergence intervals are incomplete")
    if lc.get("external_traffic_policy") != "Cluster":
        bad += fail("lifecycle externalTrafficPolicy is not recorded")

    mt = data.get("application_mtu") or {}
    if not MTU.is_file():
        bad += fail("missing application-MTU evidence")
    else:
        mtext = MTU.read_text(errors="replace")
        if mt.get("result_line", "") not in mtext:
            bad += fail("MTU evidence lacks the recorded result line")
        if "MTU_UNDERLAY=1500 INNER=1436" not in mtext:
            bad += fail("MTU evidence lacks the packet-length accounting")
        if "MTU_BULK" not in mtext or "ok 20" not in mtext:
            bad += fail("MTU evidence lacks the sustained transfer")
        if "MTU_AFTER_REDUCTION below-boundary 1000" not in mtext:
            bad += fail("MTU evidence lacks the underlay-reduction recovery")
    if mt.get("verdict") != "PASS":
        bad += fail("application-MTU verdict is not PASS")
    if mt.get("pass") != 10 or mt.get("fail") != 0:
        bad += fail("application-MTU counts are not 10/0")
    measured = mt.get("measured") or {}
    if measured.get("srv6_overhead_bytes") != 64:
        bad += fail("MTU SRv6 overhead is not 64 bytes")
    if measured.get("effective_inner_mtu") != 1436:
        bad += fail("MTU effective inner MTU is not 1436")
    if not mt.get("deployment_constraint"):
        bad += fail("MTU deployment constraint is not recorded")

    pm = data.get("pmtud") or {}
    for path, label in ((PMTUD_A, "A"), (PMTUD_B, "B")):
        if not path.is_file():
            bad += fail(f"missing PMTUD {label} evidence")
            continue
        if f"H8II_PMTUD_{label}_RESULT pass=3 fail=1" not in path.read_text():
            bad += fail(f"PMTUD {label} evidence is not 3/1")
    if pm.get("verdict") != "FAIL":
        bad += fail("PMTUD verdict is not FAIL")
    if pm.get("capture_artifact") is not False:
        bad += fail("PMTUD is incorrectly classified as a capture artifact")
    if "headend" not in pm.get("first_failing_transition", "").lower():
        bad += fail("PMTUD first failing transition is not the headend")
    for cond in ("A", "B"):
        if not pm.get("conditions", {}).get(cond):
            bad += fail(f"PMTUD condition {cond} is not recorded")
    if pm.get("srv6_overhead_bytes") != 64:
        bad += fail("PMTUD SRv6 overhead is not 64 bytes")
    a_text = PMTUD_A.read_text(errors="replace") if PMTUD_A.is_file() else ""
    b_text = PMTUD_B.read_text(errors="replace") if PMTUD_B.is_file() else ""
    if "OUTER_1400=False" not in a_text or "OUTER_1400=False" not in b_text:
        bad += fail("PMTUD outer-1400 absence is not anchored")
    if "payload length: 1408" not in a_text:
        bad += fail("PMTUD client 1408-byte inner request is not anchored")
    if "1 received" not in a_text or "0 received" not in a_text:
        bad += fail("PMTUD delivery counts are not anchored")
    if "condition B is not independently evaluable" not in b_text:
        bad += fail("PMTUD condition B independence is not anchored")

    verdicts = data.get("verdicts") or {}
    expected = {
        "control_plane": "PASS",
        "dataplane": "PASS",
        "source_behavior": "PASS",
        "two_site_core": "PASS",
        "two_site": "PASS",
        "isolation": "PASS",
        "application_recovery": "PASS",
        "application_mtu": "PASS",
        "pmtud": "FAIL",
    }
    for key, value in expected.items():
        if verdicts.get(key) != value:
            bad += fail(f"verdict {key} is not {value}")
    for key, value in verdicts.items():
        if value not in ALLOWED:
            bad += fail(f"unsupported verdict {key}={value}")

    deferred = data.get("deferred") or {}
    for key in ("pmtud_root_cause", "upstream_relevance",
                "erx_optional_integration"):
        if not deferred.get(key):
            bad += fail(f"deferred note missing: {key}")

    hist = data.get("historical_h8") or {}
    if hist.get("preserved") is not True or hist.get("fabric_result") != "53/54 PASS":
        bad += fail("historical H8 result is not preserved")
    if hist.get("cilium_full_service_path") != "NOT_TESTED":
        bad += fail("historical H8 Cilium full path is not NOT_TESTED")
    if H8.is_file():
        try:
            old = json.loads(H8.read_text())
        except ValueError:
            bad += fail("historical H8 manifest is unreadable")
        else:
            if (old.get("cilium") or {}).get("full_service_path") != "NOT_TESTED":
                bad += fail("historical H8 Cilium full path was changed")
            if (old.get("fabric") or {}).get("result_line") != "H8FABRIC_RESULT pass=53 fail=1":
                bad += fail("historical H8 53/54 result was changed")
    else:
        bad += fail("historical H8 manifest is missing")

    boundaries = data.get("boundaries") or {}
    for key in ("production_cluster_used", "production_routing_used",
                "public_service_exposed", "physical_erx_contacted",
                "ipv4_nat64_dns64_data_plane", "tag_release_merge",
                "production_deployment", "security_waiver"):
        if boundaries.get(key) is not False:
            bad += fail(f"boundary {key} is not false")
    if boundaries.get("d2_recovery_required") is not True:
        bad += fail("D2 recovery boundary is not recorded")
    if boundaries.get("management_plane_ipv4_used") is not True:
        bad += fail("management-plane IPv4 record is missing")

    if bad:
        print(f"H8-II manifest check failed ({bad} issue(s))")
        return 1
    print("H8-II manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
