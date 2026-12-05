#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the SR-II manifests and evidence references."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "manifests" / "sr-ii"


def main() -> int:
    errors: list[str] = []
    checks = 0

    artifacts = json.loads((MAN / "artifacts.json").read_text())
    gates = json.loads((MAN / "gates.json").read_text())
    checks += 2

    for key in ("schema_version", "phase", "baseline_commit", "branch", "module",
                "environment_a", "environment_b", "unresolved"):
        if key not in artifacts:
            errors.append(f"artifacts.json missing {key}")
    checks += 1

    if artifacts["module"]["mips"]["imports_missing"] != 0:
        errors.append("MIPS imports_missing must be zero")
    if artifacts["module"]["x86"]["imports_missing"] != 0:
        errors.append("x86 imports_missing must be zero")
    checks += 2

    allowed = {"PASS", "FAIL", "BLOCKED", "NOT TESTED"}
    for name, gate in gates.get("gates", {}).items():
        status = gate.get("status")
        if status not in allowed:
            errors.append(f"gate {name}: invalid status {status!r}")
    checks += 1

    for rel in (
        artifacts["environment_a"]["test_log"],
        artifacts["environment_b"]["evidence"],
        artifacts["environment_a"]["kernel_config"],
        "manifests/sr-ii/evidence/mips-build.log",
        "manifests/sr-ii/evidence/mips-imports.txt",
    ):
        path = ROOT / rel
        if not path.exists():
            errors.append(f"evidence missing: {rel}")
    checks += 1

    mips_log = (MAN / "evidence" / "mips-build.log").read_text()
    if "WARNING:" in mips_log:
        errors.append("MIPS build log contains a modpost warning")
    checks += 1
    mips_imports = [
        line for line in (MAN / "evidence" / "mips-imports.txt").read_text().splitlines()
        if " U " in line
    ]
    if len(mips_imports) != artifacts["module"]["mips"]["imports"]:
        errors.append(
            f"MIPS import count {len(mips_imports)} != manifest "
            f"{artifacts['module']['mips']['imports']}"
        )
    checks += 1

    with (MAN / "backports.csv").open(newline="") as handle:
        reader = csv.DictReader(handle)
        expected = [
            "commit", "component", "issue", "applicability",
            "disposition", "regression", "residual",
        ]
        if reader.fieldnames != expected:
            errors.append(f"backports.csv header {reader.fieldnames} != {expected}")
        else:
            rows = list(reader)
            if not rows:
                errors.append("backports.csv has no rows")
            for row in rows:
                commit = row["commit"]
                if len(commit) != 12 or any(c not in "0123456789abcdef" for c in commit):
                    errors.append(f"backports.csv invalid commit {commit!r}")
                    break
    checks += 1

    if errors:
        print("SR-II manifest check: FAILED", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print(f"SR-II manifest check: OK ({checks} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
