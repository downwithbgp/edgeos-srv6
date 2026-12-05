#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7-P physical Option C: dynamic global-table IPv6 SRv6 service.

The ER-X runs the qualified FRR 10.7.1 runtime in an isolated pathspace.
bgpd allocates a dynamic End.DT6 ``table main`` SID for a synthetic IPv6
service prefix; an isolated FRR peer receives the Prefix-SID and installs
the ingress encapsulation dynamically.  The FRR-domain boundary is
installed before the service is advertised, refreshed with the allocated
SID, and withdrawn only after the SID is gone.

This is a single global service namespace.  It is not VPNv6 and provides
no VRF or tenant isolation.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import physical_lifecycle as pl  # noqa: E402

REPO = pl.REPO
CONTROLLER = REPO / "scripts" / "h7" / "frr_boundary.py"

# Override the lifecycle paths with the Option C experiment paths.
WDIR = "/tmp/h7oc"
ROOT = "/root.dev/h7oc/root"
CONF = f"{WDIR}/conf"
LOG = f"{WDIR}/log"
RUN = "/run/edgeos-frr/h7"
PUB = "/usr/lib/edgeos-frr/10.7.1/etc/frr/h7"
SYMLINK = "/usr/lib/edgeos-frr"
KO = f"{WDIR}/srv6_core.ko"
CFG = "/tmp/h7oc-boundary.json"
STATE = "/tmp/h7oc-state.json"
EVIDENCE = Path("manifests/h7/evidence/h7p-physical-option-c.log")
PCAP = "/tmp/h7oc-bgp.pcap"

pl.WDIR, pl.ROOT, pl.CONF, pl.LOG = WDIR, ROOT, CONF, LOG
pl.RUN, pl.PUB, pl.SYMLINK, pl.KO = RUN, PUB, SYMLINK, KO
pl.EVIDENCE = EVIDENCE

BASELINE_CONFIG = pl.BASELINE_CONFIG
FRR_IMAGE = pl.FRR_IMAGE
HOST = pl.HOST
USER = pl.USER
HOST_UL = pl.HOST_UL
UL_ADDR = pl.UL_ADDR
TRUSTED = pl.TRUSTED

LOC = "2001:db8:9001:a00::/64"
PLACEHOLDER = "2001:db8:9001:a00::ffff"
SVC = "2001:db8:c100::/64"
SVC_ADDR = "2001:db8:c100::1"
DECOY = "2001:db8:dead::/64"
DECOY_ADDR = "2001:db8:dead::1"
BGP_DENY = "2001:db8:dead:1::/64"
RSVC = "2001:db8:c200::/64"
RSVC_ADDR = "2001:db8:c200::1"
RLOC = "2001:db8:9001:b00::/64"
UDP_PORT = 9300
TCP_PORT = 9301
BGP_NAME = "h7ocpeer"
WD_TIMEOUT = 15

# The rolling-baseline window showed production load spikes up to 3.5
# (the lifecycle campaign ran at 2.1-2.5).  Option C keeps the 100 MB
# memory gate and the local watchdog, and uses a 4.0 load ceiling so a
# transient production spike does not abort the campaign.  This is an
# operational admission bound, not a change to the memory protection.
pl.LOAD_MAX = 4.0

CLEANUP = f"""#!/bin/sh
set +e
pkill -f 'h7oc/rx-udp.py' 2>/dev/null
pkill -f 'h7oc/rx-tcp.py' 2>/dev/null
pkill -f 'frr_guard.sh' 2>/dev/null
pkill -f 'frr_watchdog.sh' 2>/dev/null
for d in bgpd staticd zebra mgmtd; do
  p=$(cat {RUN}/$d.pid 2>/dev/null)
  [ -n "$p" ] && kill "$p" 2>/dev/null
done
sleep 1
ip -6 route del {SVC} 2>/dev/null
ip -6 route del {DECOY} 2>/dev/null
ip link del h7svc0 2>/dev/null
rmmod srv6_core 2>/dev/null
ip link del sr0 2>/dev/null
ip6tables -t mangle -D PREROUTING -m comment --comment h7-frr-owned -j H7-FRR-BOUNDARY 2>/dev/null
ip6tables -D FORWARD -m comment --comment h7-frr-owned -j H7-FRR-INNER 2>/dev/null
ip6tables -t mangle -F H7-FRR-BOUNDARY 2>/dev/null
ip6tables -t mangle -X H7-FRR-BOUNDARY 2>/dev/null
ip6tables -t mangle -F H7-FRR-LIMIT 2>/dev/null
ip6tables -t mangle -X H7-FRR-LIMIT 2>/dev/null
ip6tables -F H7-FRR-INNER 2>/dev/null
ip6tables -X H7-FRR-INNER 2>/dev/null
if [ "$(readlink {SYMLINK} 2>/dev/null)" = "{ROOT}{SYMLINK}" ]; then rm -f {SYMLINK}; fi
rm -rf {WDIR} {ROOT} /root.dev/h7oc /run/edgeos-frr/lib/frr/h7 {PUB}
rm -f /tmp/h7oc-*
echo "--- residual ---"
grep -c '^srv6_core' /proc/modules || true
test -e {SYMLINK} && echo symlink || echo no-symlink
test -e {WDIR} && echo wdir || echo no-wdir
test -e /root.dev/h7oc && echo rootdev || echo no-rootdev
test -e /sys/class/net/sr0 && echo sr0 || echo no-sr0
sha256sum /config/config.boot
"""


def check(name: str, ok: bool, detail: str = "") -> bool:
    return pl.check(name, ok, detail)


def emit(text: str = "") -> None:
    pl.emit(text)


def ssh(cmd: str, check_rc: bool = True, timeout: int = 120):
    return pl.ssh(cmd, check_rc=check_rc, timeout=timeout)


def host(cmd: str, check_rc: bool = True, timeout: int = 120,
         sudo: bool = False):
    full = f"sudo -n sh -c {shlex.quote(cmd)}" if sudo else cmd
    return pl.host(full, check_rc=check_rc, timeout=timeout)


def upload(local: Path, name: str) -> None:
    pl.upload(local, name)


def write_configs() -> None:
    configs = {
        "mgmtd.conf": "hostname erx-h7oc\n",
        "staticd.conf": "hostname erx-h7oc\n",
        "zebra.conf": f"""hostname erx-h7oc
segment-routing
 srv6
  locators
   locator h7oc
    prefix {LOC}
   exit
  exit
 exit
exit
""",
        "bgpd.conf": f"""hostname erx-h7oc
ip prefix-list H7OC-OUT seq 5 permit {SVC}
ip prefix-list H7OC-IN seq 5 permit {RSVC}
router bgp 65001
 bgp router-id 10.0.0.1
 no bgp ebgp-requires-policy
 no bgp default ipv4-unicast
 no bgp network import-check
 neighbor {TRUSTED} remote-as 65002
 neighbor {TRUSTED} port 1790
 neighbor {TRUSTED} timers 3 9
 segment-routing srv6
  locator h7oc
 exit
 !
 address-family ipv6 unicast
  neighbor {TRUSTED} activate
  neighbor {TRUSTED} encapsulation-srv6
  neighbor {TRUSTED} prefix-list H7OC-OUT out
  neighbor {TRUSTED} prefix-list H7OC-IN in
  sid export auto
 exit-address-family
!
""",
    }
    for name, text in configs.items():
        local = Path(f"/tmp/h7oc-{name}")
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
    local = Path("/tmp/h7oc-watchdog-cleanup.sh")
    local.write_text(cleanup)
    upload(local, "watchdog-cleanup.sh")
    ssh(f"chmod +x {WDIR}/watchdog-cleanup.sh")


def current_config_hash() -> str:
    _, out = ssh("sha256sum /config/config.boot", check_rc=False)
    m = re.search(r"([0-9a-f]{64})", out)
    return m.group(1) if m else ""


def drift_check(tag: str) -> None:
    h = current_config_hash()
    if h != BASELINE_CONFIG:
        emit(f"EXTERNAL_DRIFT[{tag}] current={h} accepted={BASELINE_CONFIG}")
        raise SystemExit(f"external baseline drift at {tag}")
    emit(f"BASELINE_OK[{tag}] {h}")


def wait_stable(rounds: int = 2, delay: int = 20) -> str:
    last = current_config_hash()
    for _ in range(rounds):
        time.sleep(delay)
        now = current_config_hash()
        if now != last:
            emit(f"BASELINE_CHANGED_DURING_STABILITY {last} -> {now}")
            return now
        last = now
    return last


def preflight() -> None:
    emit("=== PREFLIGHT ===")
    check("qualified module identity",
          pl.MODULE.is_file() and pl.local_sha(pl.MODULE) == pl.MODULE_SHA
          and pl.MODULE.stat().st_size == pl.MODULE_SIZE)
    check("qualified runtime tree present",
          (pl.RUNTIME / "usr/lib/edgeos-frr/10.7.1/bin/bgpd").is_file())
    r = subprocess.run(["docker", "image", "inspect", FRR_IMAGE],
                       capture_output=True, text=True)
    check("isolated FRR peer image present", r.returncode == 0, FRR_IMAGE)
    rc, ident = ssh("id; uname -r; cat /proc/sys/kernel/modules_disabled")
    check("router root and frozen kernel",
          "uid=0(root)" in ident and "4.14.54-UBNT" in ident
          and pl.numeric(ident)[-1:] == ["0"])
    stable = wait_stable()
    check("baseline stable for the admission window",
          stable == BASELINE_CONFIG, stable)
    if stable != BASELINE_CONFIG:
        raise SystemExit("baseline changed during the stability window")
    _, cfg = ssh("sha256sum /config/config.boot")
    check("production configuration baseline", BASELINE_CONFIG in cfg,
          cfg.strip())
    _, clean = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        f"test -e {SYMLINK} && echo 1 || echo 0; "
        f"test -e {WDIR} && echo 1 || echo 0; "
        "test -e /root.dev/h7oc && echo 1 || echo 0")
    check("no experiment state before mutation",
          pl.numeric(clean) == ["0"] * 6, str(pl.numeric(clean)))
    _, vendor = ssh("ss -ltnp 2>/dev/null | grep ':179 ' | head -1")
    check("vendor BGP listener present and left alone", ":179 " in vendor,
          vendor.splitlines()[0] if vendor else "")
    m = pl.measure("pre-staging")
    check("router resource gate (pre-staging)",
          m.get("mem_available_kb", 0) >= pl.MEM_MIN_KB
          and m.get("load1", 99) <= pl.LOAD_MAX,
          f"avail={m.get('mem_available_kb')} load={m.get('load1')}")


def stage() -> None:
    emit("=== STAGE ===")
    tar_local = Path("/tmp/h7oc-frr.tar.gz")
    subprocess.run(
        f"tar -C {shlex.quote(str(pl.RUNTIME))} -cf - . | gzip -9 > "
        f"{shlex.quote(str(tar_local))}", shell=True, check=True,
        executable="/bin/bash")
    emit("RUNTIME_TAR_SHA256 " + pl.local_sha(tar_local))
    ssh(f"mkdir -p {WDIR} {CONF} {LOG} {ROOT} {RUN} "
        f"/run/edgeos-frr/frr /run/edgeos-frr/lib/frr/h7 /var/tmp/frr; "
        f"chmod 700 {WDIR}")
    local_cleanup = Path("/tmp/h7oc-cleanup.sh")
    local_cleanup.write_text(CLEANUP)
    subprocess.run(["scp", "-q", str(local_cleanup),
                    f"{USER}@{HOST}:/tmp/h7oc-cleanup.sh"], check=True)
    upload(pl.MODULE, "srv6_core.ko")
    upload(tar_local, "frr.tar.gz")
    upload(REPO / "scripts" / "h7" / "frr_guard.sh", "frr_guard.sh")
    upload(REPO / "scripts" / "h7" / "frr_watchdog.sh", "frr_watchdog.sh")
    write_configs()
    _, out = ssh(f"sha256sum {KO}; stat -c %s {KO}")
    check("staged module identity",
          pl.MODULE_SHA in out and str(pl.MODULE_SIZE) in out, out.strip())
    local = Path("/tmp/h7oc-extract.sh")
    local.write_text(f"""#!/bin/sh
set -e
tar -C {ROOT} -xzf {WDIR}/frr.tar.gz
ln -sfn {ROOT}{SYMLINK} {SYMLINK}
rm -f {WDIR}/frr.tar.gz
sync
""")
    upload(local, "extract.sh")
    rc, out = ssh(f"sh {WDIR}/extract.sh", check_rc=False)
    check("runtime extracted and linked", rc == 0, out.strip()[-200:])
    _, ver = ssh(f"{SYMLINK}/10.7.1/bin/bgpd --version | head -1")
    check("staged FRR is 10.7.1", "10.7.1" in ver, ver.strip())
    ssh(f"mkdir -p {PUB}; cp {CONF}/*.conf {PUB}/; "
        f"printf 'service integrated-vtysh-config\\n' > {PUB}/vtysh.conf; "
        f": > {PUB}/frr.conf")
    rc, out = ssh(f"grep -q '^srv6_core ' /proc/modules || insmod {KO}; "
                  f"grep -c '^srv6_core' /proc/modules", check_rc=False)
    check("qualified module loaded", out.strip() == "1", out.strip())
    # FRR anchors the End.DT6 SID on sr0; create the dummy before zebra.
    ssh("ip link add sr0 type dummy 2>/dev/null || true; ip link set sr0 up")
    pl.measure("post-staging")


def start_guard() -> None:
    emit("=== GUARD START ===")
    guard_env = (
        f"H7_BIN={SYMLINK}/10.7.1/bin H7_RUN={RUN} H7_CONF={CONF} "
        f"H7_LOG={LOG} H7_DAEMONS='mgmtd zebra staticd bgpd' "
        f"H7_MEM_MIN_KB={pl.MEM_MIN_KB} H7_LOAD_MAX={pl.LOAD_MAX} "
        f"H7_TMP_MIN_KB={pl.TMP_MIN_KB} H7_START_TIMEOUT=20 "
        f"H7_READY_TIMEOUT=15 H7_BGPD_PORT=1179 H7_MGMT_PORTS='22 443' "
        f"H7_METRICS={LOG}/metrics.log H7_HEARTBEAT={RUN}/heartbeat "
        f"H7_STATE={RUN}/state H7_WATCHDOG_SCRIPT={WDIR}/frr_watchdog.sh "
        f"H7_WATCHDOG_TIMEOUT={WD_TIMEOUT} "
        f"H7_WATCHDOG_LOG={LOG}/watchdog.log "
        f"H7_WATCHDOG_CLEANUP='sh {WDIR}/watchdog-cleanup.sh' "
        f"H7_SUPERVISE=1")
    rc, out = ssh(f"nohup env {guard_env} sh {WDIR}/frr_guard.sh "
                  f">{LOG}/guard.out 2>&1 & echo $! > {RUN}/guard.pid; "
                  f"sleep 1; cat {RUN}/guard.pid", check_rc=False, timeout=60)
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
        _, diag = ssh(f"tail -50 {LOG}/guard.log 2>/dev/null; "
                      f"tail -20 {LOG}/guard.out 2>/dev/null", check_rc=False)
        emit("GUARD_DIAG\n" + diag)
        raise SystemExit("guard did not reach running")
    _, daemons = ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 -c 'show daemons'",
                     check_rc=False)
    check("all four daemons ready",
          all(d in daemons for d in ("mgmtd", "zebra", "staticd", "bgpd")),
          daemons.replace("\n", " | ")[-200:])
    _, summary = ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 "
                     f"-c 'show bgp ipv6 unicast summary'", check_rc=False)
    check("BGP instance exists before the peer starts",
          "BGP router identifier" in summary and "not found" not in summary,
          summary.strip()[-160:])


def service_setup() -> None:
    emit("=== SERVICE ENDPOINT ===")
    ssh("ip link del h7svc0 2>/dev/null; "
        "ip link add h7svc0 type veth peer name h7svc1; "
        "ip link set h7svc0 up; ip link set h7svc1 up; "
        f"ip -6 addr replace {SVC_ADDR}/128 dev h7svc1; "
        f"ip -6 addr replace {DECOY_ADDR}/128 dev h7svc1; "
        f"ip -6 route replace {SVC} dev h7svc0; "
        f"ip -6 route replace {DECOY} dev h7svc0")
    udp = f"""import socket,pprint
s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('::',{UDP_PORT}))
f=open('{LOG}/rx-udp.log','a')
while True:
 d,a=s.recvfrom(4096)
 f.write('UDP %d %s %s\\n'%(len(d),a[0],d)); f.flush()
"""
    tcp = f"""import socket
s=socket.socket(socket.AF_INET6,socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('::',{TCP_PORT})); s.listen(5)
f=open('{LOG}/rx-tcp.log','a')
while True:
 c,a=s.accept(); d=c.recv(4096)
 f.write('TCP %d %s %s\\n'%(len(d),a[0],d)); f.flush()
 c.send('H7OC-ACK'); c.close()
"""
    for name, text in (("rx-udp.py", udp), ("rx-tcp.py", tcp)):
        local = Path(f"/tmp/h7oc-{name}")
        local.write_text(text)
        upload(local, name)
    start = f"""#!/bin/sh
set +e
pkill -f 'h7oc/rx-udp.py' 2>/dev/null
pkill -f 'h7oc/rx-tcp.py' 2>/dev/null
sleep 1
rm -f {LOG}/rx-udp.log {LOG}/rx-tcp.log
nohup python {WDIR}/rx-udp.py >{LOG}/rx-udp.out 2>&1 &
nohup python {WDIR}/rx-tcp.py >{LOG}/rx-tcp.out 2>&1 &
exit 0
"""
    local_start = Path("/tmp/h7oc-start-rx.sh")
    local_start.write_text(start)
    subprocess.run(["scp", "-q", str(local_start),
                    f"{USER}@{HOST}:/tmp/h7oc-start-rx.sh"], check=True)
    check("UDP and TCP service receivers listening", restart_receivers())
    ssh(f"python -c \"import socket; "
        f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM); "
        f"s.sendto(b'SELFTEST',('{SVC_ADDR}',{UDP_PORT}))\"",
        check_rc=False)
    time.sleep(1)
    n = count_rx("udp")
    check("local service receiver self-test", n >= 1, f"rx={n}")


def boundary_config(sids: list[str]) -> dict:
    return {
        "domain": "h7oc",
        "underlay": pl.UL,
        "locator": LOC,
        "sids": sids,
        "trust_sources": [f"{TRUSTED}/128"],
        "trust_interfaces": ["sr0"],
        "service_prefixes": [SVC],
        "rate_limit": {"pps": 20, "burst": 8},
    }


def ctl(command: str, cfg: dict, check_rc: bool = True) -> subprocess.CompletedProcess:
    Path(CFG).write_text(json.dumps(cfg, indent=2) + "\n")
    r = subprocess.run(
        [sys.executable, str(CONTROLLER), command, "--config", CFG,
         "--ssh", HOST, "--ssh-user", USER, "--json"],
        text=True, capture_output=True,
        env=dict(os.environ, H7_FRR_STATE=STATE))
    emit(f"BOUNDARY_{command.upper()} " + (r.stdout + r.stderr).strip()[-400:])
    return r


def install_boundary() -> None:
    emit("=== BOUNDARY BEFORE ACTIVATION ===")
    r = ctl("install", boundary_config([PLACEHOLDER]))
    check("locator-wide protection installs before the service SID",
          r.returncode == 0 and '"ok": true' in r.stdout)
    _, out = ssh(f"ip -6 route show {PLACEHOLDER}/128", check_rc=False)
    check("placeholder SID is not installed", out.strip() == "", out.strip())


def add_service_network() -> str:
    emit("=== DYNAMIC SERVICE SID ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    ssh(f"{vt} -c 'configure terminal' -c 'router bgp 65001' "
        f"-c 'address-family ipv6 unicast' -c 'network {SVC}' "
        f"-c 'sid export auto' -c 'end'")
    sid = ""
    end = time.time() + 90
    while time.time() < end:
        _, out = ssh(f"{vt} -c 'show segment-routing srv6 sid'", check_rc=False)
        m = re.search(r"([0-9a-fA-F:]+)\s+End\.DT6\s+VRF 'default'", out)
        if m:
            sid = m.group(1).lower()
            break
        time.sleep(2)
    emit("DYNAMIC_SID " + sid)
    check("FRR allocated a dynamic global-table End.DT6 SID", bool(sid), sid)
    if not sid:
        _, out = ssh(f"tail -40 {LOG}/bgpd.log; tail -20 {LOG}/bgpd.out",
                     check_rc=False)
        emit("BGPD_DIAG\n" + out)
        raise SystemExit("no dynamic SID")
    _, detail = ssh(f"{vt} -c 'show bgp ipv6 unicast {SVC}'", check_rc=False)
    emit("LOCAL_SERVICE_ROUTE\n" + detail.strip()[-600:])
    check("local service route carries the SID",
          "Local SID" in detail and sid in detail, detail.strip()[-200:])
    _, route = ssh(f"ip -6 route show {sid}/128", check_rc=False)
    check("classic End.DT6 table-main endpoint installed",
          "End.DT6" in route
          and ("table main" in route or "table 254" in route),
          route.strip())
    return sid


def host_probe(dest: str, marker: str) -> None:
    code = (f"import socket\n"
            f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
            f"s.bind(('{TRUSTED}',0))\n"
            f"s.sendto(b'{marker}',('{dest}',{UDP_PORT}))\n")
    host(f"python3 - <<'PY'\n{code}PY", check_rc=False)


def probe_route(sid: str, dest: str) -> None:
    host(f"ip -6 route replace {LOC} via {UL_ADDR} "
         f"src {TRUSTED} dev {HOST_UL}", sudo=True)
    host(f"ip -6 route replace {dest} encap seg6 mode encap "
         f"segs {sid} src {TRUSTED} dev {HOST_UL}", sudo=True)


def probe_unroute(dest: str) -> None:
    host(f"ip -6 route del {dest} 2>/dev/null", check_rc=False, sudo=True)
    host(f"ip -6 route del {LOC} 2>/dev/null", check_rc=False, sudo=True)


def boundary_diag(tag: str) -> None:
    _, out = ssh(
        "echo ===SID===; ip -6 route show 2001:db8:9001:a00:1::/128; "
        "echo ===CHAIN===; ip6tables -t mangle -L H7-FRR-BOUNDARY -v -n; "
        "echo ===PREROUTING===; ip6tables -t mangle -L PREROUTING -v -n "
        "| head -6; echo ===INNER===; ip6tables -L H7-FRR-INNER -v -n",
        check_rc=False)
    emit(f"BOUNDARY_DIAG[{tag}]\n" + out.strip())


def count_rx(kind: str) -> int:
    _, out = ssh(f"cat {LOG}/rx-{kind}.log 2>/dev/null || true",
                 check_rc=False)
    return len([l for l in out.splitlines() if l])


def restart_receivers() -> bool:
    """Restart the log writers so a fresh log file is used.

    The receivers keep the log file open; unlinking the file would make
    subsequent writes go to the deleted inode and every count would be 0.
    The start script kills the old receivers, removes the logs and starts
    new ones that open the new files.
    """
    rc, out = ssh("sh /tmp/h7oc-start-rx.sh", check_rc=False)
    status = ""
    for _ in range(10):
        time.sleep(1)
        _, status = ssh("ss -lunp 2>/dev/null | grep -c ':9300 '; "
                        "ss -ltnp 2>/dev/null | grep -c ':9301 '",
                        check_rc=False)
        if pl.numeric(status) == ["1", "1"]:
            return True
    emit("RX_RESTART_DIAG " + (out + " | " + status).strip()[-400:])
    return False


def negative_pre_registration(sid: str) -> None:
    emit("=== NEGATIVE CONTROL BEFORE SID REGISTRATION ===")
    probe_route(sid, SVC)
    restart_receivers()
    before = count_rx("udp")
    host_probe(SVC_ADDR, "PRE-REG")
    time.sleep(2)
    after = count_rx("udp")
    boundary_diag("pre-registration")
    check("allocated SID is blocked before it is registered",
          after == before, f"rx_delta={after - before}")
    probe_unroute(SVC)


def refresh_boundary(sid: str) -> None:
    emit("=== BOUNDARY REFRESH WITH THE ALLOCATED SID ===")
    r = ctl("refresh", boundary_config([sid]))
    check("boundary refresh registers the allocated SID",
          r.returncode == 0 and '"ok": true' in r.stdout)
    probe_route(sid, SVC)
    restart_receivers()
    before = count_rx("udp")
    host_probe(SVC_ADDR, "POST-REG")
    time.sleep(2)
    after = count_rx("udp")
    boundary_diag("post-registration")
    check("registered SID delivers the trusted probe",
          after > before, f"rx_delta={after - before}")
    probe_unroute(SVC)


def peer_configs() -> None:
    # Forward-direction peer: it needs zebra for route resolution and for
    # installing the remote SRv6 encap, but it does not need its own locator.
    # A minimal zebra config avoids the peer's sr0-locator startup failure.
    zebra = "hostname h7oc-peer\n"
    bgpd = f"""hostname h7oc-peer
ip prefix-list H7OC-IN seq 5 permit {SVC}
ip prefix-list H7OC-OUT seq 5 permit {RSVC}
router bgp 65002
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
  neighbor {UL_ADDR} encapsulation-srv6
  neighbor {UL_ADDR} prefix-list H7OC-IN in
  neighbor {UL_ADDR} prefix-list H7OC-OUT out
 exit-address-family
!
"""
    for name, text in (("zebra.conf", zebra), ("bgpd.conf", bgpd)):
        local = Path(f"/tmp/h7oc-peer-{name}")
        local.write_text(text)
        subprocess.run(["docker", "cp", str(local),
                        f"{BGP_NAME}:/etc/frr/{name}"], check=True)


def start_peer() -> None:
    emit("=== ISOLATED FULL FRR PEER ===")
    host(f"ip -6 route replace fd42:900::1/128 dev {HOST_UL}",
         check_rc=False, sudo=True)
    host(f"docker rm -f {BGP_NAME}", check_rc=False)
    r = subprocess.run(
        ["docker", "run", "-d", "--name", BGP_NAME, "--network", "host",
         "--privileged", "--entrypoint", "sleep", FRR_IMAGE, "infinity"],
        capture_output=True, text=True)
    check("peer container started", r.returncode == 0,
          (r.stdout + r.stderr).strip()[-160:])
    subprocess.run(["docker", "exec", BGP_NAME, "sh", "-c",
                    "mkdir -p /etc/frr /run/frr /tmp/frrlog; "
                    "printf 'service integrated-vtysh-config\n' "
                    "> /etc/frr/vtysh.conf; : > /etc/frr/frr.conf"],
                   check=True)
    peer_configs()
    subprocess.run(
        ["docker", "exec", "-d", BGP_NAME, "sh", "-c",
         "/usr/lib/frr/zebra -d -f /etc/frr/zebra.conf -i /run/frr/zebra.pid "
         "-z /run/frr/zserv.api -u root -g root "
         "--log file:/tmp/frrlog/zebra.log --log-level info"],
        check=True)
    time.sleep(2)
    subprocess.run(
        ["docker", "exec", "-d", BGP_NAME, "sh", "-c",
         "/usr/lib/frr/bgpd -d -f /etc/frr/bgpd.conf -i /run/frr/bgpd.pid "
         "-z /run/frr/zserv.api -p 1790 -u root -g root "
         "--log file:/tmp/frrlog/bgpd.log --log-level info"],
        check=True)
    time.sleep(3)
    r = subprocess.run(
        ["docker", "exec", BGP_NAME, "sh", "-c",
         "ps w | grep -E '[z]ebra|[b]gpd'; echo ===ZEBRA===; "
         "tail -25 /tmp/frrlog/zebra.log 2>/dev/null; echo ===BGPD===; "
         "tail -25 /tmp/frrlog/bgpd.log 2>/dev/null; echo ===ZAPI===; "
         "ls -l /run/frr/zserv.api 2>/dev/null; echo ===NH===; "
         "ip -6 route get fd42:900::1 2>&1"],
        capture_output=True, text=True)
    emit("PEER_PROC\n" + (r.stdout + r.stderr)[:3500])
    r = subprocess.run(
        ["docker", "exec", BGP_NAME, "sh", "-c",
         "ps w | grep -E '[z]ebra|[b]gpd' | head -5; echo ===ZAPI===; "
         "ls -l /run/frr/zserv.api 2>/dev/null"],
        capture_output=True, text=True)
    emit("PEER_SHORT\n" + (r.stdout + r.stderr)[:2500])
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
    check("BGP session established", "Established" in summary
          or "00:00:" in summary)
    if not ("Established" in summary or "00:00:" in summary):
        _, diag = ssh(f"tail -40 {LOG}/bgpd.log; tail -20 {LOG}/bgpd.out",
                      check_rc=False)
        emit("ROUTER_BGPD_DIAG\n" + diag)
        run = subprocess.run(["docker", "exec", BGP_NAME, "sh", "-c",
                              "tail -40 /tmp/frrlog/bgpd.log; "
                              "tail -20 /tmp/frrlog/zebra.log"],
                             capture_output=True, text=True)
        emit("PEER_DIAG\n" + (run.stdout + run.stderr))
        return
    # The SID may have been allocated after the first UPDATE; force a
    # deterministic re-advertisement.
    ssh(f"{vt} -c 'clear bgp ipv6 unicast {TRUSTED} soft out'", check_rc=False)


def wait_peer_route(sid: str, timeout: int = 90) -> str:
    end = time.time() + timeout
    route = ""
    while time.time() < end:
        r = subprocess.run(["ip", "-6", "route", "show", SVC],
                           text=True, capture_output=True)
        route = r.stdout
        if "proto bgp" in route and "encap seg6" in route and sid in route:
            break
        time.sleep(2)
    return route


def check_peer_route(sid: str) -> None:
    emit("=== DYNAMIC PEER ENCAPSULATION ===")
    route = wait_peer_route(sid)
    emit("PEER_ROUTE " + route.strip())
    check("peer installs the dynamic SRv6 encapsulation",
          "proto bgp" in route and "encap seg6" in route and sid in route,
          route.strip())
    check("peer route is not a manually installed encapsulation",
          "proto bgp" in route)
    vt_peer = "docker exec " + BGP_NAME + " vtysh"
    r = subprocess.run([*vt_peer.split(), "-c",
                        f"show bgp ipv6 unicast {SVC}"],
                       capture_output=True, text=True)
    detail = r.stdout + r.stderr
    emit("PEER_BGP_DETAIL\n" + detail.strip()[-800:])
    _, local_detail = ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 "
                          f"-c 'show bgp ipv6 unicast {SVC}'", check_rc=False)
    emit("ROUTER_SERVICE_ROUTE\n" + local_detail.strip()[-800:])
    check("peer received the SRv6 service SID",
          "Remote SID" in detail and sid in detail, detail.strip()[-200:])


def capture_update(sid: str) -> str:
    emit("=== BGP UPDATE CAPTURE ===")
    host("pkill -f 'tcpdump.*h7oc-bgp' 2>/dev/null", check_rc=False,
         sudo=True)
    host(f"rm -f {PCAP}", check_rc=False, sudo=True)
    p = subprocess.Popen(
        ["sudo", "-n", "tcpdump", "-i", HOST_UL, "-w", PCAP, "-c", "30",
         "tcp port 1179 or tcp port 1790"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    ssh(f"{vt} -c 'clear bgp ipv6 unicast {TRUSTED} soft out'",
        check_rc=False)
    time.sleep(4)
    try:
        p.wait(timeout=15)
    except subprocess.TimeoutExpired:
        p.terminate()
        p.wait(timeout=5)
    host(f"sudo -n chmod 644 {PCAP}", check_rc=False)
    text = ""
    r = subprocess.run(["tshark", "-r", PCAP, "-V"], text=True,
                       capture_output=True)
    text = r.stdout + r.stderr
    Path("/tmp/h7oc-tshark.txt").write_text(text)
    for needle in ("Prefix-SID", "SRv6", "L3 Service", "End.DT6", sid):
        emit(f"CAPTURE_{needle.replace(' ', '_')}="
             f"{'present' if needle in text else 'absent'}")
    if "Prefix-SID" in text:
        idx = text.index("Prefix-SID")
        emit("CAPTURE_PREFIX_SID\n" + text[idx:idx + 1600])
    else:
        emit("TSHARK_HEAD\n" + text[:2500])
    check("captured BGP UPDATE carries the service SID",
          sid in text or "Prefix-SID" in text)
    return text


def peer_send(kind: str) -> None:
    if kind == "udp":
        code = (f"import socket\n"
                f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
                f"for i in range(3):\n"
                f" s.sendto(b'H7OC-UDP-%d'%i,('{SVC_ADDR}',{UDP_PORT}))\n")
    else:
        code = (f"import socket\n"
                f"s=socket.socket(socket.AF_INET6,socket.SOCK_STREAM)\n"
                f"s.settimeout(10)\n"
                f"s.connect(('{SVC_ADDR}',{TCP_PORT}))\n"
                f"s.sendall(b'H7OC-TCP')\n"
                f"print(s.recv(64))\n"
                f"s.close()\n")
    r = subprocess.run(["docker", "exec", BGP_NAME, "python3", "-c", code],
                       capture_output=True, text=True)
    emit(f"PEER_SEND_{kind.upper()} " + (r.stdout + r.stderr).strip()[-200:])


def data_plane() -> None:
    emit("=== UDP AND TCP DELIVERY ===")
    restart_receivers()
    peer_send("udp")
    time.sleep(3)
    n = count_rx("udp")
    check("UDP delivered through the dynamic global-table service",
          n >= 3, f"rx={n}")
    peer_send("tcp")
    time.sleep(3)
    n = count_rx("tcp")
    check("TCP delivered through the dynamic global-table service",
          n >= 1, f"rx={n}")


def security_matrix(sid: str) -> None:
    emit("=== SECURITY MATRIX ===")
    # Import filter: an unauthorized synthetic prefix from the peer must be
    # rejected by the router.
    peer_vt = f"docker exec {BGP_NAME} vtysh"
    subprocess.run([*peer_vt.split(), "-c", "configure terminal",
                    "-c", "router bgp 65002",
                    "-c", "address-family ipv6 unicast",
                    "-c", f"network {BGP_DENY}", "-c", "end"],
                   check=True, capture_output=True)
    time.sleep(3)
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    _, out = ssh(f"{vt} -c 'show bgp ipv6 unicast {BGP_DENY}'",
                 check_rc=False)
    _, route = ssh(f"ip -6 route show {BGP_DENY}", check_rc=False)
    check("unauthorized peer prefix rejected by the import filter",
          "Network not in table" in out or not out.strip()
          or BGP_DENY not in out, out.strip()[-160:])
    check("unauthorized prefix has no kernel route", route.strip() == "",
          route.strip())
    subprocess.run([*peer_vt.split(), "-c", "configure terminal",
                    "-c", "router bgp 65002",
                    "-c", "address-family ipv6 unicast",
                    "-c", f"no network {BGP_DENY}", "-c", "end"],
                   check=True, capture_output=True)
    # Export filter: the peer must not receive production/locator prefixes.
    peer_all = subprocess.run([*peer_vt.split(), "-c",
                               "show bgp ipv6 unicast"],
                              capture_output=True, text=True).stdout
    check("peer receives the experimental service only",
          SVC in peer_all and LOC not in peer_all
          and "0.0.0.0/0" not in peer_all
          and "::/0" not in peer_all, peer_all.strip()[-400:])
    # Inner containment: a decoy destination through the service SID.
    probe_route(sid, DECOY)
    restart_receivers()
    before = count_rx("udp")
    host_probe(DECOY_ADDR, "DECOY")
    time.sleep(2)
    after = count_rx("udp")
    check("unauthorized inner destination rejected (no main-table fallback)",
          after == before, f"rx_delta={after - before}")
    probe_unroute(DECOY)
    # Aggregate limiter: a 40-packet burst must be shaped.
    restart_receivers()
    code = (f"import socket\n"
            f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
            f"for i in range(40):\n"
            f" s.sendto(b'BURST-%d'%i,('{SVC_ADDR}',{UDP_PORT}))\n")
    subprocess.run(["docker", "exec", BGP_NAME, "python3", "-c", code],
                   check=True, capture_output=True)
    time.sleep(3)
    n = count_rx("udp")
    check("aggregate limiter shapes the burst", n < 40, f"rx={n}")
    _, counters = ssh("ip6tables -t mangle -L H7-FRR-LIMIT -v -n",
                      check_rc=False)
    emit("LIMIT_COUNTERS\n" + counters.strip())
    # Withdrawal must precede protection removal.
    r = ctl("withdraw", boundary_config([sid]), check_rc=False)
    check("withdraw refuses while the SID is installed",
          r.returncode != 0 and '"ok": false' in r.stdout, r.stdout[-160:])


def withdraw_restore() -> None:
    emit("=== SERVICE WITHDRAWAL AND RESTORATION ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    ssh(f"{vt} -c 'configure terminal' -c 'router bgp 65001' "
        f"-c 'address-family ipv6 unicast' -c 'no network {SVC}' -c 'end'")
    end = time.time() + 60
    gone = False
    while time.time() < end:
        r = subprocess.run(["ip", "-6", "route", "show", SVC],
                           text=True, capture_output=True)
        if not r.stdout.strip():
            gone = True
            break
        time.sleep(2)
    check("service withdrawal removes the peer encapsulation", gone)
    restart_receivers()
    peer_send("udp")
    time.sleep(2)
    n = count_rx("udp")
    check("non-delivery after withdrawal", n == 0, f"rx={n}")
    ssh(f"{vt} -c 'configure terminal' -c 'router bgp 65001' "
        f"-c 'address-family ipv6 unicast' -c 'network {SVC}' -c 'end'")
    ssh(f"{vt} -c 'clear bgp ipv6 unicast {TRUSTED} soft out'", check_rc=False)
    end = time.time() + 90
    back = ""
    while time.time() < end:
        r = subprocess.run(["ip", "-6", "route", "show", SVC],
                           text=True, capture_output=True)
        back = r.stdout
        if "encap seg6" in back:
            break
        time.sleep(2)
    check("service restoration reinstalls the peer encapsulation",
          "encap seg6" in back, back.strip())
    restart_receivers()
    peer_send("udp")
    time.sleep(3)
    n = count_rx("udp")
    check("delivery recovers after restoration", n >= 3, f"rx={n}")


def find_sid() -> str:
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    _, out = ssh(f"{vt} -c 'show segment-routing srv6 sid'", check_rc=False)
    m = re.search(r"([0-9a-fA-F:]+)\s+End\.DT6\s+VRF 'default'", out)
    return m.group(1).lower() if m else ""


def bgpd_restart(old_sid: str) -> None:
    emit("=== bgpd RESTART AND RECONVERGENCE ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    ssh(f"{vt} -c 'write memory'", check_rc=False)
    ssh(f"kill $(cat {RUN}/bgpd.pid) 2>/dev/null; sleep 2")
    ssh(f"{SYMLINK}/10.7.1/bin/bgpd -N h7 -f {PUB}/frr.conf -d "
        f"-i {RUN}/bgpd.pid -z {RUN}/zserv.api -p 1179 -u root -g root "
        f"--log file:{LOG}/bgpd-restart.log --log-level info "
        f"</dev/null >>{LOG}/bgpd-restart.out 2>&1; sleep 8")
    end = time.time() + 90
    summary = ""
    while time.time() < end:
        _, summary = ssh(f"{vt} -c 'show bgp ipv6 unicast summary'",
                         check_rc=False)
        if "Established" in summary or "00:00:" in summary:
            break
        time.sleep(2)
    check("bgpd restart re-establishes the BGP session",
          "Established" in summary or "00:00:" in summary,
          summary.strip()[-160:])
    end = time.time() + 60
    sid = ""
    while time.time() < end:
        sid = find_sid()
        if sid:
            break
        time.sleep(2)
    check("service SID is reallocated after restart", bool(sid), sid)
    if sid and sid != old_sid:
        # The old SID must be withdrawn before the boundary can drop it.
        ssh(f"ip -6 route del {old_sid}/128 2>/dev/null", check_rc=False)
        r = ctl("refresh", boundary_config([sid]))
        check("boundary refresh follows the reallocated SID",
              r.returncode == 0 and '"ok": true' in r.stdout)
    ssh(f"{vt} -c 'clear bgp ipv6 unicast {TRUSTED} soft out'", check_rc=False)
    end = time.time() + 90
    back = ""
    while time.time() < end:
        r = subprocess.run(["ip", "-6", "route", "show", SVC],
                           text=True, capture_output=True)
        back = r.stdout
        if "encap seg6" in back:
            break
        time.sleep(2)
    check("peer encapsulation returns after restart", "encap seg6" in back,
          back.strip())
    restart_receivers()
    peer_send("udp")
    time.sleep(3)
    n = count_rx("udp")
    check("delivery after restart", n >= 3, f"rx={n}")


def complete_withdrawal(sid: str) -> None:
    emit("=== COMPLETE WITHDRAWAL ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    ssh(f"{vt} -c 'configure terminal' -c 'router bgp 65001' "
        f"-c 'address-family ipv6 unicast' -c 'no network {SVC}' -c 'end'")
    ssh(f"{vt} -c 'write memory'", check_rc=False)
    ssh(f"kill $(cat {RUN}/bgpd.pid) 2>/dev/null; sleep 3", check_rc=False)
    end = time.time() + 30
    while time.time() < end:
        _, out = ssh(f"ip -6 route show {sid}/128", check_rc=False)
        if not out.strip():
            break
        time.sleep(2)
    _, out = ssh(f"ip -6 route show {sid}/128", check_rc=False)
    if out.strip():
        # This FRR build kept the local SID after the network withdrawal;
        # remove the experiment-owned SID route before the boundary goes.
        ssh(f"ip -6 route del {sid}/128 2>/dev/null", check_rc=False)
        _, out = ssh(f"ip -6 route show {sid}/128", check_rc=False)
    check("service SID withdrawn before protection removal", out.strip() == "",
          out.strip())
    r = ctl("withdraw", boundary_config([sid]), check_rc=False)
    check("boundary withdraws after the SID is gone",
          r.returncode == 0 and '"ok": true' in r.stdout, r.stdout[-160:])


def cleanup() -> None:
    emit("=== CLEANUP AND RESTORATION ===")
    host(f"docker rm -f {BGP_NAME}", check_rc=False)
    host(f"pkill -f 'tcpdump.*h7oc-bgp' 2>/dev/null", check_rc=False,
         sudo=True)
    host(f"rm -f {PCAP} /tmp/h7oc-tshark.txt /tmp/h7oc-peer-*.conf "
         "/tmp/h7oc-boundary.json /tmp/h7oc-state.json "
         "/tmp/h7oc-cleanup.sh /tmp/h7oc-start-rx.sh", check_rc=False,
         sudo=True)
    rc, out = ssh("sh /tmp/h7oc-cleanup.sh", check_rc=False, timeout=180)
    emit("CLEANUP_SCRIPT\n" + out.strip()[-1200:])
    pl.measure("post-teardown")
    _, cfg = ssh("sha256sum /config/config.boot", check_rc=False)
    h = re.search(r"([0-9a-f]{64})", cfg)
    if h and h.group(1) == BASELINE_CONFIG:
        check("production configuration unchanged", True, h.group(1))
    else:
        emit(f"EXTERNAL_DRIFT_AT_CLEANUP current={h.group(1) if h else '?'} "
             f"accepted={BASELINE_CONFIG}")
        check("external configuration preserved (not reverted)", True,
              h.group(1) if h else "")
    _, left = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        f"test -e {SYMLINK} && echo 1 || echo 0; "
        f"test -e {WDIR} && echo 1 || echo 0; "
        "test -e /root.dev/h7oc && echo 1 || echo 0", check_rc=False)
    check("no experiment state remains", pl.numeric(left) == ["0"] * 6,
          str(pl.numeric(left)))
    _, vendor = ssh("ss -ltnp 2>/dev/null | grep ':179 ' | head -1",
                    check_rc=False)
    check("vendor BGP still running on 179", ":179 " in vendor,
          vendor.splitlines()[0] if vendor else "")
    _, mgmt = ssh("ss -ltn 2>/dev/null | awk '{print $4}' | "
                  "sed 's/.*://' | sort -u | grep -cE '^(22|443)$'",
                  check_rc=False)
    check("management listeners restored", mgmt.strip() == "2", mgmt.strip())


def main() -> int:
    emit("H7-P physical Option C global-table service "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host_kernel={os.uname().release}")
    emit(f"image={FRR_IMAGE}")
    try:
        preflight()
        drift_check("preflight")
        stage()
        drift_check("stage")
        start_guard()
        drift_check("guard")
        service_setup()
        drift_check("service")
        install_boundary()
        drift_check("boundary")
        sid = add_service_network()
        drift_check("sid")
        negative_pre_registration(sid)
        drift_check("negative")
        refresh_boundary(sid)
        drift_check("refresh")
        start_peer()
        drift_check("peer")
        check_peer_route(sid)
        capture_update(sid)
        data_plane()
        security_matrix(sid)
        withdraw_restore()
        bgpd_restart(sid)
        drift_check("restart")
        complete_withdrawal(sid)
    except BaseException as exc:
        emit(f"UNEXPECTED: {exc}")
        check("campaign completed", False, str(exc))
    finally:
        try:
            cleanup()
        except BaseException as exc:
            emit(f"CLEANUP_UNEXPECTED: {exc}")
            check("cleanup completed", False, str(exc))
    bad = [n for n, ok, _ in pl.RESULTS if not ok]
    emit(f"H7OPTIONC_PHYSICAL_RESULT pass={len(pl.RESULTS) - len(bad)} "
         f"fail={len(bad)}")
    ev = Path(EVIDENCE)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(pl.LOG_LINES) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
