#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run the H7 FRR startup/lifecycle failure handling lab off-device.

The lab uses stub daemons and two disposable management listeners inside a
container.  It exercises the real guard and watchdog shell scripts:
healthy startup, readiness timeout, startup failure, resource refusal, and
watchdog containment after management loss.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get("H7_FRR_IMAGE", "evpn-frr-lab:10.7.1")
NAME = "h7life"
EVIDENCE = Path("manifests/h7/evidence/h9-frr-lifecycle-lab.log")


def sh(cmd: str, check: bool = True, quiet: bool = False) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       executable="/bin/bash", timeout=300)
    out = r.stdout + r.stderr
    if not quiet and out.strip():
        print(out.rstrip())
    if check and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n{out[-4000:]}")
    return r.returncode, out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default=str(EVIDENCE))
    args = ap.parse_args()
    sh(f"docker rm -f {NAME}", check=False, quiet=True)
    sh(f"docker run -d --name {NAME} --network none --entrypoint sleep "
       f"{IMAGE} infinity", quiet=True)
    try:
        sh(f"docker exec {NAME} mkdir -p /tmp/h7life")
        for src, dst in (
                (REPO / "scripts/h7/frr_guard.sh", "frr_guard.sh"),
                (REPO / "scripts/h7/frr_watchdog.sh", "frr_watchdog.sh"),
                (REPO / "scripts/h7/lifecycle-lab.sh", "lifecycle-lab.sh"),
                (REPO / "scripts/h7/helpers/h7life-mgmt.py", "mgmt.py"),
                (REPO / "scripts/h7/helpers/h7life-mgmt-check.py",
                 "mgmt_check.py")):
            sh(f"docker cp {src} {NAME}:/tmp/h7life/{dst}")
        _, out = sh(f"docker exec {NAME} sh /tmp/h7life/lifecycle-lab.sh",
                     check=False)
    finally:
        sh(f"docker rm -f {NAME}", check=False, quiet=True)
    ev = Path(args.evidence)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text(out)
    return 0 if "H7LIFECYCLE_RESULT pass=" in out and " fail=0" in out else 1


if __name__ == "__main__":
    sys.exit(main())
