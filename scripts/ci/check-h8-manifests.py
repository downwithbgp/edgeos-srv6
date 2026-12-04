#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H8 verdict manifest and its evidence anchors.

The checker fails closed on a changed H8 status, a missing or mismatched
evidence result line, a Cilium full-service-path overclaim, an unsupported
verdict, or a missing provenance/limitation record.  It does not run the
Docker labs.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "manifests" / "h8" / "verdicts.json"
FABRIC = ROOT / "manifests" / "h8" / "evidence" / "h8-fabric-lab.log"
CILIUM = ROOT / "manifests" / "h8" / "evidence" / "h8-cilium-lab.log"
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
        return fail(f"unreadable verdict manifest: {exc}")

    bad = 0
    if data.get("schema_version") != "1.0":
        bad += fail("schema_version is not 1.0")
    if data.get("phase") != "H8":
        bad += fail("phase is not H8")
    if data.get("status") != "first-increment-executed-off-device":
        bad += fail("unexpected H8 status")

    fabric = data.get("fabric") or {}
    if not FABRIC.is_file():
        bad += fail("missing fabric evidence log")
    else:
        text = FABRIC.read_text(errors="replace")
        line = fabric.get("result_line", "")
        if line not in text:
            bad += fail("fabric evidence does not contain the recorded result line")
        total = fabric.get("total")
        passed = fabric.get("pass")
        failed = fabric.get("fail")
        if not (isinstance(total, int) and isinstance(passed, int)
                and isinstance(failed, int)):
            bad += fail("fabric counts are not integers")
        elif total != passed + failed:
            bad += fail("fabric pass+fail does not equal total")
        elif failed != 1 or passed != 53:
            bad += fail("fabric counts do not match the recorded 53/54 result")
        if not fabric.get("known_failure"):
            bad += fail("the known MTU/PMTUD failure is not recorded")

    cilium = data.get("cilium") or {}
    if not CILIUM.is_file():
        bad += fail("missing Cilium evidence log")
    else:
        text = CILIUM.read_text(errors="replace")
        if "2001:db8:500::/128" not in text:
            bad += fail("Cilium evidence lacks the advertised service prefix")
        if "Peer Up" not in text:
            bad += fail("Cilium evidence lacks the Peer Up record")
        if cilium.get("full_service_path") != "NOT_TESTED":
            bad += fail("Cilium full service path must remain NOT_TESTED")
        if cilium.get("verdict") != "PASS":
            bad += fail("Cilium advertisement/import verdict is not PASS")
        if "advertisement" not in cilium.get("scope", "").lower():
            bad += fail("Cilium scope does not name advertisement/import")

    seen_items = set()
    for entry in data.get("evaluation") or []:
        item = entry.get("item")
        if not item or item in seen_items:
            bad += fail(f"missing or duplicate evaluation item: {item!r}")
            continue
        seen_items.add(item)
        verdict = entry.get("verdict")
        if verdict not in ALLOWED:
            bad += fail(f"{item}: unsupported verdict {verdict!r}")
        evidence = entry.get("evidence")
        if not evidence:
            bad += fail(f"{item}: no evidence path")
        elif not (ROOT / evidence).is_file():
            bad += fail(f"{item}: missing evidence {evidence}")

    required = {
        "ordinary-ipv6-bgp-service-prefix-from-cilium",
        "site-gateway-service-prefix-import",
        "explicit-export-import-policy",
        "srv6-service-sid-advertisement",
        "dynamic-remote-encapsulation",
        "inter-site-ipv6-service-delivery",
        "service-withdrawal-and-recovery",
        "locator-service-separation",
        "destination-containment",
        "mtu-and-pmtud",
        "global-table-versus-vrf",
        "full-cilium-service-data-path",
        "erx-selective-participant",
    }
    missing = required - seen_items
    if missing:
        bad += fail("missing evaluation items: " + ", ".join(sorted(missing)))
    verdicts = {entry.get("item"): entry.get("verdict")
                for entry in data.get("evaluation") or []}
    if verdicts.get("mtu-and-pmtud") != "PARTIAL":
        bad += fail("MTU/PMTUD verdict is not PARTIAL")
    if verdicts.get("full-cilium-service-data-path") != "NOT_TESTED":
        bad += fail("Cilium full service path is not NOT_TESTED")

    erx = data.get("erx_participant") or {}
    if erx.get("verdict") != "EVALUATED":
        bad += fail("ER-X participant verdict is not EVALUATED")
    if not erx.get("cannot") or not erx.get("not_qualified"):
        bad += fail("ER-X participant limitations are incomplete")
    provenance = erx.get("provenance")
    if not provenance or not (ROOT / provenance).is_file():
        bad += fail("ER-X provenance document is missing")

    boundaries = data.get("boundaries") or {}
    if boundaries.get("production_cluster_used") is not False:
        bad += fail("production cluster use is not false")
    if boundaries.get("public_service_exposed") is not False:
        bad += fail("public service exposure is not false")
    if boundaries.get("physical_erx_contacted") is not False:
        bad += fail("physical ER-X contact is not false")
    if boundaries.get("tag_release_merge") is not False:
        bad += fail("tag/release/merge boundary is not false")

    if bad:
        print(f"H8 manifest check failed ({bad} issue(s))")
        return 1
    print("H8 manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
