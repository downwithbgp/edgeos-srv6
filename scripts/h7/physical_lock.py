#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7-P shared physical mutation lock.

No single existing lock spans every project that mutates the ER-X.  This
wrapper therefore holds the union of the real locks, in a fixed order, for
the whole lifecycle (baseline capture, execution, teardown and restoration
verification):

  1. host canonical lock  /run/edgeos-physical-mutation.lock  (new, shared)
  2. host SADR lock       /run/sadr-qualification.lock         (SADR-owned)
  3. router native lock   /run/edgeos-srv6.lock                (reconciler)
  4. EVPN D1 lock         /root.dev/ixd1-rollback/rollback.lock
  5. EVPN instance locks  /run/edgeos-evpn/*/lock and /run/edgeos-frr/*/lock

The router lock is held by a persistent ``flock ... cat`` over the controller
SSH connection; closing stdin (or losing the connection) releases it.  The
local restoration path is deliberately independent of this wrapper.

Usage:
  physical_lock.py run --project h7 --purpose TEXT [--ttl SECONDS] -- CMD...
  physical_lock.py status
  physical_lock.py check
  physical_lock.py force-release
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import json
import os
import select
import shlex
import subprocess
import sys
import time
from pathlib import Path

_RUNTIME = os.environ.get("XDG_RUNTIME_DIR")
if not _RUNTIME:
    _candidate = Path(f"/run/user/{os.getuid()}")
    _RUNTIME = str(_candidate) if _candidate.is_dir() else f"/tmp"
HOST_LOCK = Path(os.environ.get(
    "H7P_HOST_LOCK", str(Path(_RUNTIME) / "edgeos-physical-mutation.lock")))
OWNER_RECORD = Path(os.environ.get(
    "H7P_OWNER_RECORD",
    str(Path(_RUNTIME) / "edgeos-physical-mutation.owner.json")))
SADR_LOCK = Path(os.environ.get(
    "H7P_SADR_LOCK", "/run/sadr-qualification.lock"))
ROUTER_LOCK = "/run/edgeos-srv6.lock"
EVPN_D1_LOCK = "/root.dev/ixd1-rollback/rollback.lock"
EVPN_D2_LOCK = "/root.dev/ixd2-rollback/rollback.lock"
EVPN_D2_MUTEX = "/root.dev/ixd2-rollback/package.mutex"
EVPN_D2_RESTORE = "/root.dev/ixd2-rollback/restore.lock"
EVPN_D2_RESULT = "/root.dev/ixd2-rollback/result"
ROUTER_LOCK_DISABLE = os.environ.get("H7P_ROUTER_LOCK", "1") == "0"
CONFLICT = 3


def _env() -> dict:
    e = dict(os.environ)
    p = Path(os.environ.get(
        "H7P_PHYSICAL_ENV",
        str(Path.home() / "edgeos-srv6-private" / "h4" / "physical.env")))
    if p.is_file():
        for line in p.read_text().splitlines():
            if line.startswith("export "):
                k, _, v = line[7:].partition("=")
                e[k] = v
    return e


def _boot_id() -> str:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return "unknown"


def _git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True,
            cwd=Path(__file__).resolve().parents[2]).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _open_lock(path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    return os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)


def _try_flock(path: Path) -> int | None:
    fd = _open_lock(path)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except OSError as exc:
        os.close(fd)
        if exc.errno in (errno.EACCES, errno.EAGAIN):
            return None
        raise


class RouterLock:
    """Hold a router-side flock over a persistent SSH stdin."""

    def __init__(self, env: dict):
        self.env = env
        self.proc: subprocess.Popen | None = None
        self.held = False

    def acquire(self, timeout: int = 20) -> tuple[bool, str]:
        if ROUTER_LOCK_DISABLE:
            return True, "router lock disabled by H7P_ROUTER_LOCK=0"
        host = self.env.get("H4_ERX_HOST")
        user = self.env.get("H4_ERX_USER", "ubnt")
        if not host:
            return False, "H4_ERX_HOST is not configured"
        remote = (
            f"sudo -n flock -n -E 42 {ROUTER_LOCK} -c "
            f"'echo __H7_ROUTER_LOCKED__; cat >/dev/null'")
        self.proc = subprocess.Popen(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
             "-o", "ControlMaster=no", "-o", "ControlPath=none",
             f"{user}@{host}", remote],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1)
        end = time.time() + timeout
        seen: list[str] = []
        while time.time() < end:
            ready, _, _ = select.select([self.proc.stdout], [], [], 1)
            if ready:
                line = self.proc.stdout.readline()
                if "__H7_ROUTER_LOCKED__" in line:
                    self.held = True
                    return True, line.strip()
                if line:
                    seen.append(line.strip())
            if self.proc.poll() is not None:
                out = self.proc.stdout.read() if self.proc.stdout else ""
                rc = self.proc.returncode
                self.proc = None
                if rc == 42:
                    return False, "router native lock is held"
                return False, f"router lock failed rc={rc}: {out.strip()}"
        self._kill()
        return False, "router lock timeout"

    def _kill(self) -> None:
        if self.proc is not None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
            self.proc = None
        self.held = False

    def release(self) -> None:
        self._kill()


class SudoFlockHolder:
    """Hold a root-owned host lock via a persistent sudo flock."""

    def __init__(self, path: Path):
        self.path = path
        self.proc: subprocess.Popen | None = None

    def acquire(self, timeout: int = 15) -> tuple[bool, str]:
        self.proc = subprocess.Popen(
            ["sudo", "-n", "flock", "-n", "-E", "3", str(self.path),
             "-c", "echo __H7_SUDO_LOCKED__; cat >/dev/null"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1)
        end = time.time() + timeout
        while time.time() < end:
            ready, _, _ = select.select([self.proc.stdout], [], [], 1)
            if ready:
                line = self.proc.stdout.readline()
                if "__H7_SUDO_LOCKED__" in line:
                    return True, line.strip()
            if self.proc.poll() is not None:
                out = self.proc.stdout.read() if self.proc.stdout else ""
                rc = self.proc.returncode
                self.proc = None
                if rc == 3:
                    return False, f"lock is held ({self.path})"
                return False, f"sudo flock failed rc={rc}: {out.strip()}"
        self.release()
        return False, f"sudo flock timeout ({self.path})"

    def release(self) -> None:
        if self.proc is not None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
            self.proc = None


def _probe_router_evpn(env: dict) -> tuple[bool, str]:
    if ROUTER_LOCK_DISABLE:
        return True, "router probe disabled"
    host = env.get("H4_ERX_HOST")
    user = env.get("H4_ERX_USER", "ubnt")
    if not host:
        return False, "H4_ERX_HOST is not configured"
    script = f"""
if [ -f /root.dev/ixd1-rollback/rollback.lock ]; then
  if ! /usr/bin/flock -n {EVPN_D1_LOCK} true 2>/dev/null; then
    echo HELD:{EVPN_D1_LOCK}
  fi
fi
for f in {EVPN_D2_LOCK} {EVPN_D2_MUTEX} {EVPN_D2_RESTORE}; do
  [ -f "$f" ] || continue
  if ! /usr/bin/flock -n "$f" true 2>/dev/null; then
    echo HELD:$f
  fi
done
if [ -f {EVPN_D2_RESULT} ]; then
  if grep -q 'RECOVERY_REQUIRED' {EVPN_D2_RESULT} 2>/dev/null; then
    echo RECOVERY:D2-RECOVERY-REQUIRED
  fi
fi
for f in /run/edgeos-evpn/*/lock /run/edgeos-frr/*/lock; do
  [ -f "$f" ] || continue
  if ! /usr/bin/flock -n "$f" true 2>/dev/null; then
    echo HELD:$f
  fi
done
true
"""
    r = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
         "-o", "ControlMaster=no", "-o", "ControlPath=none",
         f"{user}@{host}", f"sudo -n sh -c {shlex.quote(script)}"],
        text=True, capture_output=True, timeout=30)
    out = r.stdout
    held = [l for l in out.splitlines()
            if l.startswith(("HELD:", "RECOVERY:"))]
    if held:
        return False, ", ".join(held)
    if r.returncode != 0:
        return False, f"router EVPN probe failed rc={r.returncode}: {r.stderr.strip()}"
    return True, "EVPN locks free"


class PhysicalLock:
    def __init__(self, project: str, purpose: str, ttl: int = 21600,
                 env: dict | None = None):
        self.project = project
        self.purpose = purpose
        self.ttl = ttl
        self.env = env or _env()
        self.fds: list[tuple[str, int]] = []
        self.sudo_locks: list[SudoFlockHolder] = []
        self.router = RouterLock(self.env)
        self.owner_path = OWNER_RECORD

    def acquire(self) -> tuple[bool, str]:
        order = (
            ("host", HOST_LOCK),
            ("sadr", SADR_LOCK),
        )
        for name, path in order:
            try:
                fd = _try_flock(path)
            except PermissionError:
                if name != "sadr":
                    raise
                holder = SudoFlockHolder(path)
                ok, detail = holder.acquire()
                if not ok:
                    self.release()
                    return False, f"{name} lock unavailable ({path}): {detail}"
                self.sudo_locks.append(holder)
                continue
            if fd is None:
                self.release()
                return False, f"{name} lock is held ({path})"
            self.fds.append((name, fd))
        ok, detail = self.router.acquire()
        if not ok:
            self.release()
            return False, detail
        ok, detail = _probe_router_evpn(self.env)
        if not ok:
            self.release()
            return False, detail
        record = {
            "project": self.project,
            "purpose": self.purpose,
            "pid": os.getpid(),
            "host_boot_id": _boot_id(),
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "ttl_seconds": self.ttl,
            "expires_at": time.strftime(
                "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + self.ttl)),
            "git_head": _git_head(),
            "router_host": self.env.get("H4_ERX_HOST", ""),
            "locks": [str(HOST_LOCK), str(SADR_LOCK), ROUTER_LOCK,
                      EVPN_D1_LOCK, EVPN_D2_LOCK, EVPN_D2_MUTEX,
                      EVPN_D2_RESTORE],
        }
        self.owner_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.owner_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, indent=2) + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.owner_path)
        return True, "acquired " + ", ".join(n for n, _ in self.fds) + ", router"

    def release(self) -> None:
        self.router.release()
        while self.sudo_locks:
            self.sudo_locks.pop().release()
        for _name, fd in reversed(self.fds):
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
        self.fds.clear()
        try:
            self.owner_path.unlink()
        except FileNotFoundError:
            pass

    def __enter__(self):
        ok, detail = self.acquire()
        if not ok:
            raise SystemExit(f"BLOCKED: {detail}")
        return self

    def __exit__(self, *exc):
        self.release()
        return False


def status() -> int:
    record = None
    if OWNER_RECORD.is_file():
        try:
            record = json.loads(OWNER_RECORD.read_text())
        except ValueError:
            record = {"error": "unreadable owner record"}
    fd = _try_flock(HOST_LOCK)
    held = fd is None
    if fd is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    print(json.dumps({"host_lock_held": held, "owner": record,
                      "host_lock": str(HOST_LOCK)}, indent=2))
    return 1 if held else 0


def check() -> int:
    for name, path in (("host", HOST_LOCK), ("sadr", SADR_LOCK)):
        try:
            fd = _try_flock(path)
        except PermissionError:
            holder = SudoFlockHolder(path)
            ok, detail = holder.acquire()
            holder.release()
            if not ok:
                print(f"BUSY: {name} lock unavailable ({path}): {detail}",
                      file=sys.stderr)
                return CONFLICT
            continue
        if fd is None:
            print(f"BUSY: {name} lock is held ({path})", file=sys.stderr)
            return CONFLICT
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    if not ROUTER_LOCK_DISABLE:
        env = _env()
        router = RouterLock(env)
        ok, detail = router.acquire(timeout=10)
        if not ok:
            print(f"BUSY: {detail}", file=sys.stderr)
            return CONFLICT
        try:
            ok, detail = _probe_router_evpn(env)
        finally:
            router.release()
        if not ok:
            print(f"BUSY: {detail}", file=sys.stderr)
            return CONFLICT
    print("free")
    return 0


def force_release() -> int:
    if OWNER_RECORD.is_file():
        try:
            record = json.loads(OWNER_RECORD.read_text())
        except ValueError:
            record = {}
        expires = record.get("expires_at", "")
        pid = record.get("pid")
        alive = False
        if isinstance(pid, int) and pid > 0:
            try:
                os.kill(pid, 0)
                alive = True
            except OSError:
                alive = False
        if alive:
            print("refusing: recorded owner process is still alive",
                  file=sys.stderr)
            return 1
        if expires and expires > time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                               time.gmtime()):
            print("refusing: owner record has not expired", file=sys.stderr)
            return 1
        OWNER_RECORD.unlink()
        print("owner record removed")
    else:
        print("no owner record")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--project", default="h7")
    r.add_argument("--purpose", default="H7-P physical lifecycle")
    r.add_argument("--ttl", type=int, default=21600)
    r.add_argument("cmd", nargs=argparse.REMAINDER)
    sub.add_parser("status")
    sub.add_parser("check")
    sub.add_parser("force-release")
    args = ap.parse_args()
    if args.command == "status":
        return status()
    if args.command == "check":
        return check()
    if args.command == "force-release":
        return force_release()
    cmd = list(args.cmd)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("run: missing command after --", file=sys.stderr)
        return 2
    lock = PhysicalLock(args.project, args.purpose, args.ttl)
    ok, detail = lock.acquire()
    if not ok:
        print(f"BLOCKED: {detail}", file=sys.stderr)
        return CONFLICT
    try:
        print(f"LOCKED: {detail}", file=sys.stderr)
        return subprocess.run(cmd).returncode
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
