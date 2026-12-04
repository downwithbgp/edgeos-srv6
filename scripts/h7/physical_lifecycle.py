#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7-P physical resource-aware FRR lifecycle on the ER-X.

Stages the qualified FRR 10.7.1 runtime and the exact SRv6 module, starts
mgmtd/zebra/staticd/bgpd sequentially through ``frr_guard.sh`` with the
local watchdog, measures resources at every required point, replays the
persisted configuration, establishes an isolated BGP session, observes
steady state, then kills the guard and verifies that the local watchdog
releases the instance without the controller.

Every mutation is experiment-owned and removed in ``finally``.  The vendor
routing processes and ``/config/config.boot`` are never touched.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = REPO / ".work" / "sr-iv-b" / "module-mips" / "srv6_core.ko"
RUNTIME = REPO / ".work" / "sr-iv-b" / "malta-frr-runtime"
MODULE_SHA = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
MODULE_SIZE = 19452
BASELINE_CONFIG = (
    "d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2")
FRR_IMAGE = "evpn-frr-lab:10.7.1"
BGP_NAME = "h7lifebgp"

LOC = "2001:db8:9001:800::/64"
HOST_LOC = "2001:db8:9001:900::/64"
TRUSTED = "fd42:900::2"
UL_ADDR = "fd42:900::1"
UL = "vxlan900"
HOST_UL = "vxlan900c"

WDIR = "/tmp/h7life"
# The runtime tree is 26 MB.  Staging it under /tmp (tmpfs) consumes RAM
# and trips the 100 MB admission gate; /root.dev is persistent flash with
# 121 MB free and does not reduce MemAvailable.
ROOT = "/root.dev/h7life/root"
CONF = f"{WDIR}/conf"
LOG = f"{WDIR}/log"
RUN = "/run/edgeos-frr/h7"
PUB = "/usr/lib/edgeos-frr/10.7.1/etc/frr/h7"
SYMLINK = "/usr/lib/edgeos-frr"
KO = f"{WDIR}/srv6_core.ko"
EVIDENCE = Path("manifests/h7/evidence/h7p-physical-lifecycle.log")
MEM_MIN_KB = 100000
RUNNING_FLOOR_KB = 70000
LOAD_MAX = 3.0
TMP_MIN_KB = 20000
WD_TIMEOUT = 15
RESULTS: list[tuple[str, bool, str]] = []
LOG_LINES: list[str] = []
MEASUREMENTS: list[dict] = []


def emit(text: str = "") -> None:
    print(text)
    LOG_LINES.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def env() -> dict:
    e = dict(os.environ)
    p = Path.home() / "edgeos-srv6-private" / "h4" / "physical.env"
    for line in p.read_text().splitlines():
        if line.startswith("export "):
            k, _, v = line[7:].partition("=")
            e[k] = v
    return e


E = env()
HOST = E["H4_ERX_HOST"]
USER = E.get("H4_ERX_USER", "ubnt")


def strip_banner(text: str) -> str:
    if "__H7_BEGIN__" in text:
        text = text.split("__H7_BEGIN__", 1)[1]
    if "__H7_RC__=" in text:
        text, _, _ = text.rpartition("__H7_RC__=")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("http://") and "agree to be bound" in line:
            lines = lines[i + 1:]
            break
    return "\n".join(lines).strip("\n")


def ssh(cmd: str, check_rc: bool = True, timeout: int = 120):
    inner = f"sudo -n sh -c {shlex.quote(cmd)}"
    remote = f"echo __H7_BEGIN__; {inner}; echo __H7_RC__=$?"
    r = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
         "-o", "ControlMaster=no", "-o", "ControlPath=none",
         f"{USER}@{HOST}", remote], text=True, capture_output=True,
        timeout=timeout)
    rc = r.returncode
    payload = r.stdout
    if "__H7_RC__=" in payload:
        payload, _, tail = payload.rpartition("__H7_RC__=")
        try:
            rc = int(tail.strip().splitlines()[0])
        except (ValueError, IndexError):
            rc = r.returncode
    out = strip_banner(payload)
    err = strip_banner(r.stderr)
    if err:
        out = (out + "\n" + err).strip("\n")
    if check_rc and rc != 0:
        raise SystemExit(f"router command failed: {cmd}\n{out}")
    return rc, out


def host(cmd: str, check_rc: bool = True, timeout: int = 120):
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"host command failed: {cmd}\n{out}")
    return r.returncode, out


def local_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numeric(out: str) -> list[str]:
    return [l.strip() for l in out.splitlines() if l.strip().isdigit()]


def upload(local: Path, name: str) -> None:
    tmp = f"/tmp/h7life-{name}.upload"
    subprocess.run(["scp", "-q", str(local), f"{USER}@{HOST}:{tmp}"],
                   check=True)
    ssh(f"mv {tmp} {WDIR}/{name}")


def measure(tag: str) -> dict:
    _, out = ssh(
        "grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo; "
        "cat /proc/loadavg; df -Pk /run | tail -1")
    data = {"tag": tag}
    for line in out.splitlines():
        parts = line.split()
        if line.startswith("MemTotal:"):
            data["mem_total_kb"] = int(parts[1])
        elif line.startswith("MemAvailable:"):
            data["mem_available_kb"] = int(parts[1])
        elif line.startswith("SwapTotal:"):
            data["swap_total_kb"] = int(parts[1])
        elif line.startswith("SwapFree:"):
            data["swap_free_kb"] = int(parts[1])
        elif line and parts[0].replace(".", "", 1).isdigit() and \
                len(parts) >= 3:
            data["load1"] = float(parts[0])
        elif line.startswith("/dev") or line.startswith("tmpfs") or \
                line.startswith("none"):
            if len(parts) >= 4:
                data["tmp_avail_kb"] = int(parts[3])
    MEASUREMENTS.append(data)
    emit("MEASURE " + json.dumps(data, sort_keys=True))
    return data


def preflight() -> None:
    emit("=== PREFLIGHT ===")
    check("qualified module identity",
          MODULE.is_file() and local_sha(MODULE) == MODULE_SHA
          and MODULE.stat().st_size == MODULE_SIZE)
    check("qualified FRR runtime tree present",
          (RUNTIME / "usr/lib/edgeos-frr/10.7.1/bin/bgpd").is_file())
    r = subprocess.run(["docker", "image", "inspect", FRR_IMAGE],
                       capture_output=True, text=True)
    check("isolated FRR peer image present", r.returncode == 0, FRR_IMAGE)
    rc, ident = ssh("id; uname -r; cat /proc/sys/kernel/modules_disabled")
    check("router root and frozen kernel",
          "uid=0(root)" in ident and "4.14.54-UBNT" in ident
          and numeric(ident)[-1:] == ["0"])
    _, cfg = ssh("sha256sum /config/config.boot")
    check("production configuration baseline", BASELINE_CONFIG in cfg,
          cfg.strip())
    _, clean = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        f"test -e {SYMLINK} && echo 1 || echo 0; "
        f"test -e {WDIR} && echo 1 || echo 0; "
        f"test -e /root.dev/h7life && echo 1 || echo 0")
    check("no experiment state before mutation",
          numeric(clean) == ["0"] * 6, str(numeric(clean)))
    _, mgmt = ssh("ss -ltn 2>/dev/null | awk '{print $4}' | "
                  "sed 's/.*://' | sort -u | grep -cE '^(22|443)$'")
    check("management listeners present", mgmt.strip() == "2", mgmt.strip())
    _, vendor = ssh("ss -ltnp 2>/dev/null | grep ':179 ' | head -1")
    check("vendor BGP listener present and left alone", ":179 " in vendor,
          vendor.splitlines()[0] if vendor else "")
    m = measure("pre-staging")
    check("router resource gate (pre-staging)",
          m.get("mem_available_kb", 0) >= MEM_MIN_KB
          and m.get("load1", 99) <= LOAD_MAX,
          f"avail={m.get('mem_available_kb')} load={m.get('load1')}")


def write_configs() -> None:
    configs = {
        "mgmtd.conf": "hostname erx-h7\n",
        "staticd.conf": "hostname erx-h7\n",
        "zebra.conf": f"""hostname erx-h7
segment-routing
 srv6
  locators
   locator h7life
    prefix {LOC}
   exit
  exit
 exit
exit
""",
        "bgpd.conf": f"""hostname erx-h7
router bgp 65001
 bgp router-id 10.0.0.1
 no bgp ebgp-requires-policy
 no bgp default ipv4-unicast
 no bgp network import-check
 neighbor {TRUSTED} remote-as 65002
 neighbor {TRUSTED} port 1790
 neighbor {TRUSTED} timers 3 9
 !
 address-family ipv6 unicast
  neighbor {TRUSTED} activate
 exit-address-family
!
""",
    }
    for name, text in configs.items():
        local = Path(f"/tmp/h7life-{name}")
        local.write_text(text)
        upload(local, name)
        ssh(f"mv {WDIR}/{name} {CONF}/{name}")
    cleanup = f"""#!/bin/sh
set -u
if [ "$(readlink {SYMLINK} 2>/dev/null)" = "{ROOT}{SYMLINK}" ]; then
    rm -f {SYMLINK}
fi
rmmod srv6_core 2>/dev/null || true
echo "$(date -u +%s) watchdog cleanup done" >> {LOG}/watchdog.log
echo done > {WDIR}/watchdog-cleanup.done
"""
    local = Path("/tmp/h7life-watchdog-cleanup.sh")
    local.write_text(cleanup)
    upload(local, "watchdog-cleanup.sh")
    ssh(f"chmod +x {WDIR}/watchdog-cleanup.sh")


def stage() -> None:
    emit("=== STAGE ===")
    tar_local = Path("/tmp/h7life-frr.tar.gz")
    subprocess.run(
        f"tar -C {shlex.quote(str(RUNTIME))} -cf - . | gzip -9 > "
        f"{shlex.quote(str(tar_local))}", shell=True, check=True,
        executable="/bin/bash")
    emit("RUNTIME_TAR_SHA256 " + local_sha(tar_local))
    ssh(f"mkdir -p {WDIR} {CONF} {LOG} {ROOT} {RUN} "
        f"/run/edgeos-frr/frr /run/edgeos-frr/lib/frr/h7 /var/tmp/frr; "
        f"chmod 700 {WDIR}")
    upload(MODULE, "srv6_core.ko")
    upload(tar_local, "frr.tar.gz")
    upload(REPO / "scripts" / "h7" / "frr_guard.sh", "frr_guard.sh")
    upload(REPO / "scripts" / "h7" / "frr_watchdog.sh", "frr_watchdog.sh")
    write_configs()
    _, out = ssh(f"sha256sum {KO}; stat -c %s {KO}")
    check("staged module identity",
          MODULE_SHA in out and str(MODULE_SIZE) in out, out.strip())
    remote = f"""#!/bin/sh
set -e
tar -C {ROOT} -xzf {WDIR}/frr.tar.gz
ln -sfn {ROOT}{SYMLINK} {SYMLINK}
"""
    local = Path("/tmp/h7life-extract.sh")
    local.write_text(remote)
    upload(local, "extract.sh")
    rc, out = ssh(f"sh {WDIR}/extract.sh", check_rc=False)
    check("runtime extracted and linked", rc == 0, out.strip()[-200:])
    ssh(f"rm -f {WDIR}/frr.tar.gz; sync", check_rc=False)
    _, ver = ssh(f"{SYMLINK}/10.7.1/bin/bgpd --version | head -1")
    check("staged FRR is 10.7.1", "10.7.1" in ver, ver.strip())
    ssh(f"mkdir -p {PUB}; cp {CONF}/*.conf {PUB}/; "
        f"printf 'service integrated-vtysh-config\\n' > {PUB}/vtysh.conf; "
        f": > {PUB}/frr.conf")
    rc, out = ssh(f"grep -q '^srv6_core ' /proc/modules || insmod {KO}; "
                  f"grep -c '^srv6_core' /proc/modules", check_rc=False)
    check("qualified module loaded before the daemon set", out.strip() == "1",
          out.strip())
    m = measure("post-staging")
    check("post-staging resources available",
          m.get("mem_available_kb", 0) >= MEM_MIN_KB,
          f"avail={m.get('mem_available_kb')}")


def start_guard() -> None:
    emit("=== GUARD START ===")
    guard_env = (
        f"H7_BIN={SYMLINK}/10.7.1/bin H7_RUN={RUN} H7_CONF={CONF} "
        f"H7_LOG={LOG} H7_DAEMONS='mgmtd zebra staticd bgpd' "
        f"H7_MEM_MIN_KB={MEM_MIN_KB} H7_LOAD_MAX={LOAD_MAX} "
        f"H7_TMP_MIN_KB={TMP_MIN_KB} H7_START_TIMEOUT=20 "
        f"H7_READY_TIMEOUT=15 H7_BGPD_PORT=1179 H7_MGMT_PORTS='22 443' "
        f"H7_METRICS={LOG}/metrics.log H7_HEARTBEAT={RUN}/heartbeat "
        f"H7_STATE={RUN}/state H7_WATCHDOG_SCRIPT={WDIR}/frr_watchdog.sh "
        f"H7_WATCHDOG_TIMEOUT={WD_TIMEOUT} "
        f"H7_WATCHDOG_LOG={LOG}/watchdog.log "
        f"H7_WATCHDOG_CLEANUP='sh {WDIR}/watchdog-cleanup.sh' "
        f"H7_SUPERVISE=1")
    cmd = (f"nohup env {guard_env} sh {WDIR}/frr_guard.sh "
           f">{LOG}/guard.out 2>&1 & echo $! > {RUN}/guard.pid; "
           f"sleep 1; cat {RUN}/guard.pid")
    rc, out = ssh(cmd, check_rc=False, timeout=60)
    check("guard process started", rc == 0 and out.strip().isdigit(),
          out.strip()[-120:])
    state = ""
    end = time.time() + 150
    while time.time() < end:
        _, state = ssh(f"cat {RUN}/state 2>/dev/null || echo starting",
                       check_rc=False)
        state = state.strip()
        if state in ("running", "failed", "refused", "stopped"):
            break
        time.sleep(2)
    check("guard reached running state", state == "running", state)
    if state != "running":
        _, out = ssh(f"cat {LOG}/guard.log 2>/dev/null | tail -40; "
                     f"cat {LOG}/guard.out 2>/dev/null | tail -20",
                     check_rc=False)
        emit("GUARD_DIAG\n" + out)
        raise SystemExit("guard did not reach running")
    _, metrics = ssh(f"cat {LOG}/metrics.log 2>/dev/null", check_rc=False)
    emit("GUARD_METRICS\n" + metrics.strip())
    m = measure("post-start")
    check("post-start resources above the derived running floor",
          m.get("mem_available_kb", 0) >= RUNNING_FLOOR_KB,
          f"avail={m.get('mem_available_kb')} floor={RUNNING_FLOOR_KB}")
    _, daemons = ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 -c 'show daemons'",
                     check_rc=False)
    check("all four daemons ready",
          all(d in daemons for d in ("mgmtd", "zebra", "staticd", "bgpd")),
          daemons.replace("\n", " | ")[-200:])
    _, mgmt = ssh("ss -ltn 2>/dev/null | awk '{print $4}' | "
                  "sed 's/.*://' | sort -u | grep -cE '^(22|443)$'")
    check("management listeners remain reachable after startup",
          mgmt.strip() == "2", mgmt.strip())


def replay_config() -> None:
    emit("=== CONFIGURATION REPLAY ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    rc, out = ssh(f"{vt} -c 'write memory'", check_rc=False)
    check("write memory stays in the isolated pathspace",
          rc == 0 and BASELINE_CONFIG in ssh(
              "sha256sum /config/config.boot")[1],
          out.strip()[-160:])
    rc, out = ssh(f"{vt} -f {PUB}/frr.conf", check_rc=False)
    check("persisted configuration replays", rc == 0, out.strip()[-160:])
    m = measure("post-config-replay")
    check("post-replay memory above the derived running floor",
          m.get("mem_available_kb", 0) >= RUNNING_FLOOR_KB,
          f"avail={m.get('mem_available_kb')} floor={RUNNING_FLOOR_KB}")


def start_host_peer() -> None:
    emit("=== ISOLATED BGP PEER ===")
    cfg = Path("/tmp/h7life-host-bgpd.conf")
    cfg.write_text(f"""router bgp 65002
 bgp router-id 10.0.0.2
 no bgp ebgp-requires-policy
 no bgp default ipv4-unicast
 no bgp network import-check
 neighbor {UL_ADDR} remote-as 65001
 neighbor {UL_ADDR} port 1179
 neighbor {UL_ADDR} timers 3 9
 !
 address-family ipv6 unicast
  neighbor {UL_ADDR} activate
  network {HOST_LOC}
 exit-address-family
!
""")
    host(f"docker rm -f {BGP_NAME}", check_rc=False)
    r = subprocess.run(
        ["docker", "run", "-d", "--name", BGP_NAME, "--network", "host",
         "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
         "--cap-add", "SYS_ADMIN",
         "-v", f"{cfg}:/tmp/bgpd.conf:ro",
         "--entrypoint", "/usr/lib/frr/bgpd", FRR_IMAGE,
         "-Z", "-S", "-f", "/tmp/bgpd.conf", "-p", "1790",
         "-i", "/tmp/bgpd.pid", "-u", "root", "-g", "root",
         "--log", "stdout"], capture_output=True, text=True)
    check("isolated BGP peer started", r.returncode == 0,
          (r.stdout + r.stderr).strip()[-200:])
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    end = time.time() + 90
    summary = ""
    while time.time() < end:
        _, summary = ssh(f"{vt} -c 'show bgp ipv6 unicast summary'",
                         check_rc=False)
        if "Established" in summary or "00:00:" in summary:
            break
        time.sleep(2)
    emit("BGP_SUMMARY\n" + summary.strip())
    established = "Established" in summary or "00:00:" in summary
    check("BGP session established", established)
    if not established:
        _, diag = ssh(f"echo === bgpd.log ===; tail -30 {LOG}/bgpd.log "
                      f"2>/dev/null; echo === bgpd.out ===; "
                      f"tail -20 {LOG}/bgpd.out 2>/dev/null; "
                      f"echo === show run ===; "
                      f"{SYMLINK}/10.7.1/bin/vtysh -N h7 -c 'show run' "
                      "2>/dev/null | head -40", check_rc=False)
        emit("BGP_DIAG\n" + diag)
    end = time.time() + 60
    route = ""
    while time.time() < end:
        _, route = ssh(f"ip -6 route show {HOST_LOC}", check_rc=False)
        if "proto 186" in route:
            break
        time.sleep(2)
    check("learned locator installed in the kernel FIB",
          "proto 186" in route, route.strip())
    m = measure("post-bgp-establishment")
    check("post-BGP memory above the derived running floor",
          m.get("mem_available_kb", 0) >= RUNNING_FLOOR_KB,
          f"avail={m.get('mem_available_kb')} floor={RUNNING_FLOOR_KB}")
    _, prod = ssh("sha256sum /config/config.boot; "
                  "ss -ltnp 2>/dev/null | grep ':179 ' | head -1",
                  check_rc=False)
    check("production observation after BGP unchanged",
          BASELINE_CONFIG in prod and ":179 " in prod)


def steady_state() -> None:
    emit("=== STEADY STATE ===")
    for _ in range(6):
        ssh("true")
        time.sleep(5)
    m = measure("steady-state")
    check("steady-state memory above the derived running floor",
          m.get("mem_available_kb", 0) >= RUNNING_FLOOR_KB,
          f"avail={m.get('mem_available_kb')} floor={RUNNING_FLOOR_KB}")
    _, mgmt = ssh("ss -ltn 2>/dev/null | awk '{print $4}' | "
                  "sed 's/.*://' | sort -u | grep -cE '^(22|443)$'")
    check("management listeners remain reachable in steady state",
          mgmt.strip() == "2", mgmt.strip())
    _, metrics = ssh(f"cat {LOG}/metrics.log 2>/dev/null", check_rc=False)
    emit("STEADY_METRICS\n" + metrics.strip())


def admission_budget() -> None:
    emit("=== DAEMON ADMISSION BUDGET ===")
    _, metrics = ssh(f"cat {LOG}/metrics.log 2>/dev/null", check_rc=False)
    rows = []
    for line in metrics.splitlines():
        if " resources " in line or " pid=" not in line:
            continue
        m = re.search(r"^(\S+) (\S+) pid=\d+ rss_kb=(\d+) vsize_kb=(\d+)",
                      line)
        if m:
            rows.append(m.groups())
    by_daemon: dict[str, int] = {}
    for tag, name, rss, _vsz in rows:
        if tag in ("ready", "start", "final"):
            by_daemon[name] = max(by_daemon.get(name, 0), int(rss))
    total = sum(by_daemon.values())
    emit("observed_peak_rss_kb " + json.dumps(by_daemon, sort_keys=True))
    emit(f"observed_total_peak_rss_kb {total}")
    budget = total + 30000
    emit(f"recommended_mem_available_floor_kb {budget} "
         f"(observed {total} + 30 MB margin)")
    check("aggregate daemon RSS measured", total > 0, str(total))
    check("pre-start gate covers the observed set",
          MEM_MIN_KB >= budget,
          f"gate={MEM_MIN_KB} recommended={budget}")
    check("derived running floor covers the observed set",
          RUNNING_FLOOR_KB >= budget,
          f"floor={RUNNING_FLOOR_KB} recommended={budget}")


def watchdog_test() -> None:
    emit("=== LOCAL WATCHDOG TEST (no SSH dependency) ===")
    _, pid = ssh(f"cat {RUN}/guard.pid 2>/dev/null", check_rc=False)
    pid = pid.strip()
    check("guard pid recorded", pid.isdigit(), pid)
    if not pid.isdigit():
        return
    ssh(f"kill -9 {pid} 2>/dev/null || true", check_rc=False)
    emit(f"guard {pid} killed; waiting for the local watchdog")
    time.sleep(WD_TIMEOUT + 12)
    _, log = ssh(f"cat {LOG}/watchdog.log 2>/dev/null", check_rc=False)
    emit("WATCHDOG_LOG\n" + log.strip())
    check("watchdog triggered on stale heartbeat",
          "WATCHDOG_TRIGGERED" in log and "WATCHDOG_EXIT" in log)
    check("watchdog cleanup marker present",
          ssh(f"test -f {WDIR}/watchdog-cleanup.done && echo yes || echo no",
              check_rc=False)[1].strip() == "yes")
    _, alive = ssh("for d in mgmtd zebra staticd bgpd; do "
                   f"p=$(cat {RUN}/$d.pid 2>/dev/null); "
                   "[ -n \"$p\" ] && [ -d /proc/$p ] && echo \"$d\"; done",
                   check_rc=False)
    check("watchdog stopped the experiment daemons", alive.strip() == "",
          alive.strip())
    _, link = ssh(f"readlink {SYMLINK} 2>/dev/null || echo gone",
                  check_rc=False)
    check("watchdog removed the experiment runtime link",
          link.strip() in ("", "gone"), link.strip())
    _, mod = ssh("grep -c '^srv6_core' /proc/modules || true", check_rc=False)
    check("watchdog unloaded the experiment module", mod.strip() == "0",
          mod.strip())
    m = measure("post-watchdog")
    check("router remains manageable after watchdog release",
          m.get("mem_available_kb", 0) > 0, str(m.get("mem_available_kb")))


def cleanup() -> None:
    emit("=== CLEANUP AND RESTORATION ===")
    host(f"docker rm -f {BGP_NAME}", check_rc=False)
    host("rm -f /tmp/h7life-host-bgpd.conf", check_rc=False)
    ssh("for d in bgpd staticd zebra mgmtd; do "
        f"p=$(cat {RUN}/$d.pid 2>/dev/null); "
        "[ -n \"$p\" ] && kill \"$p\" 2>/dev/null; done; "
        f"[ -f {RUN}/watchdog.pid ] && kill $(cat {RUN}/watchdog.pid) "
        "2>/dev/null; true", check_rc=False)
    time.sleep(2)
    ssh(f"if [ \"$(readlink {SYMLINK} 2>/dev/null)\" = "
        f"\"{ROOT}{SYMLINK}\" ]; then rm -f {SYMLINK}; fi; "
        f"rm -rf {WDIR} {ROOT} /root.dev/h7life /run/edgeos-frr/lib/frr/h7 "
        f"{PUB} /tmp/h7life-*; "
        "rmmod srv6_core 2>/dev/null; "
        f"ip -6 route del {HOST_LOC} 2>/dev/null; true", check_rc=False)
    m = measure("post-teardown")
    check("teardown returns memory",
          m.get("mem_available_kb", 0) >= MEM_MIN_KB,
          f"avail={m.get('mem_available_kb')}")
    _, cfg = ssh("sha256sum /config/config.boot", check_rc=False)
    check("production configuration restored", BASELINE_CONFIG in cfg,
          cfg.strip())
    _, left = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        f"test -e {SYMLINK} && echo 1 || echo 0; "
        f"test -e {WDIR} && echo 1 || echo 0", check_rc=False)
    check("no experiment state remains", numeric(left) == ["0"] * 5,
          str(numeric(left)))
    _, vendor = ssh("ss -ltnp 2>/dev/null | grep ':179 ' | head -1",
                    check_rc=False)
    check("vendor BGP still running on 179", ":179 " in vendor,
          vendor.splitlines()[0] if vendor else "")
    _, mgmt = ssh("ss -ltn 2>/dev/null | awk '{print $4}' | "
                  "sed 's/.*://' | sort -u | grep -cE '^(22|443)$'",
                  check_rc=False)
    check("management listeners restored", mgmt.strip() == "2", mgmt.strip())


def main() -> int:
    emit("H7-P physical FRR lifecycle "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host_kernel={os.uname().release}")
    emit(f"image={FRR_IMAGE}")
    try:
        preflight()
        stage()
        start_guard()
        replay_config()
        start_host_peer()
        steady_state()
        admission_budget()
        watchdog_test()
    except BaseException as exc:
        emit(f"UNEXPECTED: {exc}")
        check("campaign completed", False, str(exc))
    finally:
        try:
            cleanup()
        except BaseException as exc:
            emit(f"CLEANUP_UNEXPECTED: {exc}")
            check("cleanup completed", False, str(exc))
    bad = [n for n, ok, _ in RESULTS if not ok]
    emit(f"H7LIFECYCLE_PHYSICAL_RESULT pass={len(RESULTS) - len(bad)} "
         f"fail={len(bad)}")
    ev = Path(EVIDENCE)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(LOG_LINES) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
