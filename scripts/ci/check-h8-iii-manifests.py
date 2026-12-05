#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H8-III verdict manifest and its evidence anchors.

H8-III isolates the SRv6 PMTUD defect.  The checker fails closed on an
overclaim: the PMTUD verdict must still be FAIL, the two-site, lifecycle
and application-MTU verdicts must still be PASS and must not have been
re-measured here, the dst_cache hypothesis must stay rejected for this
kernel, no configuration-only correction may be claimed, and no
release/merge/physical/production boundary may be enabled.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "manifests" / "h8-iii" / "verdicts.json"
EVIDENCE = ROOT / "manifests" / "h8-iii" / "evidence"
H8II = ROOT / "manifests" / "h8-ii" / "verdicts.json"
SELFTEST = ROOT / "test" / "h8-iii" / "srv6_pmtu_notify.sh"
ALLOWED = {"PASS", "FAIL", "PARTIAL", "BLOCKED", "NOT_TESTED", "EVALUATED",
           "ESTABLISHED", "REJECTED", "NONE",
           "FAIL_ON_AFFECTED_PASS_ON_CORRECTED_CONTROL"}


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def main() -> int:
    if not MANIFEST.is_file():
        return fail(f"missing {MANIFEST.relative_to(ROOT)}")
    try:
        data = json.loads(MANIFEST.read_text())
    except ValueError as exc:
        return fail(f"unreadable H8-III manifest: {exc}")

    bad = 0
    if data.get("schema_version") != "1.0":
        bad += fail("schema_version is not 1.0")
    if data.get("phase") != "H8-III":
        bad += fail("phase is not H8-III")
    if data.get("status") != "executed-off-device":
        bad += fail("unexpected H8-III status")
    if data.get("base_commit") != "6e18a41b523c6043430f91542784a7e022cc3af0":
        bad += fail("base commit is not the published H8-II HEAD")

    base = data.get("preserved_baseline") or {}
    for key, want in (("two_site_fabric", "PASS 88/0"),
                      ("lifecycle", "PASS 17/0"),
                      ("application_mtu", "PASS 10/0")):
        if base.get(key) != want:
            bad += fail(f"preserved baseline {key} is not {want}")

    verdicts = data.get("verdicts") or {}
    expected = {
        "two_site_fabric": "PASS",
        "lifecycle": "PASS",
        "application_mtu": "PASS",
        "pmtud": "FAIL",
        "pmtud_root_cause": "ESTABLISHED",
        "condition_a": "FAIL",
        "condition_b": "FAIL",
        "upstream_dst_cache_hypothesis": "REJECTED",
        "configuration_only_correction": "NONE",
    }
    for key, want in expected.items():
        if verdicts.get(key) != want:
            bad += fail(f"verdict {key} is not {want}")
    for key, value in verdicts.items():
        if value not in ALLOWED:
            bad += fail(f"unsupported verdict {key}={value}")

    rc = data.get("root_cause") or {}
    for key in ("statement", "first_failing_transition", "traced_facts"):
        if not rc.get(key):
            bad += fail(f"root cause {key} is missing")

    trace = EVIDENCE / "h8ii-pmtud-trace.log"
    if not trace.is_file():
        bad += fail("missing failing-path trace evidence")
    else:
        text = trace.read_text(errors="replace")
        for anchor in ("H8III_PMTUD_TRACE_RESULT pass=5 fail=0",
                       "icmp6_send type=2 code=0 skb_len=1512",
                       "Icmp6OutPktTooBigs+1",
                       "Icmp6InPktTooBigs+1",
                       "Ip6FragFails+1"):
            if anchor not in text:
                bad += fail(f"trace evidence lacks {anchor!r}")

    cb = data.get("condition_b") or {}
    condb = EVIDENCE / "h8iii-condb.log"
    if cb.get("verdict") != "FAIL":
        bad += fail("condition B verdict is not FAIL")
    if cb.get("independent_of_condition_a") is not True:
        bad += fail("condition B is not recorded as independent of condition A")
    if not condb.is_file():
        bad += fail("missing condition-B evidence")
    else:
        text = condb.read_text(errors="replace")
        if "H8III_CONDB_RESULT pass=7 fail=0" not in text:
            bad += fail("condition-B evidence is not 7/0")
        if "the original sender does not receive a usable PTB" not in text:
            bad += fail("condition-B evidence lacks the sender assertion")

    up = data.get("upstream") or {}
    if up.get("causality") != "REJECTED":
        bad += fail("the dst_cache hypothesis is not rejected")
    if up.get("merged") is not True or up.get("stable") is not True:
        bad += fail("upstream merge/stable status is not recorded")
    commits = up.get("commits") or {}
    if commits.get("seg6_iptunnel") != "c3812651b522":
        bad += fail("upstream seg6_iptunnel commit is not recorded")
    if commits.get("selftest") != "32dfd742f06a":
        bad += fail("upstream selftest commit is not recorded")

    fix = data.get("correction") or {}
    if fix.get("configuration_only") is not False:
        bad += fail("a configuration-only correction is claimed")
    fx = EVIDENCE / "h8iii-fix.log"
    if not fx.is_file():
        bad += fail("missing correction evidence")
    elif "H8III_FIX_RESULT pass=5 fail=0" not in fx.read_text(errors="replace"):
        bad += fail("correction evidence is not 5/0")
    if "not a PMTUD repair" not in fix.get("scope", ""):
        bad += fail("the mitigation is not scoped away from PMTUD")

    rep = data.get("reproducer") or {}
    if not SELFTEST.is_file():
        bad += fail("missing the regression test")
    else:
        stext = SELFTEST.read_text(errors="replace")
        for anchor in ("positive control", "packet too big",
                       "SELFTEST_SCENARIO", "trap cleanup EXIT"):
            if anchor not in stext:
                bad += fail(f"regression test lacks {anchor!r}")
    if rep.get("submitted_upstream") is not False:
        bad += fail("a patch/issue is recorded as submitted")

    ver = data.get("verification") or {}
    if ver.get("ci_run") != 47412174333:
        bad += fail("CI run 47412174333 is not recorded")
    if ver.get("ci_conclusion") != "failure":
        bad += fail("the CI conclusion is not recorded as failure")
    if not ver.get("ci_root_cause") or not ver.get("ci_resolution"):
        bad += fail("the CI failure cause/resolution is not recorded")
    if not ver.get("make_check_after_fix"):
        bad += fail("the post-fix make check result is not recorded")

    bounds = data.get("boundaries") or {}
    for key in ("production_cluster_used", "production_routing_used",
                "public_service_exposed", "physical_erx_contacted",
                "edgeos_module_changed", "ipv4_data_plane", "nat64_dns64",
                "merge", "tag", "release", "security_waiver"):
        if bounds.get(key) is not False:
            bad += fail(f"boundary {key} is not false")
    if bounds.get("d2_recovery_required") is not True:
        bad += fail("D2 recovery boundary is not recorded")

    if H8II.is_file():
        old = json.loads(H8II.read_text())
        if (old.get("verdicts") or {}).get("pmtud") != "FAIL":
            bad += fail("the H8-II PMTUD verdict was changed")
        if (old.get("two_site_core") or {}).get("pass") != 88:
            bad += fail("the H8-II 88/0 fabric result was changed")
    else:
        bad += fail("the H8-II manifest is missing")

    if bad:
        print(f"H8-III manifest check failed ({bad} issue(s))")
        return 1
    print("H8-III manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
