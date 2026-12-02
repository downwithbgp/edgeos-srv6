#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Physical H4 session parsing helpers.

These helpers are transport-independent and side-effect-free so the echoed
command/token and CRLF regressions can be tested without a router or SSH.
The persistent SSH session class is used by ``run-physical.py``.
"""
from __future__ import annotations

import re
import subprocess
import threading
import time

PHYSICAL_STAGED_DIR = "/tmp/h4"
PHYSICAL_HARNESS = f"{PHYSICAL_STAGED_DIR}/h4-legacy.sh"

RESOURCE_RE = re.compile(
    r"H4_RESOURCE mem_available_kb=(\d+) rootfs_free_kb=(\S+) "
    r"tmp_free_kb=(\S+) load=([0-9.]+)")


def normalise_crlf(text: str) -> str:
    """Normalise the pty's CRLF output before line/token matching."""
    return text.replace("\r", "")


def line_token(token: str, text: str) -> bool:
    """True only when ``token`` is a complete output line.

    The shell echoes the command line, which may itself contain the token
    (for example ``echo H4_NS_PRESENT || echo H4_NS_ABSENT``).  A substring
    test therefore produces the pre-mutation false abort.  The token must be
    the whole line after CRLF normalisation.
    """
    return re.search(rf"(?m)^{re.escape(token)}$",
                     normalise_crlf(text)) is not None


def find_marker(text: str, marker: str) -> tuple[int | None, int]:
    """Find ``marker<digits>`` and return (rc, end index) or (None, 0).

    The echoed ``echo marker$?`` line contains the marker without digits and
    does not match; the executed echo outputs the exit status.
    """
    match = re.search(re.escape(marker) + r"(\d+)", text)
    if match is None:
        return None, 0
    return int(match.group(1)), match.end()


def rewrite_physical(cmd: str, *, test_dir: str = "/test",
                     staged_dir: str = PHYSICAL_STAGED_DIR,
                     harness: str | None = None,
                     underlay_prefix: str | None = None) -> str:
    """Map the committed harness's /test paths to the physical staging.

    ``harness`` exists so the controller can pass the single authoritative
    remote path; the default remains the staged path used by the physical
    package.
    """
    cmd = cmd.replace(f"{test_dir}/h4-legacy.sh",
                      harness or f"{staged_dir}/h4-legacy.sh")
    cmd = cmd.replace(f"{test_dir}/sr6inject",
                      f"{staged_dir}/bin/sr6inject")
    cmd = cmd.replace(f"{test_dir}/", f"{staged_dir}/bin/")
    # The reference underlay stand-in prefix used by the H4-G inner-policy
    # route setup is replaced by the physical VXLAN prefix on the target.
    if (underlay_prefix and "table 100 proto 99" in cmd
            and "2001:db8:9000::/64" in cmd):
        cmd = cmd.replace("2001:db8:9000::/64", underlay_prefix)
    return cmd


def parse_erx_resource(text: str) -> dict[str, int | float] | None:
    """Parse the ER-X free/df/loadavg output by mount point."""
    text = normalise_crlf(text)
    mem = re.search(r"(?m)^Mem:\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)", text)
    load = re.search(r"(?m)^(\d+\.\d+) \d+\.\d+", text)
    rows = [line.split() for line in text.splitlines()
            if len(line.split()) >= 6]
    root = next((row for row in rows if row[-1] == "/"), None)
    tmp = next((row for row in rows if row[-1] == "/tmp"), None)
    if not (mem and load and root and tmp):
        return None
    return {
        "mem_available_kb": int(mem.group(1)),
        "rootfs_free_kb": int(root[3]),
        "tmp_free_kb": int(tmp[3]),
        "load": float(load.group(1)),
    }


HEALTH_RE = re.compile(r"(?m)^H4_HEALTH (.+)$")
HEALTH_KEYS = ("shmem_kb", "slab_kb", "sunreclaim_kb", "oom_kill",
               "allocstall", "pgscan_direct", "pgsteal_direct",
               "sock_tcp", "sock_udp", "dmesg_fail")


def parse_health(text: str) -> dict[str, int | None] | None:
    """Parse the harness's H4_HEALTH line; None if absent."""
    match = HEALTH_RE.search(normalise_crlf(text))
    if match is None:
        return None
    values: dict[str, int | None] = {}
    for token in match.group(1).split():
        key, _, value = token.partition("=")
        if key in HEALTH_KEYS:
            values[key] = int(value) if value.isdigit() else None
    return values


def parse_erx_health(text: str) -> dict[str, int | None] | None:
    """Parse the controller's raw /proc health sample (no H4_HEALTH line)."""
    text = normalise_crlf(text)

    def meminfo(key: str) -> int | None:
        match = re.search(rf"(?m)^{key}:\s+(\d+)", text)
        return int(match.group(1)) if match else None

    def vm_sum(prefix: str) -> int | None:
        values = [int(v) for v in re.findall(
            rf"(?m)^{prefix}\w*\s+(\d+)", text)]
        return sum(values) if values else None

    oom = re.search(r"(?m)^oom_kill\s+(\d+)", text)
    tcp = re.search(r"(?m)^TCP:\s+inuse\s+(\d+)", text)
    udp = re.search(r"(?m)^UDP:\s+inuse\s+(\d+)", text)
    dmesg = re.search(r"(?m)^H4_DMESG_FAIL\s+(\d+)", text)
    values = {
        "shmem_kb": meminfo("Shmem"),
        "slab_kb": meminfo("Slab"),
        "sunreclaim_kb": meminfo("SUnreclaim"),
        "oom_kill": int(oom.group(1)) if oom else None,
        "allocstall": vm_sum("allocstall"),
        "pgscan_direct": vm_sum("pgscan_direct"),
        "pgsteal_direct": vm_sum("pgsteal_direct"),
        "sock_tcp": int(tcp.group(1)) if tcp else None,
        "sock_udp": int(udp.group(1)) if udp else None,
        "dmesg_fail": int(dmesg.group(1)) if dmesg else None,
    }
    if all(v is None for v in values.values()):
        return None
    return values


def health_findings(prev: dict | None,
                    cur: dict | None) -> tuple[list[str], list[str]]:
    """Compare two health samples: (failures, warnings).

    OOM kills and new allocation-failure diagnostics are failures.  Direct
    reclaim stalls are warnings on first sight; the caller escalates a
    sustained sequence.  Missing counters are not treated as healthy or
    unhealthy; they are simply not compared.
    """
    if not cur:
        return (["health counters unavailable"], [])
    failures: list[str] = []
    warnings: list[str] = []
    if prev:
        for key, label in (("oom_kill", "oom_kill"),
                           ("dmesg_fail", "allocation/OOM diagnostics")):
            before, after = prev.get(key), cur.get(key)
            if before is not None and after is not None and after > before:
                failures.append(f"{label} +{after - before}")
        before, after = prev.get("allocstall"), cur.get("allocstall")
        if before is not None and after is not None and after > before:
            warnings.append(f"direct reclaim stall +{after - before}")
    return failures, warnings


def parse_resource(text: str) -> dict[str, int | float] | None:
    """Parse the harness's H4_RESOURCE line; None if absent/incomplete."""
    match = RESOURCE_RE.search(normalise_crlf(text))
    if match is None:
        return None
    return {
        "mem_available_kb": int(match.group(1)),
        "rootfs_free_kb": int(match.group(2))
        if match.group(2).isdigit() else None,
        "tmp_free_kb": int(match.group(3))
        if match.group(3).isdigit() else None,
        "load": float(match.group(4)),
    }


class SSHSession:
    """Persistent root SSH session with a marker-framed command interface."""

    def __init__(self, host: str, user: str):
        self.proc = subprocess.Popen(
            ["ssh", "-tt", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
             f"{user}@{host}"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, bufsize=0)
        self.buf = bytearray()
        self.eof = False
        self.cond = threading.Condition()
        self.send_lock = threading.Lock()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        while True:
            chunk = self.proc.stdout.read(4096)
            if not chunk:
                break
            with self.cond:
                self.buf += chunk
                self.cond.notify_all()
        with self.cond:
            self.eof = True
            self.cond.notify_all()

    def send(self, text: str) -> None:
        with self.send_lock:
            self.proc.stdin.write(text.encode())
            self.proc.stdin.flush()

    def read_until(self, marker: str, timeout: float) -> tuple[int | None, str]:
        end = time.time() + timeout
        with self.cond:
            while True:
                raw = self.buf.decode(errors="replace")
                rc, stop = find_marker(raw, marker)
                if rc is not None:
                    out = normalise_crlf(raw[:stop])
                    del self.buf[:len(raw[:stop].encode())]
                    return rc, out
                if self.eof:
                    out = normalise_crlf(raw)
                    self.buf.clear()
                    return None, out
                remain = end - time.time()
                if remain <= 0:
                    out = normalise_crlf(raw)
                    self.buf.clear()
                    return None, out
                self.cond.wait(remain)

    def close(self) -> None:
        try:
            self.send("exit\n")
        except OSError:
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                self.proc.kill()
            except Exception:  # noqa: BLE001
                pass
