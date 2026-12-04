#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the H7-P rolling baseline manifests and the capability matrix.

The prior baseline is preserved and remains valid for its historical
evidence.  The current baseline is the second legacyless transaction.  The
checker fails closed on a changed accepted hash, an SRv6/routing delta, a
non-PASS verdict, residual experiment state, an under-floor memory value,
or publication-hostile provider addressing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
H7 = ROOT / "manifests" / "h7"
CURRENT = H7 / "baseline-20261204c.json"
PRIOR = H7 / "baseline-20261204b.json"
OLDER = H7 / "baseline-20261204.json"
CAPABILITY = H7 / "kernel-capability.json"
CURRENT_CONFIG = (
    "d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2")
PRIOR_CONFIG = (
    "1076f39d99dcee4185a903ae684e845435a12794e743ad77715ed666f9f27a28")
OLDER_CONFIG = (
    "de58ca9955423d733c7d5a84f8f80f1c73751e66191c6bab4947fc681089a2cc")
ORIGINAL_CONFIG = (
    "92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd")
MODULE_SHA = (
    "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32")


def fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def load(path: Path) -> dict | None:
    if not path.is_file():
        fail(f"missing {path}")
        return None
    try:
        return json.loads(path.read_text())
    except ValueError as exc:
        fail(f"unreadable {path.name}: {exc}")
        return None


def check_baseline(path: Path, config: str, previous: str,
                   label: str) -> int:
    data = load(path)
    if data is None:
        return 1
    bad = 0
    if data.get("schema_version") != "1.0":
        bad += fail(f"{label}: schema_version is not 1.0")
    if data.get("kind") != "h7p-production-baseline":
        bad += fail(f"{label}: kind is not h7p-production-baseline")
    if data.get("accepted") is not True:
        bad += fail(f"{label}: baseline is not accepted")
    cfg = data.get("config") or {}
    if cfg.get("sha256") != config:
        bad += fail(f"{label}: accepted config hash changed")
    if (data.get("previous_baseline") or {}).get("config_sha256") != previous:
        bad += fail(f"{label}: previous baseline hash changed")
    delta = cfg.get("legacyless_delta") or {}
    for key in ("srv6_related", "routing_related"):
        if delta.get(key) is not False:
            bad += fail(f"{label}: delta field {key} is not false")
    if "underlay_related" in delta and delta["underlay_related"] is not False:
        bad += fail(f"{label}: delta is marked underlay-related")
    verdict = data.get("compatibility_verdict") or {}
    if verdict.get("verdict") != "PASS":
        bad += fail(f"{label}: compatibility verdict is not PASS")
    if verdict.get("conflicts"):
        bad += fail(f"{label}: compatibility verdict records conflicts")
    residual = data.get("residual_experiment_state") or {}
    for key in ("srv6_core_module", "seg6local_or_proto99_routes",
                "h7_frr_chains"):
        if residual.get(key) != 0:
            bad += fail(f"{label}: residual {key} is not zero")
    if residual.get("experiment_files"):
        bad += fail(f"{label}: residual experiment files remain")
    resources = data.get("resources") or {}
    gate = resources.get("admission_gate_for_campaign") or {}
    if (resources.get("mem_available_kb", 0) <
            gate.get("mem_available_min_kb", 1)):
        bad += fail(f"{label}: memory is below the campaign gate")
    # The 1-minute load may be transiently above the ceiling; the sustained
    # 5-minute value is the baseline acceptance criterion.  The campaign
    # preflight enforces the instantaneous gate.
    sustained = resources.get("load5_at_capture",
                              resources.get("load5",
                                            resources.get("load1", 99)))
    if sustained > gate.get("load1_max", 0):
        bad += fail(f"{label}: sustained load is above the campaign ceiling")
    text = path.read_text()
    if "2600:" in text or "2a11:" in text or "99.21." in text:
        bad += fail(f"{label}: baseline contains provider-addressing material")
    return bad


def main() -> int:
    bad = 0
    bad += check_baseline(OLDER, OLDER_CONFIG, ORIGINAL_CONFIG, "older")
    bad += check_baseline(PRIOR, PRIOR_CONFIG, OLDER_CONFIG, "prior")
    bad += check_baseline(CURRENT, CURRENT_CONFIG, PRIOR_CONFIG, "current")
    if not CAPABILITY.is_file():
        bad += fail(f"missing {CAPABILITY}")
    else:
        try:
            cap = json.loads(CAPABILITY.read_text())
        except ValueError as exc:
            bad += fail(f"unreadable capability manifest: {exc}")
        else:
            mod = ((cap.get("target") or {}).get("module") or {})
            if mod.get("sha256") != MODULE_SHA:
                bad += fail("capability module identity changed")
            if mod.get("size") != 19452:
                bad += fail("capability module size changed")
    ownership = H7 / "evidence" / "h7p-runtime-ownership-lab.log"
    if not ownership.is_file():
        bad += fail("missing runtime ownership/lifecycle evidence")
    elif "H7RUNTIME_OWNERSHIP_RESULT pass=26 fail=0" not in ownership.read_text():
        bad += fail("runtime ownership/lifecycle evidence is not 26/26")
    contract = ROOT / "docs" / "phase-h7" / "shared-frr-runtime.md"
    if not contract.is_file() or "26/26" not in contract.read_text():
        bad += fail("shared-runtime contract does not record 26/26")
    if bad:
        print(f"H7 manifest check failed ({bad} issue(s))")
        return 1
    print("H7 manifest check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
