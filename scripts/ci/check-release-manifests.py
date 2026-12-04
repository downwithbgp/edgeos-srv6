#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the experimental 0.2.0 release-candidate manifest.

The candidate is not a release. This checker fails closed on a changed
version/status, a module or package identity mismatch, a missing required
limitation, a documentation path that does not exist, or a release
constraint that was accidentally enabled.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "manifests" / "release" / "0.2.0-experimental.json"
MODULE_SHA = (
    "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32")
PACKAGES = {
    "edgeos-srv6-kmod": ("mipsel", "edgeos-srv6-kmod_0.2.0_mipsel.deb",
                         "e4194e639620f31610246e3608ceb905b6ceaa589a962d41dd246e28d5be5820"),
    "edgeos-srv6": ("all", "edgeos-srv6_0.2.0_all.deb",
                    "ab2f54d0f716df6f53521b71fb2a5f4dd9671e247c03340f437849fee8cf7388"),
}
CONSTRAINTS = ("tag", "release", "merge", "package_publication",
               "production_deployment", "kernel_replacement",
               "security_waiver")


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def main() -> int:
    if not MANIFEST.is_file():
        return fail(f"missing {MANIFEST.relative_to(ROOT)}")
    try:
        data = json.loads(MANIFEST.read_text())
    except ValueError as exc:
        return fail(f"unreadable release manifest: {exc}")

    bad = 0
    if data.get("schema_version") != "1.0":
        bad += fail("schema_version is not 1.0")
    if data.get("release") != "edgeos-srv6":
        bad += fail("release is not edgeos-srv6")
    if data.get("version") != "0.2.0":
        bad += fail("version is not 0.2.0")
    if data.get("status") != "experimental-release-candidate-not-published":
        bad += fail("status is not the unpublished experimental candidate")
    if data.get("release_scope") != "native-static-srv6":
        bad += fail("release scope is not the native static product")
    if data.get("optional_layer") != "frr-integration":
        bad += fail("optional layer is not the FRR integration")
    source = data.get("source_commit", "")
    if not re.fullmatch(r"[0-9a-f]{40}", source):
        bad += fail("source_commit is not a full hex commit")
    if not isinstance(data.get("source_date_epoch"), int):
        bad += fail("source_date_epoch is not an integer")

    module = data.get("module") or {}
    if module.get("name") != "srv6_core.ko":
        bad += fail("module name changed")
    if module.get("size") != 19452:
        bad += fail("module size changed")
    if module.get("sha256") != MODULE_SHA:
        bad += fail("module SHA-256 changed")

    packages = data.get("packages") or {}
    for name, (arch, filename, sha) in PACKAGES.items():
        entry = packages.get(name) or {}
        if entry.get("architecture") != arch:
            bad += fail(f"{name}: architecture changed")
        if entry.get("file") != filename:
            bad += fail(f"{name}: file name changed")
        if not isinstance(entry.get("size"), int) or entry.get("size", 0) <= 0:
            bad += fail(f"{name}: invalid package size")
        if entry.get("sha256") != sha:
            bad += fail(f"{name}: package SHA-256 changed")

    build = data.get("build") or {}
    if build.get("build_result") != "H6_PACKAGE_BUILD_PASS":
        bad += fail("build result is not the recorded PASS")
    if build.get("validate_result") != "H6_PACKAGE_VALIDATE_PASS":
        bad += fail("validate result is not the recorded PASS")
    if build.get("artifacts_committed") is not False:
        bad += fail("artifacts_committed is not false")

    qual = data.get("qualification") or {}
    if "PASS" not in qual.get("native_static_physical", ""):
        bad += fail("native static physical qualification is not PASS")
    if "PARTIAL" not in qual.get("frr_global_table_service", ""):
        bad += fail("global-table service qualification is not PARTIAL")
    if "BLOCKED" not in qual.get("frr_per_vrf_vpn_service", ""):
        bad += fail("per-VRF VPN qualification is not BLOCKED")
    if "PARTIAL" not in qual.get("performance", ""):
        bad += fail("performance qualification is not PARTIAL")
    if "NOT_TESTED" not in qual.get("reboot_persistence", ""):
        bad += fail("reboot persistence is not NOT_TESTED")
    if "UNWAIVED" not in qual.get("stock_core_security_residual", ""):
        bad += fail("stock-core residual is not UNWAIVED")

    for doc in data.get("documentation") or []:
        if not (ROOT / doc).is_file():
            bad += fail(f"missing documentation path: {doc}")

    constraints = data.get("release_constraints") or {}
    for key in CONSTRAINTS:
        if constraints.get(key) is not False:
            bad += fail(f"release constraint {key} is not false")

    if bad:
        print(f"release manifest check failed ({bad} issue(s))")
        return 1
    print("release manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
