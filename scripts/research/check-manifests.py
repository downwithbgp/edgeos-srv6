#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the SR-I JSON/CSV manifests and their cross-references."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = ROOT / "manifests"
DOCS = ROOT / "docs"
DEFCONFIG = ROOT / "research" / "kernel-config" / "ubnt_er_e50_defconfig"
CONFIG = ROOT / "research" / "kernel-config" / "4.14.54-UBNT.config"

REQUIRED_JSON = {
    "target.json": {
        "schema_version",
        "phase",
        "target",
        "stock_artifacts",
        "effective_srv6_state",
    },
    "artifacts.json": {
        "schema_version",
        "phase",
        "sources",
        "build",
        "ipv6_ko_comparison",
        "probe",
    },
}

REQUIRED_CSV = {
    "kernel-config.csv": ["option", "defconfig", "expanded_config", "confidence", "evidence"],
    "symbol-dependencies.csv": ["symbol", "provider", "export_type", "stock_status", "used_by", "notes"],
    "srv6-fix-inventory.csv": [
        "commit",
        "cve",
        "date",
        "area",
        "summary",
        "applies_4_14_54",
        "stock_reachable",
        "strategy_a",
        "strategy_b",
        "notes",
    ],
    "frr-interop.csv": [
        "frr_behavior",
        "frr_action",
        "netlink_attribute",
        "kernel_action_supported",
        "kernel_attribute_supported",
        "verdict",
        "notes",
    ],
}

REQUIRED_DOCS = [
    "docs/research/stock-capability-report.md",
    "docs/research/vendor-source-provenance.md",
    "docs/research/kernel-config-matrix.md",
    "docs/research/symbol-dependency-matrix.md",
    "docs/research/srv6-security-and-standards-gap.md",
    "docs/architecture/ADR-0001-srv6-implementation-strategy.md",
]


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def parse_defconfig(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            name = line[2 : -len(" is not set")].strip()
            values[name] = "not set"
        elif line.startswith("CONFIG_") and "=" in line:
            name, value = line.split("=", 1)
            values[name] = value
    return values


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    errors: list[str] = []
    checks = 0
    documents: dict[str, dict] = {}

    for name, required in REQUIRED_JSON.items():
        path = MANIFESTS / name
        if not path.exists():
            fail(errors, f"missing {path}")
            continue
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            fail(errors, f"{path}: invalid JSON: {exc}")
            continue
        missing = required - data.keys()
        if missing:
            fail(errors, f"{path}: missing keys {sorted(missing)}")
        documents[name] = data
        checks += 1

    target = documents.get("target.json")
    artifacts = documents.get("artifacts.json")
    if target and artifacts:
        if target["stock_artifacts"]["ipv6_ko_sha256"] != artifacts["ipv6_ko_comparison"]["stock_sha256"]:
            fail(errors, "stock ipv6.ko hash differs between target.json and artifacts.json")
        checks += 1
        if target["stock_artifacts"]["ipv6_ko_size"] != artifacts["ipv6_ko_comparison"]["size"]:
            fail(errors, "stock ipv6.ko size differs between target.json and artifacts.json")
        checks += 1
        if artifacts["probe"]["shimmed"]["unresolved_count"] != 0:
            fail(errors, "shimmed probe unresolved_count must be zero")
        checks += 1
        if not artifacts["build"].get("config_is_shipped"):
            fail(errors, "artifacts.json build.config_is_shipped must be true")
        checks += 1
        config_path = ROOT / artifacts["build"].get("config_path", "")
        config_sha = artifacts["build"].get("config_sha256", "")
        if not config_path.exists():
            fail(errors, f"committed config missing: {config_path}")
        elif config_sha and sha256(config_path) != config_sha:
            fail(errors, "committed config hash does not match artifacts.json")
        checks += 1

    defconfig_values = parse_defconfig(DEFCONFIG) if DEFCONFIG.exists() else {}
    if not DEFCONFIG.exists():
        fail(errors, f"vendor defconfig missing: {DEFCONFIG}")
    if not CONFIG.exists():
        fail(errors, f"expanded config missing: {CONFIG}")

    for name, header in REQUIRED_CSV.items():
        path = MANIFESTS / name
        if not path.exists():
            fail(errors, f"missing {path}")
            continue
        with path.open(newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != header:
                fail(errors, f"{path}: header {reader.fieldnames} != {header}")
                continue
            rows = list(reader)
        if not rows:
            fail(errors, f"{path}: no rows")
        checks += 1

        key = {
            "kernel-config.csv": "option",
            "symbol-dependencies.csv": "symbol",
            "srv6-fix-inventory.csv": "commit",
            "frr-interop.csv": "frr_behavior",
        }[name]
        keys = [row[key] for row in rows]
        if len(keys) != len(set(keys)):
            fail(errors, f"{path}: duplicate {key} values")
        checks += 1

        if name == "kernel-config.csv" and defconfig_values:
            for row in rows:
                option = row["option"]
                expected = defconfig_values.get(option, "absent")
                if row["defconfig"] != expected:
                    fail(
                        errors,
                        f"{path}: {option} defconfig is {row['defconfig']!r}, expected {expected!r}",
                    )
            checks += 1

    fix_path = MANIFESTS / "srv6-fix-inventory.csv"
    if fix_path.exists():
        with fix_path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                commit = row["commit"]
                if len(commit) != 12 or any(c not in "0123456789abcdef" for c in commit):
                    fail(errors, f"{fix_path}: invalid commit id {commit!r}")
                    break
        checks += 1

    for rel in REQUIRED_DOCS:
        if not (ROOT / rel).exists():
            fail(errors, f"missing required document {rel}")
        checks += 1

    if errors:
        print("manifest check: FAILED", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print(f"manifest check: OK ({checks} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
