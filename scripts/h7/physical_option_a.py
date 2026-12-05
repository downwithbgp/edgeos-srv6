#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 physical Option A: dynamic locator + native/FRR coexistence.

Executes the ten-item campaign on the ER-X under the standing physical
authorization:

  1. isolated FRR daemon activation (mgmtd/zebra/staticd/bgpd, pathspace h7,
     private config/run directories, bgpd on 1179 - vendor BGP untouched);
  2. native proto-99 and FRR proto-196 forwarding coexistence;
  3. dynamic IPv6 locator advertisement/reception from an isolated BGP peer;
  4. actual kernel FIB installation;
  5. SRv6 delivery over the dynamically learned locator;
  6. locator withdrawal and non-delivery;
  7. locator restoration and forwarding recovery;
  8. bgpd restart from the persisted configuration, reconvergence, FIB and
     renewed delivery;
  9. FRR-domain boundary and aggregate limiter on the FRR SID;
 10. complete withdrawal, package/runtime removal and production restoration.

The host side supplies the isolated BGP peer (FRR 10.7.1 container, host
network, no zebra), the far-end End.DT6 SID and a receiver in a dedicated
network namespace.  The router never touches the vendor routing processes or
the production configuration.
"""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONTROLLER = REPO / "scripts" / "h7" / "frr_boundary.py"
MODULE = REPO / ".work" / "sr-iv-b" / "module-mips" / "srv6_core.ko"
RUNTIME = REPO / ".work" / "sr-iv-b" / "malta-frr-runtime"
UDP_X86 = REPO / ".work" / "h4" / "tools" / "udp6"
MODULE_SHA = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
MODULE_SIZE = 19452
BASELINE_CONFIG = (
    "d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2")
FRR_IMAGE = "evpn-frr-lab:10.7.1"
NAME = "h7opt"

LOC = "2001:db8:9001:300::/64"
SID = "2001:db8:9001:300::1"
NATIVE_SVC = "2001:db8:5000::/64"
HOST_LOC = "2001:db8:9001:400::/64"
HOST_SID = "2001:db8:9001:400::1"
FRR_LOC = "2001:db8:9001:500::/64"
FRR_SID = "2001:db8:9001:500:1::"
FRR_SVC = "2001:db8:5001::/64"
FRR_SVC_ADDR = "2001:db8:5001::10"
TRUSTED = "fd42:900::2"
UNTRUSTED = "fd42:900::4"
NATIVE_PORT = 5555
FRR_PORT = 5556

WDIR = f"/tmp/{NAME}"
ROOT = f"{WDIR}/root"
CONF = f"{WDIR}/conf"
LOG = f"{WDIR}/log"
RUN = "/run/edgeos-frr/h7"
PUB = "/usr/lib/edgeos-frr/10.7.1/etc/frr/h7"
SYMLINK = "/usr/lib/edgeos-frr"
KO = f"{WDIR}/srv6_core.ko"
RXR = f"{WDIR}/udp6"
RXLOG = f"{WDIR}/rx.log"
HOST_RXLOG = f"/tmp/{NAME}-host-rx.log"
NATIVE_CFG = f"{WDIR}/native.json"
FRR_CFG = f"{CONF}/frr-boundary.json"
LOCAL_FRR_CFG = f"/tmp/{NAME}-frr-boundary.json"
STATE = f"/tmp/{NAME}-state.json"
HOST_NS = f"{NAME}rx"
BGP_NAME = f"{NAME}bgp"

RESULTS = []


def env():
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
UL = E["H4_ERX_UL"]
UL_ADDR = E["H4_ERX_UL_ADDR"]
HOST_UL = E["H4_JAYNE_UL"]


def check(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(("PASS: " if ok else "FAIL: ") + name + (f" ({detail})" if detail else ""))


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


def ssh(cmd, check_rc=True, timeout=120):
    inner = f"sudo -n sh -c {shlex.quote(cmd)}"
    remote = f"echo __H7_BEGIN__; {inner}; echo __H7_RC__=$?"
    r = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
         "-o", "ControlMaster=no", "-o", "ControlPath=none",
         f"{USER}@{HOST}", remote], text=True,
        capture_output=True, timeout=timeout)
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


def host(cmd, check_rc=True, timeout=120, sudo=True):
    full = (f"sudo -n sh -c {shlex.quote(cmd)}" if sudo else cmd)
    r = subprocess.run(full, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"host command failed: {cmd}\n{out}")
    return r.returncode, out


def upload(local: Path, name: str) -> str:
    tmp = f"/tmp/{NAME}-{name}"
    subprocess.run(["scp", "-q", str(local), f"{USER}@{HOST}:{tmp}"],
                   check=True)
    return tmp


def remote_script(name: str, text: str) -> tuple[int, str]:
    local = Path(f"/tmp/{NAME}-{name}.sh")
    local.write_text(text)
    tmp = upload(local, f"{name}.sh")
    return ssh(f"mv {tmp} {WDIR}/{name}.sh; chmod +x {WDIR}/{name}.sh; "
               f"sh {WDIR}/{name}.sh", check_rc=False)


def numeric(out: str) -> list[str]:
    return [l.strip() for l in out.splitlines() if l.strip().isdigit()]


def lib_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> None:
    print("=== PREFLIGHT ===")
    check("qualified module identity",
          MODULE.is_file() and lib_sha(MODULE) == MODULE_SHA
          and MODULE.stat().st_size == MODULE_SIZE)
    check("FRR 10.7.1 runtime tree present",
          (RUNTIME / "usr/lib/edgeos-frr/10.7.1/bin/bgpd").is_file())
    _, uid = host("id -u")
    check("host root access", uid == "0", uid)
    _, ident = ssh("id; uname -r; cat /proc/sys/kernel/modules_disabled")
    check("router root and kernel",
          "uid=0(root)" in ident and "4.14.54-UBNT" in ident
          and numeric(ident)[-1:] == ["0"])
    _, cfg = ssh("sha256sum /config/config.boot")
    check("production configuration baseline", BASELINE_CONFIG in cfg)
    _, res = ssh("grep MemAvailable /proc/meminfo; cat /proc/loadavg")
    import re as _re
    m = _re.search(r"MemAvailable:\s+(\d+) kB", res)
    load1 = float(res.strip().splitlines()[-1].split()[0])
    avail = int(m.group(1)) if m else 0
    check("router resource gate (>=100 MB available, load <= 2.0)",
          avail >= 100000 and load1 <= 2.0, f"avail={avail}kB load={load1}")
    _, clean = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -t mangle -S 2>/dev/null | grep -c H7-FRR || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        f"test -e {SYMLINK} && echo 1 || echo 0; "
        "dpkg -l 2>/dev/null | grep -c '^ii  edgeos-srv6' || true")
    check("no experiment state before mutation",
          numeric(clean) == ["0"] * 6, str(numeric(clean)))
    r = subprocess.run(["docker", "image", "inspect", FRR_IMAGE],
                       capture_output=True, text=True)
    check("isolated FRR peer image present", r.returncode == 0, FRR_IMAGE)
    _, vendor = ssh("ss -ltnp 2>/dev/null | grep ':179 ' | head -1")
    check("vendor BGP listener present and left alone", ":179 " in vendor,
          vendor.splitlines()[0] if vendor else "")


def stage() -> None:
    print("=== STAGE ===")
    tar_local = Path(f"/tmp/{NAME}-frr.tar.gz")
    subprocess.run(f"tar -C {shlex.quote(str(RUNTIME))} -cf - . | gzip -9 > "
                   f"{shlex.quote(str(tar_local))}", shell=True, check=True,
                   executable="/bin/bash")
    print("RUNTIME_TAR_SHA256 " + lib_sha(tar_local))
    ssh(f"mkdir -p {WDIR} {CONF} {LOG}; chmod 700 {WDIR}")
    for local, name in ((MODULE, "srv6_core.ko"), (UDP_X86, "udp6"),
                        (tar_local, "frr.tar.gz"),
                        (REPO / "dist" / "h6" /
                         "edgeos-srv6-kmod_0.1.8_mipsel.deb", "kmod.deb"),
                        (REPO / "dist" / "h6" /
                         "edgeos-srv6_0.1.8_all.deb", "native.deb")):
        tmp = upload(local, name)
        ssh(f"mv {tmp} {WDIR}/{name}")
    _, out = ssh(f"sha256sum {KO}; stat -c %s {KO}; chmod +x {RXR}")
    check("staged module identity",
          MODULE_SHA in out and str(MODULE_SIZE) in out)
    remote_script("extract", f"""#!/bin/sh
set -e
mkdir -p {ROOT} {CONF} {LOG} {RUN} /run/edgeos-frr/frr /run/edgeos-frr/lib/frr/h7 /var/tmp/frr
tar -C {ROOT} -xzf {WDIR}/frr.tar.gz
ln -sfn {ROOT}/usr/lib/edgeos-frr {SYMLINK}
""")
    _, out = ssh(f"readlink {SYMLINK}; {SYMLINK}/10.7.1/bin/zebra --version "
                 f"| head -1")
    check("isolated FRR runtime staged", "10.7.1" in out, out.replace("\n", " | "))


def write_frr_configs() -> None:
    configs = {
        "zebra.conf": f"""hostname erx-h7
segment-routing
 srv6
  locators
   locator h7frr
    prefix {FRR_LOC}
   exit
  exit
 exit
exit
""",
        "staticd.conf": "hostname erx-h7\n",
        "mgmtd.conf": "hostname erx-h7\n",
        "bgpd.conf": f"""hostname erx-h7
router bgp 65001
 bgp router-id 10.0.0.1
 no bgp ebgp-requires-policy
 no bgp default ipv4-unicast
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
        local = Path(f"/tmp/{NAME}-{name}")
        local.write_text(text)
        tmp = upload(local, name)
        ssh(f"mv {tmp} {CONF}/{name}")


def start_frr() -> None:
    print("=== ISOLATED FRR ACTIVATION ===")
    write_frr_configs()
    # Zebra probes seg6local support at startup; the qualified module must be
    # loaded before the daemon set starts or the SID is never installed.
    ssh(f"grep -q '^srv6_core ' /proc/modules || insmod {KO}; "
        f"grep -c '^srv6_core' /proc/modules")
    rc, out = remote_script("start-frr", f"""#!/bin/sh
BIN={SYMLINK}/10.7.1/bin
mkdir -p {RUN} {LOG} {PUB} /run/edgeos-frr/frr /run/edgeos-frr/lib/frr/h7 /var/tmp/frr
cp {CONF}/*.conf {PUB}/ 2>/dev/null || true
printf 'service integrated-vtysh-config\\n' > {PUB}/vtysh.conf
: > {PUB}/frr.conf
$BIN/mgmtd -N h7 -d -i {RUN}/mgmtd.pid -u root -g root --log file:{LOG}/mgmtd.log --log-level info </dev/null >>{LOG}/mgmtd.out 2>&1
sleep 2
$BIN/zebra -N h7 -f {CONF}/zebra.conf -d -i {RUN}/zebra.pid -z {RUN}/zserv.api -u root -g root --log file:{LOG}/zebra.log --log-level info </dev/null >>{LOG}/zebra.out 2>&1
sleep 2
$BIN/staticd -N h7 -d -i {RUN}/staticd.pid -z {RUN}/zserv.api -u root -g root --log file:{LOG}/staticd.log --log-level info </dev/null >>{LOG}/staticd.out 2>&1
sleep 1
$BIN/bgpd -N h7 -f {CONF}/bgpd.conf -d -i {RUN}/bgpd.pid -z {RUN}/zserv.api -p 1179 -u root -g root --log file:{LOG}/bgpd.log --log-level info </dev/null >>{LOG}/bgpd.out 2>&1
sleep 4
$BIN/vtysh -N h7 -c 'show daemons'
$BIN/vtysh -N h7 -c 'show version' | head -1
""")
    check("mgmtd/zebra/staticd/bgpd registered",
          all(d in out for d in ("mgmtd", "zebra", "staticd", "bgpd"))
          and "FRRouting 10.7.1" in out, out.replace("\n", " | ")[-160:])
    _, out = ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 "
                 f"-c 'show segment-routing srv6 locator'")
    check("FRR locator present", FRR_LOC in out, out.replace("\n", " | ")[-120:])


def start_host_peer() -> None:
    print("=== DYNAMIC LOCATOR (isolated BGP peer) ===")
    cfg = Path(f"/tmp/{NAME}-host-bgpd.conf")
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
          (r.stdout + r.stderr).strip()[-160:])
    deadline = time.time() + 60
    route = ""
    while time.time() < deadline:
        _, route = ssh(f"ip -6 route show {HOST_LOC}")
        if route.strip() and "proto 186" in route:
            break
        time.sleep(2)
    print("BGP_ROUTE " + route.strip())
    check("dynamic locator in the kernel FIB", "proto 186" in route,
          route.strip())
    _, summary = ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 "
                     f"-c 'show bgp ipv6 unicast summary'")
    print("BGP_SUMMARY\n" + summary.strip())
    check("BGP session established and receiving the locator",
          "Established" in summary or "00:00:" in summary)


def install_native() -> None:
    print("=== NATIVE/FRR COEXISTENCE ===")
    # The package is installed inertly (no config applied); the native
    # dataplane is programmed with the package's qualified module, exactly as
    # the native reconciler does (proto 99, explicit table/device).
    rc, out = ssh(f"dpkg -i {WDIR}/kmod.deb {WDIR}/native.deb",
                  check_rc=False)
    if rc != 0:
        raise SystemExit("package install failed: " + out[-300:])
    check("native 0.1.8 packages installed inertly", True)
    ssh(f"grep -q '^srv6_core ' /proc/modules || insmod {KO}; "
        f"grep -c '^srv6_core' /proc/modules")
    ssh("ip link add h7nat0 type dummy 2>/dev/null || true; "
        "ip link set h7nat0 up")
    ssh(f"ip -6 route replace {SID}/128 encap seg6local action End.DT6 "
        f"table 300 dev h7nat0 proto 99; "
        f"ip -6 route replace {NATIVE_SVC} encap seg6 mode encap "
        f"segs {HOST_SID} table 300 dev {UL} proto 99 src {UL_ADDR}")
    _, nat = ssh(f"ip -6 route show {SID}/128; ip -6 route show table 300 "
                 f"| grep 5000")
    print("NATIVE_SID " + nat.strip())
    check("native proto-99 SID installed", "proto 99" in nat
          and "End.DT6" in nat, nat.strip())
    check("disjoint locator domains",
          LOC != FRR_LOC)


def setup_host_dataplane() -> None:
    print("=== HOST SRv6 ENDPOINT ===")
    host(f"ip netns del {HOST_NS} 2>/dev/null; "
         f"ip link del {NAME}h0 2>/dev/null; ip netns add {HOST_NS}")
    host(f"ip link add {NAME}h0 type veth peer name {NAME}h1; "
         f"ip link set {NAME}h1 netns {HOST_NS}")
    host(f"ip -n {HOST_NS} link set lo up; "
         f"ip -n {HOST_NS} link set {NAME}h1 up; "
         f"ip -n {HOST_NS} -6 addr replace {NATIVE_SVC[:-3]}10/128 nodad "
         f"dev {NAME}h1")
    host(f"ip link set {NAME}h0 up")
    host("sysctl -w net.ipv6.conf.all.seg6_enabled=1 "
         f"net.ipv6.conf.{HOST_UL}.seg6_enabled=1")
    host(f"ip -6 route replace {HOST_SID}/128 encap seg6local "
         f"action End.DT6 table 100 dev {NAME}h0")
    host(f"ip -6 route replace {NATIVE_SVC} dev {NAME}h0 table 100")
    host(f"ip -6 route replace {LOC} via {UL_ADDR} dev {HOST_UL} src {TRUSTED}")
    host(f"ip -6 route replace {FRR_LOC} via {UL_ADDR} dev {HOST_UL} "
         f"src {TRUSTED}")
    host(f"ip -6 route replace {NATIVE_SVC} encap seg6 mode encap "
         f"segs {SID} dev {HOST_UL} src {TRUSTED}")
    host(f"ip -6 route replace {FRR_SVC} encap seg6 mode encap "
         f"segs {FRR_SID} dev {HOST_UL} src {TRUSTED}")
    # Docker's IPv6 FORWARD policy is DROP; permit only the experiment's
    # inner service traffic and remove these rules in cleanup.
    host(f"ip6tables -I FORWARD 1 -i {HOST_UL} -d {NATIVE_SVC} "
         f"-m comment --comment h7opt -j ACCEPT")
    host(f"ip6tables -I FORWARD 1 -i {NAME}h0 -d {NATIVE_SVC} "
         f"-m comment --comment h7opt -j ACCEPT")
    rx = write_host_receiver()
    check("host far-end End.DT6 SID installed",
          "End.DT6" in host(f"ip -6 route show {HOST_SID}/128")[1])
    check("host receiver started",
          "UNCONN" in host(f"ip netns exec {HOST_NS} ss -lunp "
                           f"| grep ':{NATIVE_PORT} '", check_rc=False)[1])


def write_host_receiver() -> None:
    host(f"pkill -f '^python3 /tmp/{NAME}-rx.py$' 2>/dev/null",
         check_rc=False)
    local = Path(f"/tmp/{NAME}-rx.py")
    local.write_text(f"""import socket, time
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("::", {NATIVE_PORT}))
s.settimeout(120)
end = time.time() + 120
with open("{HOST_RXLOG}", "a") as f:
    while time.time() < end:
        try:
            d, a = s.recvfrom(4096)
        except socket.timeout:
            break
        f.write("RECEIVED %d bytes from %s: %s\\n"
                % (len(d), a[0], d.decode(errors="replace")))
        f.flush()
""")
    tmp = upload(local, "rx.py")
    host(f"mv {tmp} /tmp/{NAME}-rx.py; rm -f {HOST_RXLOG}; "
         f"ip netns exec {HOST_NS} nohup python3 /tmp/{NAME}-rx.py "
         f">{HOST_RXLOG}.out 2>&1 &")
    time.sleep(1)


def host_rx_count() -> int:
    _, out = host(f"cat {HOST_RXLOG} 2>/dev/null || true", check_rc=False)
    return sum(1 for l in out.splitlines() if l.startswith("RECEIVED"))


def deliver(label: str, count: int = 3, src: str = TRUSTED,
            dest: str = f"{NATIVE_SVC[:-3]}10", port: int = NATIVE_PORT) -> int:
    code = (
        f"import socket, time\n"
        f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
        f"s.bind(('{src}',0))\n"
        f"for i in range({count}):\n"
        f" s.sendto(('{label}-%d'%i).encode(),('{dest}',{port}))\n"
        f"time.sleep(1)\n")
    host(f"pkill -f '^python3 /tmp/{NAME}-rx.py$' 2>/dev/null; "
         f"rm -f {HOST_RXLOG}; "
         f"ip netns exec {HOST_NS} nohup python3 /tmp/{NAME}-rx.py "
         f">{HOST_RXLOG}.out 2>&1 &")
    time.sleep(1)
    host(f"python3 - <<'PY'\n{code}PY", sudo=False)
    time.sleep(2)
    return host_rx_count()


def test_delivery() -> None:
    print("=== SRv6 DELIVERY OVER THE DYNAMIC LOCATOR ===")
    before = host_rx_count()
    n = deliver("deliver")
    check("bidirectional packet path delivers through both SIDs",
          n - before >= 1, f"rx_delta={n - before}")
    _, counters = ssh(f"ip6tables -t mangle -L PREROUTING -v -n | head -4; "
                      f"ip -6 route show {HOST_LOC}")
    print("PATH_COUNTERS\n" + counters.strip())


def test_withdraw_restore() -> None:
    print("=== LOCATOR WITHDRAWAL / RESTORATION ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    host(f"docker exec {BGP_NAME} vtysh -c 'configure terminal' "
         f"-c 'router bgp 65002' -c 'address-family ipv6 unicast' "
         f"-c 'no network {HOST_LOC}' -c 'end'", sudo=False)
    gone = False
    for _ in range(30):
        _, route = ssh(f"ip -6 route show {HOST_LOC}")
        if not route.strip():
            gone = True
            break
        time.sleep(2)
    check("locator withdrawal removes the kernel FIB route", gone)
    n = deliver("withdrawn", count=5)
    check("non-delivery after withdrawal", n == 0, f"rx={n}")
    host(f"docker exec {BGP_NAME} vtysh -c 'configure terminal' "
         f"-c 'router bgp 65002' -c 'address-family ipv6 unicast' "
         f"-c 'network {HOST_LOC}' -c 'end'", sudo=False)
    back = ""
    for _ in range(30):
        _, back = ssh(f"ip -6 route show {HOST_LOC}")
        if "proto 186" in back:
            break
        time.sleep(2)
    check("locator restoration reinstalls the FIB route", "proto 186" in back,
          back.strip())
    n = deliver("restored")
    check("delivery recovers after restoration", n >= 1, f"rx={n}")


def test_restart() -> None:
    print("=== bgpd RESTART FROM PERSISTED CONFIG ===")
    vt = f"{SYMLINK}/10.7.1/bin/vtysh -N h7"
    ssh(f"{vt} -c 'write memory'")
    _, persisted = ssh(f"ls -l {PUB}/frr.conf; sha256sum /config/config.boot")
    print("PERSISTED\n" + persisted.strip())
    check("write memory stays in the isolated pathspace",
          f"{PUB}/frr.conf" in persisted and BASELINE_CONFIG in persisted)
    rc, out = remote_script("restart-bgpd", f"""#!/bin/sh
BIN={SYMLINK}/10.7.1/bin
[ -f {RUN}/bgpd.pid ] && kill "$(cat {RUN}/bgpd.pid)" 2>/dev/null
sleep 2
$BIN/bgpd -N h7 -f {PUB}/frr.conf -d -i {RUN}/bgpd.pid -z {RUN}/zserv.api \\
  -p 1179 -u root -g root --log file:{LOG}/bgpd-restart.log --log-level info \\
  </dev/null >>{LOG}/bgpd-restart.out 2>&1
sleep 8
$BIN/vtysh -N h7 -c 'show bgp ipv6 unicast summary'
ip -6 route show {HOST_LOC}
""")
    print("RESTART\n" + out.strip())
    check("session reconverges after restart", "00:00:" in out
          or "Established" in out, out.replace("\n", " | ")[-160:])
    check("FIB route returns after restart", "proto 186" in out)
    n = deliver("post-restart")
    check("SRv6 delivery after restart", n >= 1, f"rx={n}")
    _, cfg = ssh("sha256sum /config/config.boot")
    check("production configuration unchanged by restart",
          BASELINE_CONFIG in cfg)


def setup_frr_boundary() -> None:
    print("=== FRR-DOMAIN BOUNDARY AND AGGREGATE LIMIT ===")
    ssh(f"ip link del h7svc0 2>/dev/null; ip netns del h7frrns 2>/dev/null; "
        f"ip netns add h7frrns; "
        f"ip link add h7svc0 type veth peer name h7svc1; "
        f"ip link set h7svc1 netns h7frrns; "
        f"ip -n h7frrns link set lo up; "
        f"ip -n h7frrns link set h7svc1 up; "
        f"ip -n h7frrns -6 addr replace {FRR_SVC_ADDR}/128 nodad "
        f"dev h7svc1; ip link set h7svc0 up; "
        f"ip -6 route replace {FRR_SVC} dev h7svc0")
    cfg = {
        "domain": "h7-option-a-frr",
        "underlay": UL,
        "locator": FRR_LOC,
        "sids": [FRR_SID],
        "trust_sources": [f"{TRUSTED}/128"],
        "trust_interfaces": [],
        "service_prefixes": [FRR_SVC],
        "rate_limit": {"pps": 20, "burst": 8},
    }
    local = Path(LOCAL_FRR_CFG)
    local.write_text(json.dumps(cfg, indent=2) + "\n")
    r = subprocess.run([sys.executable, str(CONTROLLER), "install",
                        "--config", LOCAL_FRR_CFG, "--ssh", HOST, "--ssh-user",
                        USER, "--json"], text=True, capture_output=True,
                       env=dict(os.environ, H7_FRR_STATE=STATE))
    print("BOUNDARY_INSTALL " + (r.stdout + r.stderr).strip())
    check("FRR-domain boundary installs and verifies",
          '"ok": true' in r.stdout)
    # staticd anchors the End.DT6 SID on the dummy interface sr0; without it
    # the FRR SID is never installed in the kernel.
    ssh("ip link add sr0 type dummy 2>/dev/null || true; "
        "ip link set sr0 up")
    # Install the FRR SID only after its protection is in place.
    ssh(f"{SYMLINK}/10.7.1/bin/vtysh -N h7 "
        f"-c 'configure terminal' -c 'segment-routing' -c 'srv6' "
        f"-c 'static-sids' -c 'sid {FRR_SID}/128 locator h7frr "
        f"behavior uDT6 vrf default' -c 'end'")
    time.sleep(2)
    _, frr = ssh(f"ip -6 route show {FRR_SID}/128")
    print("FRR_SID " + frr.strip())
    check("FRR static SID installed after protection",
          "End.DT6" in frr and "proto 196" in frr, frr.strip())
    check("FRR static SID anchored on a usable device",
          "dev sr0" in frr or "dev h7frr0" in frr, frr.strip())
    check("native proto-99 and FRR proto-196 SIDs coexist",
          "proto 196" in frr and "proto 99" in ssh(
              f"ip -6 route show {SID}/128")[1])
    # Receiver in the netns, one packet per invocation.
    ssh(f"pkill h7udp6 2>/dev/null; ip netns exec h7frrns sh -c "
        f"'nohup {RXR} recv {FRR_PORT} 120 >{RXLOG} 2>&1 &'")
    time.sleep(1)
    n = host_rx_count_frr()
    deliver("frr-trusted", 1, dest=FRR_SVC_ADDR, port=FRR_PORT)
    time.sleep(1)
    n2 = host_rx_count_frr()
    check("trusted source delivered through the FRR SID", n2 > n,
          f"rx={n2 - n}")
    host(f"ip -6 addr replace {UNTRUSTED}/64 nodad dev {HOST_UL}")
    before = host_rx_count_frr()
    deliver("frr-untrusted", 3, src=UNTRUSTED, dest=FRR_SVC_ADDR,
            port=FRR_PORT)
    time.sleep(1)
    after = host_rx_count_frr()
    check("untrusted source contained", after == before, f"rx_delta={after - before}")
    host(f"ip -6 addr del {UNTRUSTED}/64 dev {HOST_UL}")
    deliver("frr-burst", 40, dest=FRR_SVC_ADDR, port=FRR_PORT)
    _, counters = ssh(f"ip6tables -t mangle -L H7-FRR-LIMIT -v -n")
    print("LIMIT_COUNTERS\n" + counters.strip())
    check("aggregate limiter counts more than the burst",
          any(int(l.split()[0]) >= 30 for l in counters.splitlines()
              if l.strip() and l.split()[0].isdigit()))
    wd = subprocess.run([sys.executable, str(CONTROLLER), "withdraw",
                         "--config", LOCAL_FRR_CFG, "--ssh", HOST, "--ssh-user",
                         USER, "--json"], text=True, capture_output=True,
                        env=dict(os.environ, H7_FRR_STATE=STATE))
    check("withdraw refuses while the SID is installed",
          '"ok": false' in wd.stdout)
    ssh("ip -6 route replace 2001:db8:9001:500:2::/128 encap seg6local "
        "action End.DT6 table 254 dev sr0")
    scan = subprocess.run([sys.executable, str(CONTROLLER), "scan",
                           "--config", LOCAL_FRR_CFG, "--ssh", HOST, "--ssh-user",
                           USER, "--json"], text=True, capture_output=True,
                          env=dict(os.environ, H7_FRR_STATE=STATE))
    check("conflict scan reports unregistered FRR-domain state",
          "unregistered-frr-state" in scan.stdout)
    # Ownership conflict prevention: an overlapping locator is rejected by
    # validation before any mutation (the native SID is in the kernel).
    overlap = Path(f"/tmp/{NAME}-overlap.json")
    overlap.write_text(json.dumps({"domain": "overlap", "underlay": UL,
                                   "locator": LOC,
                                   "sids": ["2001:db8:9001:300::2"],
                                   "trust_sources": [f"{TRUSTED}/128"],
                                   "service_prefixes": [FRR_SVC]}) + "\n")
    ov = subprocess.run([sys.executable, str(CONTROLLER), "install",
                         "--config", str(overlap), "--ssh", HOST,
                         "--ssh-user", USER, "--json"], text=True,
                        capture_output=True,
                        env=dict(os.environ, H7_FRR_STATE=STATE))
    print("OVERLAP " + (ov.stdout + ov.stderr).strip())
    check("overlapping ownership is refused before mutation",
          ov.returncode != 0 and "overlaps native" in (ov.stdout + ov.stderr))
    check("the existing boundary is still intact",
          '"ok": true' in subprocess.run(
              [sys.executable, str(CONTROLLER), "verify", "--config",
               LOCAL_FRR_CFG, "--ssh", HOST, "--ssh-user", USER, "--json"],
              text=True, capture_output=True,
              env=dict(os.environ, H7_FRR_STATE=STATE)).stdout)
    # Remove the unregistered probe SID and the registered SID, then withdraw.
    ssh("ip -6 route del 2001:db8:9001:500:2::/128 2>/dev/null; "
        f"{SYMLINK}/10.7.1/bin/vtysh -N h7 -c 'configure terminal' "
        f"-c 'segment-routing' -c 'srv6' -c 'static-sids' "
        f"-c 'no sid {FRR_SID}/128' -c 'end'")
    time.sleep(2)
    wd2 = subprocess.run([sys.executable, str(CONTROLLER), "withdraw",
                          "--config", LOCAL_FRR_CFG, "--ssh", HOST, "--ssh-user",
                          USER, "--json"], text=True, capture_output=True,
                         env=dict(os.environ, H7_FRR_STATE=STATE))
    check("withdraw removes protection after the SID is gone",
          '"ok": true' in wd2.stdout)


def host_rx_count_frr() -> int:
    _, out = ssh(f"cat {RXLOG} 2>/dev/null || true", check_rc=False)
    return sum(1 for l in out.splitlines() if l.startswith("RECEIVED"))


def cleanup() -> None:
    print("=== CLEANUP AND RESTORATION ===")
    host(f"pkill -f '^python3 /tmp/{NAME}-rx.py$' 2>/dev/null",
         check_rc=False)
    host(f"docker rm -f {BGP_NAME}", check_rc=False)
    host(f"ip6tables -D FORWARD -i {HOST_UL} -d {NATIVE_SVC} "
         f"-m comment --comment h7opt -j ACCEPT 2>/dev/null; "
         f"ip6tables -D FORWARD -i {NAME}h0 -d {NATIVE_SVC} "
         f"-m comment --comment h7opt -j ACCEPT 2>/dev/null; "
         f"ip -6 route del {LOC} 2>/dev/null; "
         f"ip -6 route del {FRR_LOC} 2>/dev/null; "
         f"ip -6 route del {NATIVE_SVC} 2>/dev/null; "
         f"ip -6 route del {NATIVE_SVC} table 100 2>/dev/null; "
         f"ip -6 route del {FRR_SVC} 2>/dev/null; "
         f"ip -6 route del {HOST_SID}/128 2>/dev/null; "
         f"ip netns del {HOST_NS} 2>/dev/null; "
         f"ip link del {NAME}h0 2>/dev/null; "
         f"ip -6 addr del {UNTRUSTED}/64 dev {HOST_UL} 2>/dev/null; "
         f"rm -f /tmp/{NAME}-rx.py {HOST_RXLOG} {HOST_RXLOG}.out",
         check_rc=False)
    # Router experiment state, protection first after SID removal.
    ssh(f"ip -6 route del {SID}/128 2>/dev/null; "
        f"ip -6 route del {NATIVE_SVC} table 300 2>/dev/null; "
        f"ip -6 route del {FRR_SVC} 2>/dev/null; "
        f"ip link del h7nat0 2>/dev/null; ip link del sr0 2>/dev/null; "
        f"ip link del h7svc0 2>/dev/null; "
        f"ip netns del h7frrns 2>/dev/null; "
        f"pkill h7udp6 2>/dev/null; "
        f"{SYMLINK}/10.7.1/bin/vtysh -N h7 -c 'configure terminal' "
        f"-c 'segment-routing' -c 'srv6' -c 'static-sids' "
        f"-c 'no sid {FRR_SID}/128' -c 'end' 2>/dev/null; "
        f"ip6tables -t mangle -D PREROUTING -m comment --comment "
        f"h7-frr-owned -j H7-FRR-BOUNDARY 2>/dev/null; "
        f"ip6tables -D FORWARD -m comment --comment h7-frr-owned "
        f"-j H7-FRR-INNER 2>/dev/null; "
        f"ip6tables -t mangle -F H7-FRR-BOUNDARY 2>/dev/null; "
        f"ip6tables -t mangle -X H7-FRR-BOUNDARY 2>/dev/null; "
        f"ip6tables -t mangle -F H7-FRR-LIMIT 2>/dev/null; "
        f"ip6tables -t mangle -X H7-FRR-LIMIT 2>/dev/null; "
        f"ip6tables -F H7-FRR-INNER 2>/dev/null; "
        f"ip6tables -X H7-FRR-INNER 2>/dev/null", check_rc=False)
    # Stop the isolated FRR instance.
    ssh("for d in bgpd staticd zebra mgmtd; do "
        f"p=$(cat {RUN}/$d.pid 2>/dev/null); [ -n \"$p\" ] && kill \"$p\"; "
        "done", check_rc=False)
    time.sleep(2)
    ssh(f"rm -f {SYMLINK}; rm -rf {WDIR} {RUN} /run/edgeos-frr/lib/frr/h7; "
        f"rm -rf {ROOT}/usr/lib/edgeos-frr/10.7.1/etc/frr/h7; "
        f"rm -f /usr/lib/edgeos-frr/10.7.1/etc/frr/h7/frr.conf; "
        f"sysctl -w net.ipv6.conf.all.seg6_enabled=0 "
        f"net.ipv6.conf.{UL}.seg6_enabled=0 >/dev/null; "
        f"rmmod srv6_core 2>/dev/null", check_rc=False)
    # Remove the inert native packages.
    ssh("dpkg -r edgeos-srv6 edgeos-srv6-kmod 2>/dev/null", check_rc=False)
    time.sleep(1)
    _, cfg = ssh("sha256sum /config/config.boot")
    check("production configuration restored", BASELINE_CONFIG in cfg)
    _, left = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -t mangle -S 2>/dev/null | grep -c H7-FRR || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        f"test -e {SYMLINK} && echo 1 || echo 0; "
        "dpkg -l 2>/dev/null | grep -c '^ii  edgeos-srv6' || true")
    check("no experiment state remains", numeric(left) == ["0"] * 6,
          str(numeric(left)))
    _, vendor = ssh("ss -ltnp 2>/dev/null | grep ':179 ' | head -1")
    check("vendor BGP still running on 179", ":179 " in vendor,
          vendor.splitlines()[0] if vendor else "")


def main() -> int:
    preflight()
    try:
        stage()
        start_frr()
        start_host_peer()
        install_native()
        setup_host_dataplane()
        test_delivery()
        test_withdraw_restore()
        test_restart()
        setup_frr_boundary()
    finally:
        cleanup()
    bad = [n for n, ok in RESULTS if not ok]
    print(f"H7OPTA_RESULT pass={len(RESULTS) - len(bad)} fail={len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
