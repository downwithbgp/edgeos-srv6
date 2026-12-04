#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Regression for the H7-P shared physical mutation lock.

The host/router endpoints are stubbed by temporary lock files and
``H7P_ROUTER_LOCK=0``; the real router lock protocol is exercised by the
physical campaigns.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "scripts" / "h7" / "physical_lock.py"

passed = 0
failed = 0


def ok(name: str) -> None:
    global passed
    passed += 1
    print(f"PASS: {name}")


def bad(name: str, detail: str = "") -> None:
    global failed
    failed += 1
    print(f"FAIL: {name}" + (f" ({detail})" if detail else ""), file=sys.stderr)


def check(name: str, cond: bool, detail: str = "") -> None:
    ok(name) if cond else bad(name, detail)


def env_for(tmp: Path) -> dict:
    e = dict(os.environ)
    e.update({
        "H7P_HOST_LOCK": str(tmp / "host.lock"),
        "H7P_SADR_LOCK": str(tmp / "sadr.lock"),
        "H7P_OWNER_RECORD": str(tmp / "owner.json"),
        "H7P_ROUTER_LOCK": "0",
    })
    return e


def run(env: dict, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(LOCK), *args], env=env,
                          text=True, capture_output=True, timeout=timeout)


def hold_lock(path: Path, tmp: Path, seconds: int = 20) -> subprocess.Popen:
    holder = tmp / "holder.py"
    holder.write_text(
        "import fcntl, os, sys, time\n"
        "fd=os.open(sys.argv[1], os.O_RDWR|os.O_CREAT, 0o600)\n"
        "fcntl.flock(fd, fcntl.LOCK_EX)\n"
        "print('HELD', flush=True)\n"
        "time.sleep(int(sys.argv[2]))\n")
    p = subprocess.Popen([sys.executable, str(holder), str(path), str(seconds)],
                         stdout=subprocess.PIPE, text=True)
    line = p.stdout.readline() if p.stdout else ""
    check(f"holder acquired {path.name}", "HELD" in line, line.strip())
    return p


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="h7p-lock-"))
    env = env_for(tmp)
    marker = tmp / "ran"

    # free
    r = run(env, "check")
    check("check reports free", r.returncode == 0 and "free" in r.stdout,
          r.stdout + r.stderr)

    # normal run
    r = run(env, "run", "--project", "test", "--purpose", "normal", "--",
            sys.executable, "-c", f"open({str(marker)!r}, 'w').write('ok')")
    check("normal run executes the command", r.returncode == 0)
    check("normal run releases the host lock", not (tmp / "host.lock").exists()
          or run(env, "check").returncode == 0)
    check("normal run removes the owner record",
          not (tmp / "owner.json").exists())
    check("command ran", marker.is_file())

    # owner record contents and cleanup
    marker.unlink()
    r = run(env, "run", "--project", "h7p", "--purpose", "record", "--",
            sys.executable, "-c",
            "import json,os;"
            f"d=json.load(open({str(tmp / 'owner.json')!r}));"
            "print(d['project'], d['purpose'], d['pid'])")
    check("owner record is visible while held",
          r.returncode == 0 and "h7p record" in r.stdout, r.stdout + r.stderr)

    # failing command still releases
    r = run(env, "run", "--project", "test", "--purpose", "fail", "--",
            sys.executable, "-c", "raise SystemExit(7)")
    check("failing command preserves its exit status", r.returncode == 7,
          str(r.returncode))
    check("failing command releases the lock", run(env, "check").returncode == 0)
    check("failing command removes the owner record",
          not (tmp / "owner.json").exists())

    # conflict: host lock
    marker.unlink(missing_ok=True)
    holder = hold_lock(tmp / "host.lock", tmp)
    try:
        r = run(env, "run", "--project", "test", "--purpose", "conflict", "--",
                sys.executable, "-c", f"open({str(marker)!r}, 'w').write('x')")
        check("host conflict exits 3", r.returncode == 3, str(r.returncode))
        check("host conflict does not run the command", not marker.exists())
        check("host conflict is diagnosed", "BLOCKED" in r.stderr,
              r.stderr.strip())
    finally:
        holder.send_signal(signal.SIGTERM)
        holder.wait(timeout=5)

    # conflict: SADR lock
    holder = hold_lock(tmp / "sadr.lock", tmp)
    try:
        r = run(env, "run", "--project", "test", "--purpose", "conflict", "--",
                sys.executable, "-c", "raise SystemExit(0)")
        check("SADR conflict exits 3", r.returncode == 3, str(r.returncode))
    finally:
        holder.send_signal(signal.SIGTERM)
        holder.wait(timeout=5)

    # killed holder releases
    p = subprocess.Popen(
        [sys.executable, str(LOCK), "run", "--project", "test",
         "--purpose", "killed", "--", sys.executable, "-c",
         "import time; time.sleep(30)"],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(1)
    p.kill()
    p.wait(timeout=5)
    time.sleep(0.3)
    r = run(env, "check")
    check("killed holder releases the lock", r.returncode == 0,
          r.stdout + r.stderr)
    check("killed holder leaves a stale owner record for diagnosis",
          (tmp / "owner.json").exists())
    record = json.loads((tmp / "owner.json").read_text())
    record["pid"] = 999999
    record["expires_at"] = "2000-01-01T00:00:00Z"
    (tmp / "owner.json").write_text(json.dumps(record))
    r = run(env, "force-release")
    check("force-release clears the stale killed-holder record",
          r.returncode == 0 and not (tmp / "owner.json").exists(),
          r.stdout + r.stderr)

    # status
    r = run(env, "status")
    check("status reports free", r.returncode == 0 and '"host_lock_held": false'
          in r.stdout, r.stdout)

    # force-release refuses a live owner, removes an expired dead record
    (tmp / "owner.json").write_text(json.dumps({
        "pid": os.getpid(), "expires_at": "2999-01-01T00:00:00Z"}))
    r = run(env, "force-release")
    check("force-release refuses a live owner", r.returncode != 0)
    (tmp / "owner.json").write_text(json.dumps({
        "pid": 999999, "expires_at": "2000-01-01T00:00:00Z"}))
    r = run(env, "force-release")
    check("force-release removes an expired dead record",
          r.returncode == 0 and not (tmp / "owner.json").exists(),
          r.stdout + r.stderr)

    print(f"H7P_LOCK_RESULT pass={passed} fail={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
