#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H5 physical performance campaign controller.

The controller reuses the corrected H4 physical lifecycle (session, staging,
resource gates, pre-invariants, one insmod, harness setup, evidence collection
and fail-closed teardown) and adds only the H5 baseline/benchmark layer.

The H4 harness and its boundary chain are not modified.  H5 uses a separate
H5_BOUNDARY chain, H5 routes/addresses and the target's own iperf3.
"""
from __future__ import annotations

import argparse
import calendar
import fcntl
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
H4_CONTROLLER = REPO / "scripts" / "h4" / "run-physical.py"
H5_HARNESS = REPO / "test" / "h5" / "h5-harness.sh"
CAMPAIGN_MANIFEST = Path(os.environ.get(
    "H5_CAMPAIGN_MANIFEST",
    REPO / "manifests" / "h5" / "campaign.json"))
H5_WORK = Path(os.environ.get(
    "H5_WORK", Path.home() / "edgeos-srv6-private" / "h5" / "run"))
LOCK_PATH = Path(os.environ.get(
    "H5_LOCK", Path.home() / "edgeos-srv6-private" / "h5" / "campaign.lock"))

H5_BASELINE_ADDR = "2001:db8:5000::11"
H5_BASELINE_NS = "h4e1"
H5_BASELINE_DEV = "h4e1s"
H5_BASELINE_IFACE = "h4e1i"
H5_END_SID = "2001:db8:9001:100::4"
H5_END_SERVICE = "2001:db8:4000::14"
H5_MAX_ATTEMPTS = 3
H5_MAX_MBPS = 400
H5_MAX_PPS = 100000
H5_DURATION = 10
H5_WARMUP = 3
H5_CASE_LIMIT = 30
H5_MAX_SECONDS = 7200
H5_RESTORE_RESERVE = 600
H5_FULL_SIZES = (64, 512, 1280)
H5_FULL_RATES = (10, 50, 100, 200, 400)
H5_REPS = 2


@dataclass(frozen=True)
class Case:
    id: str
    path: str
    proto: str
    server_ns: str
    server_addr: str
    client_ns: str
    dest: str
    size: int = 512
    rate_mbps: int = 0
    duration: int = H5_DURATION
    warmup: int = H5_WARMUP
    rep: int = 1
    direction: str = "forward"
    optional: bool = False
    notes: str = ""


class CampaignError(RuntimeError):
    """A campaign-level failure; teardown still runs."""


class SafetyStop(CampaignError):
    """A safety or resource condition requires immediate teardown."""


class HarnessError(CampaignError):
    """A benchmark case could not be measured; the router is safe."""


class ForwardingError(CampaignError):
    """An expected forwarding path delivered nothing; do not retry blindly."""


class CampaignLock:
    """Exclusive physical qualification lock shared with other ER-X work."""

    def __init__(self, path: Path):
        self.path = path
        self.fd = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fd = open(self.path, "w", encoding="utf-8")
        try:
            fcntl.flock(self.fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.fd.close()
            self.fd = None
            raise CampaignError(
                f"physical qualification lock is held: {self.path}") from exc
        self.fd.write(
            f"pid={os.getpid()} start="
            f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        self.fd.flush()

    def release(self) -> None:
        if self.fd is not None:
            try:
                fcntl.flock(self.fd.fileno(), fcntl.LOCK_UN)
            finally:
                self.fd.close()
                self.fd = None

    @staticmethod
    def other_processes() -> list[str]:
        r = subprocess.run(["ps", "-eo", "pid=,comm=,args="], text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        mine = {os.getpid(), os.getppid()}
        found = []
        for line in r.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 2)
            if len(parts) < 3:
                continue
            pid, comm, args = parts
            if pid in {str(p) for p in mine}:
                continue
            if comm not in ("python", "python3"):
                continue
            if any(name in args for name in (
                    "run-physical.py", "run-rehearsal.py",
                    "run-campaign.py")):
                found.append(line)
        return found


class CampaignDeadline:
    def __init__(self, max_seconds: int, reserve_seconds: int):
        self.started = time.monotonic()
        self.deadline = self.started + max_seconds
        self.reserve = reserve_seconds

    def remaining(self) -> float:
        return self.deadline - time.monotonic()

    def can_start(self, case_limit: int) -> bool:
        return self.remaining() >= case_limit + self.reserve

    def expired(self) -> bool:
        return self.remaining() <= 0

    def restoration_due(self) -> bool:
        return self.remaining() <= self.reserve


class Watchdog:
    """Independent management/campaign watchdog.

    It uses a separate SSH probe so it does not share the H4 controller's
    marker-framed session.  On three consecutive probe failures or campaign
    expiry it sets the stop event and kills the current benchmark process.
    """

    def __init__(self, user: str, host: str, deadline: CampaignDeadline,
                 interval: float = 5.0):
        self.user = user
        self.host = host
        self.deadline = deadline
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = None
        self.current_proc = None
        self._lock = threading.Lock()

    def start(self) -> None:
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
            self.thread = None

    def set_current(self, proc) -> None:
        with self._lock:
            self.current_proc = proc

    def _kill_current(self) -> None:
        with self._lock:
            proc = self.current_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass

    def _run(self) -> None:
        failures = 0
        while not self.stop_event.is_set():
            if self.deadline.expired():
                self.stop_event.set()
                self._kill_current()
                return
            try:
                r = subprocess.run(
                    ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3",
                     f"{self.user}@{self.host}", "echo H5_WATCHDOG_OK"],
                    text=True, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, timeout=5)
                if r.returncode == 0 and "H5_WATCHDOG_OK" in r.stdout:
                    failures = 0
                else:
                    failures += 1
            except Exception:  # noqa: BLE001
                failures += 1
            if failures >= 3:
                self.stop_event.set()
                self._kill_current()
                return
            self.stop_event.wait(self.interval)


def git_head() -> str:
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                       text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    return r.stdout.strip() if r.returncode == 0 else "unknown"


def load_h4():
    os.environ.setdefault("H4_PHYSICAL_WORK", str(H5_WORK))
    spec = importlib.util.spec_from_file_location("h5_h4", H4_CONTROLLER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h5_h4"] = mod
    spec.loader.exec_module(mod)
    mod.WORK = H5_WORK
    mod.mod.WORK = H5_WORK
    mod.mod.REFERENCE_GUEST = False
    mod.mod.PRESERVE = False
    return mod


def build_cases() -> list[Case]:
    cases: list[Case] = []

    full_paths = (
        ("ipv6-vxlan", H5_BASELINE_NS, H5_BASELINE_ADDR,
         "h4j1", H5_BASELINE_ADDR),
        ("srv6-end-dt6-sid1", "h4e1", "2001:db8:4000::11",
         "h4j1", "2001:db8:4000::11"),
    )
    for path, server_ns, server_addr, client_ns, dest in full_paths:
        for size in H5_FULL_SIZES:
            for rate in H5_FULL_RATES:
                for rep in range(1, H5_REPS + 1):
                    cases.append(Case(
                        id=f"{path}-udp-{size}-{rate}-r{rep}",
                        path=path, proto="udp", server_ns=server_ns,
                        server_addr=server_addr, client_ns=client_ns,
                        dest=dest, size=size, rate_mbps=rate, rep=rep))

    representative = (
        ("srv6-end-x-multiseg", "h4e1", "2001:db8:4000::13",
         "h4j1", "2001:db8:4000::13", (10, 50, 100, 200)),
        ("srv6-end-dt6-sid3", "h4e2", "2001:db8:4000::12",
         "h4j2", "2001:db8:4000::12", (10, 50, 100, 200)),
        ("srv6-erx-encap", "h4j1", "2001:db8:4000::11",
         "h4e2", "2001:db8:4000::11", (10, 50, 100, 200)),
    )
    for path, server_ns, server_addr, client_ns, dest, rates in representative:
        for rate in rates:
            for rep in range(1, H5_REPS + 1):
                cases.append(Case(
                    id=f"{path}-udp-512-{rate}-r{rep}",
                    path=path, proto="udp", server_ns=server_ns,
                    server_addr=server_addr, client_ns=client_ns,
                    dest=dest, size=512, rate_mbps=rate, rep=rep,
                    optional=(path == "srv6-erx-encap"),
                    notes=("ER-X-local generator; includes "
                           "traffic-generator overhead"
                           if path == "srv6-erx-encap" else "")))

    for rate in (10, 50, 100, 200):
        for rep in range(1, H5_REPS + 1):
            cases.append(Case(
                id=f"srv6-end-dt6-sid1-reverse-udp-512-{rate}-r{rep}",
                path="srv6-end-dt6-sid1-reverse", proto="udp",
                server_ns="h4e1", server_addr="2001:db8:4000::11",
                client_ns="h4j1", dest="2001:db8:4000::11",
                size=512, rate_mbps=rate, rep=rep, direction="reverse"))

    for path, proto in (("ipv6-vxlan", "tcp"),
                        ("srv6-end-dt6-sid1", "tcp")):
        cases.append(Case(
            id=f"{path}-tcp", path=path, proto=proto,
            server_ns=("h4e1" if path == "srv6-end-dt6-sid1"
                       else H5_BASELINE_NS),
            server_addr=("2001:db8:4000::11"
                         if path == "srv6-end-dt6-sid1"
                         else H5_BASELINE_ADDR),
            client_ns="h4j1",
            dest=("2001:db8:4000::11"
                  if path == "srv6-end-dt6-sid1" else H5_BASELINE_ADDR),
            size=0, rate_mbps=0, duration=H5_DURATION, warmup=0))

    for path, dest in (
            ("ipv6-vxlan-latency", H5_BASELINE_ADDR),
            ("srv6-end-dt6-sid1-latency", "2001:db8:4000::11"),
            ("srv6-end-x-multiseg-latency", "2001:db8:4000::13")):
        cases.append(Case(
            id=path, path=path, proto="latency", server_ns="",
            server_addr="", client_ns="h4j1", dest=dest,
            size=0, rate_mbps=0, duration=20, warmup=0))

    # Optional End action case; if the topology cannot establish it, record
    # NOT_QUALIFIED rather than aborting the campaign.
    for rate in (10, 100):
        cases.append(Case(
            id=f"srv6-end-udp-512-{rate}-r1",
            path="srv6-end", proto="udp", server_ns="h4e1",
            server_addr=H5_END_SERVICE, client_ns="h4j1",
            dest=H5_END_SERVICE, size=512, rate_mbps=rate, rep=1,
            optional=True,
            notes="End action; NOT_QUALIFIED if not established"))
    return cases


def extract_json(text: str):
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def iperf_summary(obj: dict | None) -> dict:
    if not isinstance(obj, dict):
        return {}
    end = obj.get("end", {})
    sent = end.get("sum_sent") or end.get("sum") or {}
    received = end.get("sum_received") or end.get("sum") or {}
    return {
        "sent_mbps": sent.get("bits_per_second"),
        "sent_packets": sent.get("packets"),
        "sent_bytes": sent.get("bytes"),
        "sent_seconds": sent.get("seconds"),
        "received_mbps": received.get("bits_per_second"),
        "received_packets": received.get("packets"),
        "received_bytes": received.get("bytes"),
        "lost_packets": received.get("lost_packets", sent.get("lost_packets")),
        "lost_pct": received.get("lost_percent", sent.get("lost_percent")),
        "jitter_ms": received.get("jitter_ms", sent.get("jitter_ms")),
        "seconds": received.get("seconds", sent.get("seconds")),
    }


def parse_proc_stat(text: str) -> dict[str, dict[str, int]]:
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts or not re.fullmatch(r"cpu\d*", parts[0]):
            continue
        if len(parts) < 5:
            continue
        values = [int(v) for v in parts[1:11]]
        values += [0] * (10 - len(values))
        keys = ("user", "nice", "system", "idle", "iowait", "irq",
                "softirq", "steal", "guest", "guest_nice")
        row = dict(zip(keys, values))
        row["total"] = sum(values)
        row["idle_all"] = row["idle"] + row["iowait"]
        out[parts[0]] = row
    return out


def parse_softirqs(text: str) -> dict[str, list[int]]:
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts or not parts[0].endswith(":"):
            continue
        key = parts[0][:-1]
        if key not in ("NET_RX", "NET_TX"):
            continue
        try:
            out[key] = [int(v) for v in parts[1:5]]
        except ValueError:
            continue
    return out


def parse_interrupts(text: str) -> dict[str, list[int]]:
    out = {}
    for line in text.splitlines():
        if "ethernet" not in line and "gsw" not in line:
            continue
        parts = line.split()
        values = []
        for part in parts[1:5]:
            if part.isdigit():
                values.append(int(part))
        if values:
            out["ethernet" if "ethernet" in line else "gsw"] = values
    return out


def parse_netdev(text: str) -> dict[str, dict[str, int]]:
    out = {}
    for line in text.splitlines():
        if ":" not in line or line.lstrip().startswith("Inter-"):
            continue
        name, _, rest = line.partition(":")
        fields = rest.split()
        if len(fields) < 16:
            continue
        try:
            vals = [int(v) for v in fields[:16]]
        except ValueError:
            continue
        out[name.strip()] = {
            "rx_bytes": vals[0], "rx_packets": vals[1],
            "rx_errs": vals[2], "rx_drop": vals[3],
            "tx_bytes": vals[8], "tx_packets": vals[9],
            "tx_errs": vals[10], "tx_drop": vals[11],
        }
    return out


def parse_meminfo(text: str) -> dict[str, int]:
    out = {}
    for line in text.splitlines():
        m = re.match(r"^(MemAvailable|Shmem|Slab|SUnreclaim):\s+(\d+)", line)
        if m:
            out[m.group(1).lower() + "_kb"] = int(m.group(2))
    return out


def parse_vmstat(text: str) -> dict[str, int]:
    out = {"oom_kill": 0, "allocstall": 0, "pgscan_direct": 0,
           "pgsteal_direct": 0}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        key, value = parts
        try:
            value = int(value)
        except ValueError:
            continue
        if key == "oom_kill":
            out["oom_kill"] += value
        elif key.startswith("allocstall"):
            out["allocstall"] += value
        elif key.startswith("pgscan_direct"):
            out["pgscan_direct"] += value
        elif key.startswith("pgsteal_direct"):
            out["pgsteal_direct"] += value
    return out


def parse_modules(text: str) -> int | None:
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "srv6_core":
            try:
                return int(parts[2])
            except ValueError:
                return None
    return None


def parse_vxlan(text: str) -> dict[str, int | str]:
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].endswith(("_packets", "_bytes",
                                                 "_dropped", "_errors")):
            try:
                out[parts[0]] = int(parts[1])
            except ValueError:
                out[parts[0]] = parts[1]
    return out


def parse_h5_stats(text: str) -> dict:
    sections: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("H5STAT_SECTION "):
            if current is not None:
                sections[current] = "\n".join(buf)
            current = line.split(None, 1)[1].strip()
            buf = []
        elif line == "H5STAT_END":
            if current is not None:
                sections[current] = "\n".join(buf)
            break
        elif current is not None:
            buf.append(line)
    stats = {
        "proc_stat": parse_proc_stat(sections.get("proc_stat", "")),
        "softirqs": parse_softirqs(sections.get("softirqs", "")),
        "interrupts": parse_interrupts(sections.get("interrupts", "")),
        "netdev": parse_netdev(sections.get("netdev", "")),
        "meminfo": parse_meminfo(sections.get("meminfo", "")),
        "vmstat": parse_vmstat(sections.get("vmstat", "")),
        "module_refs": parse_modules(sections.get("modules", "")),
        "vxlan": parse_vxlan(sections.get("vxlan", "")),
        "thermal": sections.get("thermal", "").strip() or "unavailable",
        "dmesg_fail": 0,
    }
    m = re.search(r"H5_DMESG_FAIL\s+(\d+)", sections.get("dmesg_fail", ""))
    if m:
        stats["dmesg_fail"] = int(m.group(1))
    return stats


def cpu_delta(before: dict, after: dict) -> dict:
    out = {}
    for cpu in sorted(set(before) & set(after)):
        b, a = before[cpu], after[cpu]
        dt = a["total"] - b["total"]
        if dt <= 0:
            continue
        idle = a["idle_all"] - b["idle_all"]
        out[cpu] = {
            "util_pct": round(100.0 * (1.0 - idle / dt), 2),
            "softirq_pct": round(100.0 * (a["softirq"] - b["softirq"]) / dt, 2),
            "system_pct": round(100.0 * (a["system"] - b["system"]) / dt, 2),
            "user_pct": round(100.0 * (a["user"] - b["user"]) / dt, 2),
        }
    if out:
        out["all"] = {
            key: round(sum(v[key] for k, v in out.items() if k != "all")
                       / len([k for k in out if k != "all"]), 2)
            for key in ("util_pct", "softirq_pct", "system_pct", "user_pct")
        }
    return out


def softirq_delta(before: dict, after: dict) -> dict:
    out = {}
    for key in ("NET_RX", "NET_TX"):
        b = before.get(key, [])
        a = after.get(key, [])
        out[key] = [max(0, y - x) for x, y in zip(b, a)]
        out[key + "_total"] = sum(out[key])
    return out


def netdev_delta(before: dict, after: dict) -> dict:
    out = {}
    for name in set(before) & set(after):
        out[name] = {k: max(0, after[name].get(k, 0) - before[name].get(k, 0))
                     for k in after[name]}
    return out


def vxlan_delta(before: dict, after: dict) -> dict:
    out = {}
    for key in set(before) & set(after):
        if isinstance(before[key], int) and isinstance(after[key], int):
            out[key] = max(0, after[key] - before[key])
    return out


def host_cpu_sample() -> dict:
    try:
        text = Path("/proc/stat").read_text(encoding="utf-8")
    except OSError:
        return {}
    return parse_proc_stat(text)


def case_limit(case: Case) -> int:
    if case.proto == "latency":
        return 30
    return case.duration + case.warmup + 15


class H5Campaign:
    def __init__(self, attempt: int, max_seconds: int,
                 max_mbps: int, max_pps: int):
        self.h4 = load_h4()
        self.attempt = attempt
        self.max_seconds = max_seconds
        self.max_mbps = max_mbps
        self.max_pps = max_pps
        self.cases = build_cases()
        self.results: list[dict] = []
        self.aborted = False
        self.stop_reason = ""
        self.deadline = CampaignDeadline(max_seconds, H5_RESTORE_RESERVE)
        self.lock = CampaignLock(LOCK_PATH)
        self.watchdog: Watchdog | None = None
        self.h5_cleanup_ok = False
        self.h5_host_cleanup_ok = False
        self.teardown_ok = False
        self.post_ok = False
        self.post: dict = {}
        self.started_wall = time.time()
        self.began = False
        self.h5_harness_sha = self.h4.file_sha256(H5_HARNESS)

    # -- campaign metadata -------------------------------------------------
    def plan(self) -> dict:
        return {
            "schema_version": "1.0",
            "phase": "H5",
            "mode": "physical-performance",
            "max_attempts": H5_MAX_ATTEMPTS,
            "duration_minutes": self.max_seconds // 60,
            "restoration_reserve_minutes": H5_RESTORE_RESERVE // 60,
            "max_offered_mbps": min(self.max_mbps, H5_MAX_MBPS),
            "max_pps": min(self.max_pps, H5_MAX_PPS),
            "udp_sizes": list(H5_FULL_SIZES),
            "udp_rates": list(H5_FULL_RATES),
            "warmup_s": H5_WARMUP,
            "measurement_s": H5_DURATION,
            "repetitions": H5_REPS,
            "case_count": len(self.cases),
            "lock": str(LOCK_PATH),
            "cases": [c.id for c in self.cases],
        }

    # -- artifact checks ---------------------------------------------------
    def check_artifacts(self) -> dict:
        checks = {
            "candidate": (self.h4.CANDIDATE_LOCAL, self.h4.CANDIDATE_SHA),
            "harness": (self.h4.HARNESS_PATH, self.h4.HARNESS_SHA),
            "wrapper": (self.h4.WRAPPER_PATH, self.h4.WRAPPER_SHA),
            "h5_harness": (H5_HARNESS, self.h5_harness_sha),
        }
        out = {}
        for name, (path, expected) in checks.items():
            actual = self.h4.file_sha256(path)
            out[name] = {"sha256": actual, "match": actual == expected}
            if actual != expected:
                raise CampaignError(f"artifact mismatch: {name}")
        return out

    # -- preflight ---------------------------------------------------------
    def preflight(self) -> int:
        missing = [k for k in self.h4.REQUIRED_ENV
                   if not os.environ.get(k)]
        if missing:
            print("H5_PREFLIGHT_FAIL missing " + ",".join(missing))
            return 2
        try:
            artifacts = self.check_artifacts()
            others = CampaignLock.other_processes()
            if others:
                raise CampaignError(
                    "another physical controller is running: "
                    + "; ".join(others[:3]))
            self.lock.acquire()
            self.lock.release()
            self.h4.open_session()
            self.h4.refuse_existing_state()
            self.h4.verify_target_utilities()
            rc, out = self.h4.guest(
                "ip6tables -t mangle -S H5_BOUNDARY >/dev/null 2>&1 && "
                "echo H5_CHAIN_PRESENT || echo H5_CHAIN_ABSENT; "
                f"ip -6 route show {H5_BASELINE_ADDR}/128 2>/dev/null | "
                "grep -q . && echo H5_ROUTE_PRESENT || echo H5_ROUTE_ABSENT")
            if (self.h4.line_token("H5_CHAIN_PRESENT", out)
                    or self.h4.line_token("H5_ROUTE_PRESENT", out)):
                raise CampaignError("H5 state is already present")
            rc, iperf = self.h4.guest("/usr/bin/iperf3 --version")
            rc, hwnat = self.h4.guest(
                "lsmod 2>/dev/null | grep -Ei 'hnat|hw_nat|mtk' || "
                "echo HWNAT_NONE; "
                "ls /sys/class/thermal 2>/dev/null || echo THERMAL_NONE")
            rc, state = self.h4.guest(
                "cat /proc/sys/net/ipv6/conf/all/forwarding; "
                "cat /proc/sys/kernel/tainted; "
                "grep '^srv6_core ' /proc/modules || echo MODULE_ABSENT")
            result = {
                "result": "PASS",
                "artifacts": artifacts,
                "h5_harness_sha256": self.h5_harness_sha,
                "iperf3": iperf.strip().splitlines()[:2],
                "hwnat": hwnat.strip().splitlines()[:8],
                "thermal": ("unavailable"
                            if self.h4.line_token("THERMAL_NONE", hwnat)
                            else "available"),
                "state": state.strip().splitlines(),
                "lock": str(LOCK_PATH),
            }
            H5_WORK.mkdir(parents=True, exist_ok=True)
            (H5_WORK / "preflight.json").write_text(
                json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print("H5_PREFLIGHT_PASS")
            print("H5_PREFLIGHT_RESULT " + json.dumps(result, sort_keys=True))
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"H5_PREFLIGHT_FAIL {exc}")
            return 1
        finally:
            try:
                self.h4.stop_guest()
            except Exception:  # noqa: BLE001
                pass
            self.lock.release()

    # -- campaign manifest -------------------------------------------------
    def load_campaign_manifest(self) -> dict:
        if not CAMPAIGN_MANIFEST.is_file():
            raise CampaignError(f"missing campaign manifest {CAMPAIGN_MANIFEST}")
        return json.loads(CAMPAIGN_MANIFEST.read_text(encoding="utf-8"))

    def check_confirmation(self) -> None:
        manifest = self.load_campaign_manifest()
        confirmation = manifest.get("confirmation", {})
        if confirmation.get("confirmed") is not True:
            raise CampaignError(
                "campaign confirmation is not recorded; run the consolidated "
                "owner confirmation first")
        confirmed_at = confirmation.get("confirmed_at")
        if not confirmed_at:
            raise CampaignError("campaign confirmation has no timestamp")
        try:
            stamp = calendar.timegm(time.strptime(confirmed_at,
                                                  "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError as exc:
            raise CampaignError(
                "campaign confirmation timestamp is invalid") from exc
        now = time.time()
        window = int(manifest.get("campaign", {}).get(
            "duration_minutes", self.max_seconds // 60)) * 60
        if now - stamp > window:
            raise CampaignError("campaign confirmation window has expired")
        attempts = manifest.get("attempts", [])
        if self.attempt > H5_MAX_ATTEMPTS:
            raise CampaignError("attempt number exceeds the campaign limit")
        if self.attempt > 1:
            if len(attempts) != self.attempt - 1:
                raise CampaignError(
                    "prior attempt record is missing; a retry requires a "
                    "completed prior attempt")
            last = attempts[-1]
            if last.get("verdict") != "HARNESS_DEFECT":
                raise CampaignError(
                    "retry is only permitted for a harness/measurement defect")
            if last.get("restoration_verified") is not True:
                raise CampaignError(
                    "retry requires independent restoration verification")
        for failure in ("SAFETY", "FORWARDING", "KERNEL_FAULT"):
            if any(a.get("verdict") == failure for a in attempts):
                raise CampaignError(
                    f"campaign contains a {failure} failure; no automatic retry")
        if len(attempts) >= H5_MAX_ATTEMPTS:
            raise CampaignError("campaign attempt limit reached")

    # -- lifecycle ---------------------------------------------------------
    def stage_h5_harness(self) -> None:
        self.h4._scp(H5_HARNESS, "/tmp/h4/h5-harness.sh")
        rc, out = self.h4.guest(
            "chmod +x /tmp/h4/h5-harness.sh && "
            "sha256sum /tmp/h4/h5-harness.sh")
        if rc != 0 or self.h5_harness_sha not in out:
            raise CampaignError("H5 harness staging/hash verification failed")

    def setup_h5_host(self) -> None:
        cmds = [
            f"ip -n h4j1 -6 route replace {H5_BASELINE_ADDR}/128 "
            "via 2001:db8:4a01::1",
            f"ip -n h4j0 -6 route replace {H5_BASELINE_ADDR}/128 "
            f"via {self.h4.ERX_UL_ADDR} dev h4j0u",
            f"ip -n h4j0 -6 route replace {H5_END_SERVICE}/128 "
            f"encap seg6 mode encap segs {H5_END_SID},"
            "2001:db8:9001:100::1 dev h4j0u proto 99",
            f"ip -n h4j0 -6 route replace 2001:db8:4e02::/64 "
            f"via {self.h4.ERX_UL_ADDR} dev h4j0u",
            "ip -n h4j1 -6 addr replace 2001:db8:4000::11/128 dev h4j1s",
            "ip netns exec h4j0 ip6tables -t mangle -N H5_BOUNDARY",
            "ip netns exec h4j0 ip6tables -t mangle -A H5_BOUNDARY "
            f"-i h4j1i -d {H5_BASELINE_ADDR}/128 -j ACCEPT",
            "ip netns exec h4j0 ip6tables -t mangle -A H5_BOUNDARY "
            "-i h4j1i -d 2001:db8:4e02::/64 -j ACCEPT",
            "ip netns exec h4j0 ip6tables -t mangle -A H5_BOUNDARY -j RETURN",
            "ip netns exec h4j0 ip6tables -t mangle -I PREROUTING 1 "
            "-j H5_BOUNDARY",
        ]
        for cmd in cmds:
            if not self.h4.mod.host_ok(cmd):
                raise CampaignError(f"H5 Jayne setup failed: {cmd}")

    def setup_h5_guest(self) -> None:
        env = f"H5_PEER={self.h4.MACVLAN_ADDR} "
        rc, out = self.h4.guest(
            f"{env}sh /tmp/h4/h5-harness.sh setup", timeout=60)
        if rc != 0 or "H5_SETUP PASS" not in out:
            raise CampaignError(f"H5 ER-X setup failed: {out[-400:]}")
        rc, out = self.h4.guest(
            f"ip -n h4e1 -6 addr replace {H5_END_SERVICE}/128 dev h4e1s nodad; "
            f"ip -6 route replace {H5_END_SID}/128 encap seg6local "
            "action End dev h4a0 proto 99")
        if rc != 0:
            raise CampaignError(f"H5 End setup failed: {out[-400:]}")
        rc, out = self.h4.guest(
            "ip6tables -t mangle -I H5_BOUNDARY 2 -i "
            f"{self.h4.ERX_UL} -s {self.h4.MACVLAN_ADDR} "
            "-d 2001:db8:4e02::/64 -j ACCEPT")
        if rc != 0:
            raise CampaignError(f"H5 control return setup failed: {out[-400:]}")
        rc, out = self.h4.guest(
            "sh /tmp/h4/h5-harness.sh check", timeout=30)
        if rc != 0 or "H5_CHECK PASS" not in out:
            raise CampaignError(f"H5 ER-X check failed: {out[-400:]}")

    def cleanup_h5_guest(self) -> bool:
        rc, out = self.h4.guest(
            "sh /tmp/h4/h5-harness.sh cleanup", timeout=60)
        ok = rc == 0 and "H5_CLEANUP PASS" in out
        if not ok:
            self.h4.mod.record("H5 cleanup", False, out.strip()[-200:])
            return False
        rc, out = self.h4.guest(
            f"ip -6 route del {H5_END_SID}/128 proto 99 2>/dev/null || true; "
            f"ip -n h4e1 -6 addr del {H5_END_SERVICE}/128 dev h4e1s "
            "2>/dev/null || true; "
            f"ip6tables -t mangle -S H5_BOUNDARY >/dev/null 2>&1 && "
            "echo H5_CHAIN_PRESENT || echo H5_CHAIN_ABSENT")
        if self.h4.line_token("H5_CHAIN_PRESENT", out):
            self.h4.mod.record("H5 cleanup", False, "H5_BOUNDARY remains")
            return False
        self.h4.mod.record("H5 cleanup", True,
                           "H5 boundary/routes/address removed")
        return True

    def cleanup_h5_host(self) -> bool:
        """Remove H5 host routes before the H4 host teardown route check."""
        cmds = [
            f"ip -n h4j0 -6 route del {H5_BASELINE_ADDR}/128 "
            "2>/dev/null || true",
            f"ip -n h4j0 -6 route del {H5_END_SERVICE}/128 "
            "2>/dev/null || true",
            "ip -n h4j0 -6 route del 2001:db8:4e02::/64 2>/dev/null || true",
            f"ip -n h4j1 -6 route del {H5_BASELINE_ADDR}/128 "
            "2>/dev/null || true",
            "ip -n h4j1 -6 addr del 2001:db8:4000::11/128 dev h4j1s "
            "2>/dev/null || true",
            "ip netns exec h4j0 ip6tables -t mangle -D PREROUTING "
            "-j H5_BOUNDARY 2>/dev/null || true",
            "ip netns exec h4j0 ip6tables -t mangle -F H5_BOUNDARY "
            "2>/dev/null || true",
            "ip netns exec h4j0 ip6tables -t mangle -X H5_BOUNDARY "
            "2>/dev/null || true",
        ]
        for cmd in cmds:
            self.h4.mod.host(cmd)
        leftover = self.h4.mod.host_out(
            f"ip -n h4j0 -6 route show {H5_BASELINE_ADDR}/128 2>/dev/null; "
            f"ip -n h4j0 -6 route show {H5_END_SERVICE}/128 2>/dev/null; "
            "ip -n h4j0 -6 route show 2001:db8:4e02::/64 2>/dev/null")
        ok = not leftover.strip()
        self.h4.mod.record(
            "H5 host cleanup", ok,
            "H5 host routes removed" if ok else leftover.strip()[:200])
        return ok

    def precheck_paths(self) -> None:
        # Wait for IPv6 DAD on the freshly added experiment addresses.
        time.sleep(2)
        checks = (
            ("ipv6-vxlan", "h4j1", "2001:db8:4000::21",
             H5_BASELINE_ADDR),
            ("srv6-end-dt6-sid1", "h4j1", "2001:db8:4000::21",
             "2001:db8:4000::11"),
            ("srv6-end-x-multiseg", "h4j1", "2001:db8:4000::21",
             "2001:db8:4000::13"),
        )
        for name, ns, source, dest in checks:
            last = None
            ok = False
            for _ in range(2):
                last = self.h4.mod.host(
                    f"ip netns exec {ns} ping -6 -c 3 -W 2 -I {source} "
                    f"{dest}", timeout=20)
                ok = (last.returncode == 0
                      and "0% packet loss" in last.stdout)
                if ok:
                    break
                time.sleep(2)
            self.h4.mod.record(
                f"H5 path precheck {name}", ok,
                last.stdout.strip()[-160:] if last else "no result")
            if not ok:
                if last is not None:
                    self.h4.mod.log(
                        f"H5_PRECHECK_DIAG {name} "
                        f"{last.stdout.strip()[-400:]}")
                self.h4.mod.log(
                    "H5_PRECHECK_ROUTE " + self.h4.mod.host_out(
                        f"ip netns exec {ns} ip -6 route get {dest}"))
                raise HarnessError(f"path precheck failed: {name}")

    # -- benchmark execution ----------------------------------------------
    def run_cases(self) -> None:
        for index, case in enumerate(self.cases, 1):
            if self.watchdog and self.watchdog.stop_event.is_set():
                raise SafetyStop("watchdog triggered")
            if not self.deadline.can_start(case_limit(case)):
                self.h4.mod.log("H5_DEADLINE_STOP before " + case.id)
                self.stop_reason = "campaign/restoration deadline"
                break
            self.h4.mod.log(f"H5_CASE_START {index}/{len(self.cases)} {case.id}")
            if case.rate_mbps > self.max_mbps:
                self.h4.mod.log(
                    f"H5_CASE_SKIP {case.id} rate exceeds --max-mbps")
                continue
            try:
                self.run_case(case)
            except HarnessError as exc:
                self.h4.mod.record("H5 case harness error", False,
                                   f"{case.id}: {exc}")
                self.h4.mod.log(f"H5_CASE_HARNESS_ERROR {case.id}: {exc}")
                self.results.append({
                    "id": case.id, "path": case.path, "proto": case.proto,
                    "size": case.size, "rate_mbps": case.rate_mbps,
                    "duration": case.duration, "rep": case.rep,
                    "direction": case.direction,
                    "external_generator": not case.client_ns.startswith("h4e"),
                    "valid": False, "optional": case.optional,
                    "client": {}, "server": {}, "stats": {},
                    "resource": {}, "host": {},
                    "notes": f"HARNESS_ERROR: {exc}",
                })
            except ForwardingError as exc:
                self.aborted = True
                self.stop_reason = f"forwarding failure: {exc}"
                self.h4.mod.record("H5 forwarding", False, str(exc))
                raise
            self.h4.mod.log(f"H5_CASE_DONE {case.id}")

    @staticmethod
    def client_source(case: Case) -> str | None:
        if case.client_ns == "h4j1":
            return "2001:db8:4000::21"
        if case.client_ns == "h4j2":
            return "2001:db8:4000::22"
        if case.client_ns == "h4e2":
            return "2001:db8:4e02::2"
        return None

    def run_case(self, case: Case) -> None:
        port = 6200 + (len(self.results) + 1) % 300
        raw = H5_WORK / "cases"
        raw.mkdir(parents=True, exist_ok=True)
        if case.proto == "latency":
            self.run_latency(case)
            return
        client_on_erx = case.client_ns.startswith("h4e")
        server_on_erx = case.server_ns.startswith("h4e")
        before = self.h4.physical_resource_state()
        stats_before = self.sample_stats()
        host_before = host_cpu_sample()
        client_text = ""
        server_text = ""
        server_proc = None
        server_out = raw / f"{case.id}-server.json"
        try:
            if server_on_erx:
                server_tmo = case.duration + case.warmup + 10
                rc, out = self.h4.guest(
                    f"sh /tmp/h4/h5-harness.sh server-bg "
                    f"{case.id} {case.server_ns} {case.server_addr} "
                    f"{port} {server_tmo}", timeout=30)
                if rc != 0 or "H5_SERVER_READY" not in out:
                    raise HarnessError(f"server start failed: {out[-300:]}")
            else:
                cmd = (f"ip netns exec {case.server_ns} /usr/bin/iperf3 -s "
                       f"-1 -J -p {port} -B {case.server_addr}")
                server_proc = subprocess.Popen(
                    ["sudo", "-n", "sh", "-c", cmd],
                    stdout=open(server_out, "wb"),
                    stderr=subprocess.STDOUT)
                self.watchdog.set_current(server_proc)
                if not self.wait_tcp(port, case.server_ns, 8):
                    raise HarnessError("Jayne server did not become ready")

            source = self.client_source(case)
            if client_on_erx:
                base = (f"/tmp/h4/bin/timeout {case_limit(case)} "
                        f"ip netns exec {case.client_ns} /usr/bin/iperf3 "
                        f"-c {case.dest} -p {port} -J -t {case.duration}")
                if case.warmup:
                    base += f" -O {case.warmup}"
                if source:
                    base += f" -B {source}"
                if case.proto == "udp":
                    base += f" -u -b {case.rate_mbps}M -l {case.size}"
                elif case.direction == "reverse":
                    base += " -R"
                rc, client_text = self.h4.guest(base,
                                                timeout=case_limit(case) + 5)
            else:
                base = (f"timeout {case_limit(case)} "
                        f"ip netns exec {case.client_ns} iperf3 "
                        f"-c {case.dest} -p {port} -J -t {case.duration}")
                if case.warmup:
                    base += f" -O {case.warmup}"
                if source:
                    base += f" -B {source}"
                if case.proto == "udp":
                    base += f" -u -b {case.rate_mbps}M -l {case.size}"
                elif case.direction == "reverse":
                    base += " -R"
                r = self.h4.mod.host(base, timeout=case_limit(case) + 5)
                client_text = r.stdout

            after = self.h4.physical_resource_state()
            stats_after = self.sample_stats()
            host_after = host_cpu_sample()
            if server_on_erx:
                server_text = self.read_server(case.id)
            elif server_proc is not None:
                try:
                    server_proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server_proc.kill()
                server_text = server_out.read_text(
                    encoding="utf-8", errors="replace")
            self.watchdog.set_current(None)

            client = iperf_summary(extract_json(client_text))
            server = iperf_summary(extract_json(server_text))
            (raw / f"{case.id}-client.txt").write_text(
                client_text, encoding="utf-8")
            (raw / f"{case.id}-server.txt").write_text(
                server_text, encoding="utf-8")
            self.h4.mod.log(
                f"H5_CASE_RAW {case.id} client={client} server={server}")
            stats = {
                "cpu": cpu_delta(stats_before.get("proc_stat", {}),
                                 stats_after.get("proc_stat", {})),
                "softirq": softirq_delta(stats_before.get("softirqs", {}),
                                         stats_after.get("softirqs", {})),
                "interrupts": {
                    key: [max(0, b - a) for a, b in zip(
                        stats_before.get("interrupts", {}).get(key, []),
                        stats_after.get("interrupts", {}).get(key, []))]
                    for key in ("ethernet", "gsw")},
                "netdev": netdev_delta(stats_before.get("netdev", {}),
                                       stats_after.get("netdev", {})),
                "vxlan": vxlan_delta(stats_before.get("vxlan", {}),
                                     stats_after.get("vxlan", {})),
                "thermal": stats_after.get("thermal", "unavailable"),
                "module_refs": stats_after.get("module_refs"),
                "dmesg_fail": stats_after.get("dmesg_fail"),
            }
            resource = {
                "before": before, "after": after,
                "mem_delta_kb": self._delta(before, after,
                                            "mem_available_kb"),
                "shmem_delta_kb": self._delta(before, after, "shmem_kb"),
                "oom_kill_delta": self._delta(before, after, "oom_kill"),
                "dmesg_fail_delta": self._delta(before, after, "dmesg_fail"),
            }
            host = {
                "util_pct": cpu_delta(host_before, host_after).get(
                    "all", {}).get("util_pct"),
                "load": list(os.getloadavg()),
            }
            result = {
                "id": case.id, "path": case.path, "proto": case.proto,
                "size": case.size, "rate_mbps": case.rate_mbps,
                "duration": case.duration, "rep": case.rep,
                "direction": case.direction,
                "external_generator": not client_on_erx,
                "valid": True, "optional": case.optional,
                "client": client, "server": server, "stats": stats,
                "resource": resource, "host": host, "notes": case.notes,
            }
            received = server.get("received_mbps") or 0
            if case.rate_mbps > 0 and received <= 0:
                if case.optional:
                    result["valid"] = False
                    result["notes"] = (result["notes"] + "; " if result[
                        "notes"] else "") + "no delivery; NOT_QUALIFIED"
                else:
                    raise ForwardingError(
                        f"{case.id}: no packets received for "
                        f"{case.rate_mbps} Mbit/s offered")
            self.check_safety(before, after, stats_before, stats_after)
            self.results.append(result)
            self.h4.mod.log(
                f"H5_CASE_RESULT {case.id} offered={case.rate_mbps} "
                f"received={received} loss={server.get('lost_pct')}")
        finally:
            self.watchdog.set_current(None)
            if server_proc is not None and server_proc.poll() is None:
                server_proc.kill()
            if server_on_erx:
                try:
                    self.h4.guest(
                        f"sh /tmp/h4/h5-harness.sh server-clean {case.id}",
                        timeout=15)
                except Exception:  # noqa: BLE001
                    pass

    def run_latency(self, case: Case) -> None:
        before = self.h4.physical_resource_state()
        stats_before = self.sample_stats()
        cmd = (f"ip netns exec {case.client_ns} ping -6 -c 20 -i 1 -W 2 "
               f"-I 2001:db8:4000::21 {case.dest}")
        r = self.h4.mod.host(cmd, timeout=40)
        text = r.stdout
        tx = re.search(r"(\d+) packets transmitted, (\d+) received", text)
        rtt = re.search(
            r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)",
            text)
        if not tx:
            raise HarnessError(f"latency probe failed: {text[-200:]}")
        sent, recv = int(tx.group(1)), int(tx.group(2))
        loss = 100.0 * (sent - recv) / sent if sent else 100.0
        client = {
            "transmitted": sent, "received": recv,
            "loss_pct": round(loss, 2),
            "rtt_min_ms": float(rtt.group(1)) if rtt else None,
            "rtt_avg_ms": float(rtt.group(2)) if rtt else None,
            "rtt_max_ms": float(rtt.group(3)) if rtt else None,
            "rtt_mdev_ms": float(rtt.group(4)) if rtt else None,
            "percentiles": "NOT_SUPPORTED (no timestamping echo service)",
        }
        after = self.h4.physical_resource_state()
        stats_after = self.sample_stats()
        result = {
            "id": case.id, "path": case.path, "proto": "latency",
            "size": 0, "rate_mbps": 0, "duration": case.duration,
            "rep": 1, "direction": "forward", "external_generator": True,
            "valid": True, "optional": False, "client": client,
            "server": {}, "stats": {
                "cpu": cpu_delta(stats_before.get("proc_stat", {}),
                                 stats_after.get("proc_stat", {})),
                "softirq": softirq_delta(stats_before.get("softirqs", {}),
                                         stats_after.get("softirqs", {})),
                "netdev": netdev_delta(stats_before.get("netdev", {}),
                                       stats_after.get("netdev", {})),
                "vxlan": vxlan_delta(stats_before.get("vxlan", {}),
                                     stats_after.get("vxlan", {})),
            },
            "resource": {
                "before": before, "after": after,
                "mem_delta_kb": self._delta(before, after,
                                            "mem_available_kb"),
            },
            "host": {}, "notes": "",
        }
        self.check_safety(before, after, stats_before, stats_after)
        self.results.append(result)
        self.h4.mod.log(
            f"H5_LATENCY_RESULT {case.id} loss={loss} "
            f"avg={client['rtt_avg_ms']}")

    # -- helpers -----------------------------------------------------------
    @staticmethod
    def _delta(before, after, key):
        if not before or not after:
            return None
        a, b = before.get(key), after.get(key)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return b - a
        return None

    def sample_stats(self) -> dict:
        rc, out = self.h4.guest("sh /tmp/h4/h5-harness.sh stats", timeout=30)
        return parse_h5_stats(out)

    def read_server(self, case_id: str) -> str:
        for _ in range(10):
            rc, out = self.h4.guest(
                f"sh /tmp/h4/h5-harness.sh server-state {case_id}",
                timeout=15)
            if "H5SERVER_DONE" in out:
                m = re.search(
                    r"H5SERVER_SECTION out\n(.*?)\nH5SERVER_SECTION err",
                    out, re.S)
                if m and m.group(1).strip() != "__ABSENT__":
                    return m.group(1)
            time.sleep(1)
        return ""

    def wait_tcp(self, port: int, ns: str, timeout: float) -> bool:
        end = time.time() + timeout
        hexport = f"{port:04X}"
        while time.time() < end:
            out = self.h4.mod.host_out(
                f"ip netns exec {ns} grep -qi ':{hexport} ' /proc/net/tcp6 "
                "&& echo READY || echo WAIT")
            if "READY" in out:
                return True
            time.sleep(0.5)
        return False

    def check_safety(self, before, after, stats_before, stats_after) -> None:
        if not after:
            raise SafetyStop("missing post-case resource state")
        mem = after.get("mem_available_kb")
        if mem is not None and mem < 49152:
            raise SafetyStop(f"MemAvailable {mem} kB below hard floor")
        if mem is not None and mem < 65536:
            self.h4.mod.record_status("H5 runtime warning", "WARN",
                                      f"MemAvailable {mem} kB")
        for key in ("oom_kill", "dmesg_fail"):
            delta = self._delta(before, after, key)
            if delta is not None and delta > 0:
                raise SafetyStop(f"{key} increased by {delta}")
        health = self.h4.physical_health_keys(after)
        failures, warnings = self.h4.check_health(health)
        if failures:
            raise SafetyStop("; ".join(failures))
        for warning in warnings:
            self.h4.mod.record_status("H5 health warning", "WARN", warning)

    # -- teardown and summary ---------------------------------------------
    def post_verify(self) -> None:
        cmd = (
            "if grep -q '^srv6_core ' /proc/modules; then echo MODULE_PRESENT; "
            "else echo MODULE_ABSENT; fi; "
            "if [ -e /tmp/h4 ]; then echo STAGE_PRESENT; else echo "
            "STAGE_ABSENT; fi; "
            "if ip netns list 2>/dev/null | grep -q '^h4'; then echo "
            "NS_PRESENT; else echo NS_ABSENT; fi; "
            "if sudo -n ip6tables -t mangle -S H5_BOUNDARY >/dev/null "
            "2>&1; then echo H5_CHAIN_PRESENT; else echo H5_CHAIN_ABSENT; fi; "
            f"if ip -6 route show {H5_BASELINE_ADDR}/128 2>/dev/null | "
            "grep -q .; then echo H5_ROUTE_PRESENT; else echo H5_ROUTE_ABSENT; "
            "fi; echo FORWARDING=$(cat /proc/sys/net/ipv6/conf/all/forwarding); "
            "echo TAINT=$(cat /proc/sys/kernel/tainted)")
        r = self.h4._ssh(cmd, timeout=30)
        out = r.stdout
        self.post = {
            "module_absent": self.h4.line_token("MODULE_ABSENT", out),
            "staging_absent": self.h4.line_token("STAGE_ABSENT", out),
            "namespaces_absent": self.h4.line_token("NS_ABSENT", out),
            "h5_chain_absent": self.h4.line_token("H5_CHAIN_ABSENT", out),
            "h5_route_absent": self.h4.line_token("H5_ROUTE_ABSENT", out),
            "forwarding": self._token_value(out, "FORWARDING"),
            "taint": self._token_value(out, "TAINT"),
        }
        self.post_ok = all((
            self.post["module_absent"], self.post["staging_absent"],
            self.post["namespaces_absent"], self.post["h5_chain_absent"],
            self.post["h5_route_absent"]))
        self.h4.mod.record("H5 post-run state", self.post_ok, str(self.post))

    @staticmethod
    def _token_value(text: str, key: str):
        m = re.search(rf"(?m)^{key}=(\S+)$", text)
        return m.group(1) if m else None

    def write_summary(self) -> None:
        H5_WORK.mkdir(parents=True, exist_ok=True)
        summary = {
            "schema_version": "1.0", "phase": "H5",
            "baseline_head": "91452a76fe1d6201bc7d88b9455417bc40d8097c",
            "execution_head": git_head(),
            "candidate": self.h4.CANDIDATE_SHA,
            "attempt": self.attempt,
            "started": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                     time.gmtime(self.started_wall)),
            "work_dir": str(H5_WORK),
            "aborted": self.aborted, "stop_reason": self.stop_reason,
            "h5_cleanup_ok": self.h5_cleanup_ok,
            "teardown_ok": self.teardown_ok, "post_ok": self.post_ok,
            "post": self.post, "cases": self.results,
            "lifecycle_results": self.h4.mod.RESULTS,
            "plan": self.plan(),
        }
        (H5_WORK / "campaign.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        self.h4.mod.log(
            f"H5_CAMPAIGN_RESULT cases={len(self.results)} "
            f"aborted={self.aborted} h5_cleanup={self.h5_cleanup_ok} "
            f"teardown={self.teardown_ok} post={self.post_ok}")

    def execute(self) -> int:
        if os.environ.get("H5_PHYSICAL_AUTHORIZED") != "1":
            print("H5_REFUSED: H5_PHYSICAL_AUTHORIZED=1 is required")
            return 2
        try:
            self.check_confirmation()
            self.lock.acquire()
            others = CampaignLock.other_processes()
            if others:
                raise CampaignError(
                    "another physical controller is running: "
                    + "; ".join(others[:3]))
            H5_WORK.mkdir(parents=True, exist_ok=True)
            self.h4.mod.LOG = H5_WORK / "campaign.log"
            self.h4.mod.SUMMARY = H5_WORK / "campaign-summary.json"
            self.h4.mod.LOG_FILE = open(self.h4.mod.LOG, "wb")
            self.h4.mod.HOST_INVARIANTS.update(self.h4.initial_ns_snapshot())
            self.h4.mod.log("H5_CAMPAIGN_START attempt="
                            f"{self.attempt} plan={len(self.cases)} cases")
            self.watchdog = Watchdog(self.h4.ERX_USER, self.h4.ERX_HOST,
                                     self.deadline)
            try:
                self.h4.open_session()
                self.h4.refuse_existing_state()
                self.began = True
                self.h4.physical_resource_gate("starting")
                self.h4.headroom_gate("pre-staging",
                                      self.h4.STAGING_ESTIMATE_KB)
                self.h4.setup_host()
                staged = self.h4.stage_guest()
                self.stage_h5_harness()
                self.h4.physical_resource_gate("pre-mutation")
                self.h4.headroom_gate("pre-insertion", staged)
                self.h4.PRE_CAPTURE_TAKEN = self.h4.capture_erx("pre")
                self.h4.insert_module()
                self.h4.setup_guest()
                self.setup_h5_host()
                self.setup_h5_guest()
                self.precheck_paths()
                self.watchdog.start()
                self.run_cases()
            except Exception as exc:  # noqa: BLE001
                self.aborted = True
                self.stop_reason = str(exc)
                self.h4.mod.log(f"H5_CAMPAIGN_ABORTED {exc}")
                self.h4.mod.record("H5 campaign", False, str(exc))
            finally:
                if self.watchdog is not None:
                    self.watchdog.stop()
                if not self.began:
                    # Refused before staging: do not run the automatic
                    # teardown, because retained recovery tooling must not be
                    # removed.
                    self.h4.stop_guest()
                    self.lock.release()
                    return 2
                try:
                    self.h5_cleanup_ok = self.cleanup_h5_guest()
                except Exception as exc:  # noqa: BLE001
                    self.h5_cleanup_ok = False
                    self.h4.mod.record("H5 cleanup", False, str(exc))
                try:
                    self.h5_host_cleanup_ok = self.cleanup_h5_host()
                except Exception as exc:  # noqa: BLE001
                    self.h5_host_cleanup_ok = False
                    self.h4.mod.record("H5 host cleanup", False, str(exc))
                try:
                    self.teardown_ok = self.h4.cleanup_all()
                except Exception as exc:  # noqa: BLE001
                    self.teardown_ok = False
                    self.h4.mod.record("H5 teardown", False, str(exc))
                try:
                    self.post_verify()
                except Exception as exc:  # noqa: BLE001
                    self.post_ok = False
                    self.h4.mod.record("H5 post-run state", False, str(exc))
                self.write_summary()
                if self.h4.mod.LOG_FILE:
                    self.h4.mod.LOG_FILE.close()
                    self.h4.mod.LOG_FILE = None
                self.lock.release()
        except Exception as exc:  # noqa: BLE001
            print(f"H5_REFUSED {exc}")
            self.lock.release()
            return 2
        return 0 if (not self.aborted and self.h5_cleanup_ok
                     and self.h5_host_cleanup_ok
                     and self.teardown_ok and self.post_ok) else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--max-seconds", type=int, default=H5_MAX_SECONDS)
    parser.add_argument("--max-mbps", type=int, default=H5_MAX_MBPS)
    parser.add_argument("--max-pps", type=int, default=H5_MAX_PPS)
    parser.add_argument("--summary-out", default="")
    args = parser.parse_args()
    if args.attempt < 1 or args.attempt > H5_MAX_ATTEMPTS:
        print("H5_REFUSED: attempt must be 1..3")
        return 2
    if args.max_seconds < 600 or args.max_seconds > 7200:
        print("H5_REFUSED: --max-seconds must be 600..7200")
        return 2
    if args.max_mbps < 1 or args.max_mbps > H5_MAX_MBPS:
        print(f"H5_REFUSED: --max-mbps must be 1..{H5_MAX_MBPS}")
        return 2
    campaign = H5Campaign(args.attempt, args.max_seconds,
                          args.max_mbps, args.max_pps)
    if args.plan:
        print(json.dumps(campaign.plan(), indent=2))
        return 0
    if args.preflight:
        return campaign.preflight()
    if not args.execute:
        print("H5_REFUSED: pass --plan, --preflight or --execute")
        return 2
    return campaign.execute()


if __name__ == "__main__":
    sys.exit(main())
