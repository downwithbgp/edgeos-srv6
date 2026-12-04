#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H8-II verdict manifest and its evidence anchors.

The H8-II first increment is deliberately partial: the real Cilium
one-cluster datapath and the independent PMTUD reproduction are
executed; two-site Kubernetes, lifecycle/convergence and application
MTU qualification are NOT_TESTED.  This checker fails closed on an
overclaim, a missing evidence anchor, a changed PMTUD verdict, or a
release/physical/production boundary that was accidentally enabled.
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
    if data.get("status") != "first-increment-executed-off-device":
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
        "application_recovery": "NOT_TESTED",
        "pmtud": "FAIL",
        "two_site": "NOT_TESTED",
        "isolation": "NOT_TESTED",
        "application_mtu": "NOT_TESTED",
    }
    for key, value in expected.items():
        if verdicts.get(key) != value:
            bad += fail(f"verdict {key} is not {value}")
    for key, value in verdicts.items():
        if value not in ALLOWED:
            bad += fail(f"unsupported verdict {key}={value}")

    deferred = data.get("deferred") or {}
    for key in ("two_site", "lifecycle", "application_mtu",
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
