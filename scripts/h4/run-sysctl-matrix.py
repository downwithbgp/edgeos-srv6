#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""ER-X `seg6_enabled` / forwarding / tunnel-source matrix.

Runs the macvlan-transport rehearsal once per combination and records which
SRv6 paths work under each setting.  The matrix answers one question with
evidence: what is the minimum ER-X forwarding/tunnel-source configuration the
qualified implementation actually needs?

Combinations (global `all.seg6_enabled`, ingress `eth0.seg6_enabled`):

    S0  0/0    S1  1/0    S2  0/1    S3  1/1

The forwarding matrix covers `all.forwarding`/ingress forwarding 0-1 and
`tunsrc` set/unset.  Each run executes the same rehearsal checkpoints, so the
per-path verdicts are comparable.  The matrix never changes the qualified SRv6
implementation; it only changes the endpoint's own sysctls.

Every run is a disposable Malta guest and disposable host namespaces.  No
physical ER-X is touched; the matrix is labelled reference-build evidence.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DRIVER = REPO / "scripts" / "h4" / "run-rehearsal.py"
OUT = REPO / ".work" / "h4" / "sysctl-matrix"

SEG6_COMBOS = (
    ("S0", 0, 0),
    ("S1", 1, 0),
    ("S2", 0, 1),
    ("S3", 1, 1),
)
FWD_COMBOS = (
    ("F00-T1", 0, 0, 1),
    ("F11-T1", 1, 1, 1),
    ("F11-T0", 1, 1, 0),
)

# Checkpoints that exercise each path.  B: encapsulation and Jayne End.DT6,
# C: ER-X End.DT6 receive, D: ER-X End.X and multi-segment.
#
# H4-G's raw SRH-bearing and SRH-less injections are already classified
# UNSUPPORTED in the full run at the maximum setting S3 (all and ingress
# seg6_enabled both 1): the standalone implementation does not decap a raw
# SRH frame from the wire.  A lower setting therefore cannot improve that
# path, and the matrix omits it rather than spending a run per combination to
# re-measure the same non-result.  The G boundary negatives are covered by the
# full rehearsals, not by the matrix.
CHECKPOINTS = {"seg6": "B,C,D", "forwarding": "B,C"}


def run_case(name: str, guest_env: str, only: str, skip_build: bool,
             log: Path) -> dict:
    summary = OUT / f"{name}.json"
    cmd = [sys.executable, str(DRIVER), "--transport", "macvlan",
           "--only", only, "--guest-env", guest_env,
           "--summary-out", str(summary)]
    if skip_build:
        cmd.append("--skip-build")
    with open(log, "w", encoding="utf-8") as fh:
        proc = subprocess.run(cmd, text=True, stdout=fh,
                              stderr=subprocess.STDOUT)
    result = {"case": name, "guest_env": guest_env, "rc": proc.returncode,
              "log": str(log.relative_to(REPO)), "paths": {}}
    if summary.is_file():
        data = json.loads(summary.read_text())
        result["pass"] = data.get("pass")
        result["fail"] = data.get("fail")
        result["other"] = data.get("other")
        for entry in data.get("results", []):
            test = entry.get("test", "")
            status = entry.get("status")
            if not (test.startswith("B:") or test.startswith("C:")
                    or test.startswith("D:") or test.startswith("G:")):
                continue
            # Reduce to one verdict per path family.
            if "encap" in test.lower() or test.startswith("B:"):
                path = "encapsulation/End.DT6 (Jayne)"
            elif test.startswith("C:"):
                path = "End.DT6 (ER-X)"
            elif test.startswith("D:"):
                path = "End.X + multi-segment"
            elif "SRH-bearing" in test:
                path = "SRH-bearing termination"
            elif "SRH-less" in test:
                path = "SRH-less termination"
            elif "locator" in test or "untrusted" in test or "containment" in test:
                path = "boundary negatives"
            else:
                continue
            prev = result["paths"].get(path)
            if prev is None or (status != "PASS" and prev == "PASS"):
                result["paths"][path] = status
    else:
        result["pass"] = result["fail"] = result["other"] = None
        result["paths"]["summary"] = "MISSING"
    observed: dict[str, str] = {}
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    for line in text.splitlines():
        match = re.search(
            r"H4_GUEST_SETTINGS (SEG6_ALL|SEG6_UL|FWD_ALL|FWD_UL|TUNSRC)=(\S+)",
            line)
        if match:
            observed[match.group(1)] = match.group(2)
    result["observed"] = observed
    (OUT / f"{name}.result.json").write_text(
        json.dumps(result, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--matrix", default="both",
                        choices=("seg6", "forwarding", "both"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    if args.matrix in ("seg6", "both"):
        for name, glob, ingress in SEG6_COMBOS:
            env = f"H4_ALL_SEG6={glob} H4_UL_SEG6={ingress}"
            print(f"MATRIX_CASE {name} {env}", flush=True)
            results.append(run_case(name, env, CHECKPOINTS["seg6"],
                                    args.skip_build, OUT / f"{name}.log"))
    if args.matrix in ("forwarding", "both"):
        for name, glob, ingress, tunsrc in FWD_COMBOS:
            env = (f"H4_ALL_FORWARD={glob} H4_UL_FORWARD={ingress} "
                   f"H4_SKIP_TUNSRC={0 if tunsrc else 1}")
            print(f"MATRIX_CASE {name} {env}", flush=True)
            results.append(run_case(name, env, CHECKPOINTS["forwarding"],
                                    args.skip_build, OUT / f"{name}.log"))
    table = OUT / "matrix.json"
    table.write_text(json.dumps({
        "schema_version": "1.0",
        "phase": "H4-R2",
        "mode": "sysctl-matrix",
        "reference_build": True,
        "exact_artifact": "not used on Malta (relocation overflow); "
                          "physical preflight carries the residual",
        "cases": results,
    }, indent=2) + "\n")
    width = max((len(r["case"]) for r in results), default=4)
    for result in results:
        print(f"MATRIX_RESULT {result['case']:<{width}} "
              f"pass={result['pass']} fail={result['fail']} "
              f"other={result['other']}")
        if result.get("observed"):
            print("  observed " + " ".join(
                f"{key}={value}" for key, value in sorted(result["observed"].items())))
        for path, status in sorted(result["paths"].items()):
            print(f"  {path}: {status}")
    # The matrix measures; an expected negative (F00-T1) is data, not a
    # driver failure.  The exit status only says every case completed.
    return 0 if all(r["pass"] is not None for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
