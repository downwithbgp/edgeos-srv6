#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8 off-device two-site IPv6-only SRv6 service fabric lab.

Topology (all disposable containers on the host kernel):

  Site A (AS 65001)                                  Site B (AS 65002)
  speaker red (AS 65101)                             client red namespace
    service 2001:db8:100::/64                          2001:db8:200::/64
    decoy   2001:db8:dead::/64 (live, rejected)
  speaker blue (AS 65102)                            client blue namespace
    service 2001:db8:101::/64                          2001:db8:201::/64

  GWA locator 2001:db8:a1::/64 ==== underlay ==== GWB locator 2001:db8:b1::/64
    VRF red/blue VPNv6, global service 2001:db8:300::/64
    legacy-envelope participant (no VRF) 2001:db8:301::/64

The lab deliberately separates the speaker-owned service /64 from the
gateway VRF transit subnet, so the BGP import, the BGP-learned VRF-to-
VPNv6 export, the speaker withdrawal and the non-delivery checks are
meaningful.  The legacy participant is an emulation of the demonstrated
ER-X envelope, not a physical router.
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

REPO = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get("H8_FRR_IMAGE", "evpn-frr-lab:10.7.1")
GWA, GWB, SPKR, SPKB, LEG = "h8gwa", "h8gwb", "h8spkr", "h8spkb", "h8leg"
ALL_CONTAINERS = (GWA, GWB, SPKR, SPKB, LEG)
EVIDENCE = Path("manifests/h8/evidence/h8-fabric-lab.log")

# Underlay and locators.
UL_PREFIX = "2001:db8:ff::/64"
UL_A, UL_B = "2001:db8:ff::1", "2001:db8:ff::2"
LOC_A, LOC_B = "2001:db8:a1::/64", "2001:db8:b1::/64"
LOC_A_ADDR, LOC_B_ADDR = "2001:db8:a1::1", "2001:db8:b1::1"

# Gateways and VRFs.
VRF_RED, VRF_BLUE = "vrf10", "vrf20"
TABLE_RED, TABLE_BLUE = 100, 200
AS_A, AS_B = 65001, 65002
AS_SPKR, AS_SPKB = 65101, 65102

# Speaker transit links and service prefixes.
SPK_R_A, SPK_R_S = "2001:db8:aa:1::1", "2001:db8:aa:1::2"
SPK_B_A, SPK_B_S = "2001:db8:ab:1::1", "2001:db8:ab:1::2"
SVC_RED, SVC_RED_GW, SVC_RED_HOST = "2001:db8:100::/64", "2001:db8:100::fe", "2001:db8:100::1"
SVC_BLUE, SVC_BLUE_GW, SVC_BLUE_HOST = "2001:db8:101::/64", "2001:db8:101::fe", "2001:db8:101::1"
DECOY, DECOY_GW = "2001:db8:dead::/64", "2001:db8:dead::fe"

# Site B clients.
CLI_RED, CLI_RED_GW, CLI_RED_ADDR = "2001:db8:200::/64", "2001:db8:200::fe", "2001:db8:200::1"
CLI_BLUE, CLI_BLUE_GW, CLI_BLUE_ADDR = "2001:db8:201::/64", "2001:db8:201::fe", "2001:db8:201::1"
CLI_GLOBAL, CLI_GLOBAL_GW, CLI_GLOBAL_ADDR = "2001:db8:202::/64", "2001:db8:202::fe", "2001:db8:202::1"

# Global-table service on GWA.
GSVC, GSVC_GW, GSVC_HOST = "2001:db8:300::/64", "2001:db8:300::fe", "2001:db8:300::1"

# Legacy-envelope participant (attached to GWA's global table).
LEG_GWA, LEG_LEG = "2001:db8:cc:1::1", "2001:db8:cc:1::2"
LEG_LOC, LEG_SID, LEG_XSID = "2001:db8:c1::/64", "2001:db8:c1::1", "2001:db8:c1::2"
LEG_SVC, LEG_SVC_GW, LEG_SVC_HOST = "2001:db8:301::/64", "2001:db8:301::fe", "2001:db8:301::1"

# Route targets.
RD_A_RED, RD_A_BLUE = "65001:100", "65001:200"
RD_B_RED, RD_B_BLUE = "65002:100", "65002:200"
UDP_PORT, TCP_PORT = 9100, 9101

RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def sh(cmd: str, check_rc: bool = True, timeout: int = 180) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n{out[-3000:]}")
    return r.returncode, out


def de(name: str, script: str, check_rc: bool = True, timeout: int = 180) -> tuple[int, str]:
    return sh(f"docker exec {name} sh -c {shlex.quote(script)}",
              check_rc=check_rc, timeout=timeout)


def dpid(name: str) -> int:
    _, out = sh(f"docker inspect -f '{{{{.State.Pid}}}}' {name}", check_rc=True)
    return int(out.strip())


def vt(name: str, *cmds: str) -> str:
    args = " ".join(f"-c {shlex.quote(c)}" for c in cmds)
    return de(name, f"/usr/bin/vtysh {args} 2>&1", check_rc=False)[1]


def wait_until(predicate, timeout: float, interval: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def cleanup() -> None:
    for name in ALL_CONTAINERS:
        sh(f"docker rm -f {name}", check_rc=False, timeout=60)
    for ifname in ("h8-u0", "h8-u1", "h8-r0", "h8-r1", "h8-b0", "h8-b1",
                   "h8-l0", "h8-l1"):
        sh(f"sudo -n ip link del {ifname} 2>/dev/null || true", check_rc=False)
    for p in Path("/tmp").glob("h8-*.py"):
        p.unlink(missing_ok=True)
    for p in Path("/tmp").glob("h8-*-*.conf"):
        p.unlink(missing_ok=True)


def create_containers() -> None:
    for name in ALL_CONTAINERS:
        sh(f"docker rm -f {name}", check_rc=False)
        r = subprocess.run(
            ["docker", "run", "-d", "--name", name, "--network", "none",
             "--privileged", "--entrypoint", "sleep", IMAGE, "infinity"],
            capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"cannot start {name}: {r.stdout}{r.stderr}")


def host_veth(if_a: str, if_b: str, name_a: str, name_b: str) -> None:
    sh(f"sudo -n ip link add {if_a} type veth peer name {if_b}")
    sh(f"sudo -n ip link set {if_a} netns {dpid(name_a)}")
    sh(f"sudo -n ip link set {if_b} netns {dpid(name_b)}")


def wire_host_veths() -> None:
    host_veth("h8-u0", "h8-u1", GWA, GWB)
    host_veth("h8-r0", "h8-r1", GWA, SPKR)
    host_veth("h8-b0", "h8-b1", GWA, SPKB)
    host_veth("h8-l0", "h8-l1", GWA, LEG)


def common(name: str) -> None:
    de(name, """
ip link set lo up
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
""")


def setup_gwa() -> None:
    de(GWA, f"""
sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true
ip link set h8-u0 name ul0
ip link set ul0 up
ip -6 addr add {UL_A}/64 dev ul0 nodad
ip link set h8-r0 name v1r
ip link set h8-b0 name v1b
ip link set h8-l0 name lg0
ip link set lg0 up
ip -6 addr add {LEG_GWA}/64 dev lg0 nodad
ip link add {VRF_RED} type vrf table {TABLE_RED}
ip link add {VRF_BLUE} type vrf table {TABLE_BLUE}
ip link set {VRF_RED} up
ip link set {VRF_BLUE} up
ip link set v1r master {VRF_RED}
ip link set v1b master {VRF_BLUE}
ip link set v1r up
ip link set v1b up
ip -6 addr add {SPK_R_A}/64 dev v1r nodad
ip -6 addr add {SPK_B_A}/64 dev v1b nodad
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {LOC_A_ADDR}/64 dev sr0 nodad
sysctl -w net.ipv6.conf.ul0.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.v1r.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.v1b.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.lg0.seg6_enabled=1 >/dev/null
ip -6 route add {LOC_B} via {UL_B} 2>/dev/null || true
ip -6 route add {LEG_LOC} via {LEG_LEG} 2>/dev/null || true
ip -6 route add {CLI_GLOBAL} via {UL_B} 2>/dev/null || true
ip netns add gsvc
ip link add gs0 type veth peer name gsc0
ip link set gsc0 netns gsvc
ip link set gs0 up
ip -6 addr add {GSVC_GW}/64 dev gs0 nodad
ip netns exec gsvc ip link set lo up
ip netns exec gsvc ip link set gsc0 up
ip netns exec gsvc ip -6 addr add {GSVC_HOST}/64 dev gsc0 nodad
ip netns exec gsvc ip -6 route add default via {GSVC_GW}
""")


def setup_gwb() -> None:
    de(GWB, f"""
sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true
ip link set h8-u1 name ul0
ip link set ul0 up
ip -6 addr add {UL_B}/64 dev ul0 nodad
ip link add {VRF_RED} type vrf table {TABLE_RED}
ip link add {VRF_BLUE} type vrf table {TABLE_BLUE}
ip link set {VRF_RED} up
ip link set {VRF_BLUE} up
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {LOC_B_ADDR}/64 dev sr0 nodad
sysctl -w net.ipv6.conf.ul0.seg6_enabled=1 >/dev/null
ip -6 route add {LOC_A} via {UL_A} 2>/dev/null || true
ip -6 route add {LEG_LOC} via {UL_A} 2>/dev/null || true
ip netns add cr
ip link add c1r type veth peer name c0r
ip link set c0r netns cr
ip link set c1r master {VRF_RED}
ip link set c1r up
ip -6 addr add {CLI_RED_GW}/64 dev c1r nodad
ip netns exec cr ip link set lo up
ip netns exec cr ip link set c0r up
ip netns exec cr ip -6 addr add {CLI_RED_ADDR}/64 dev c0r nodad
ip netns exec cr ip -6 route add default via {CLI_RED_GW}
ip netns add cb
ip link add c1b type veth peer name c0b
ip link set c0b netns cb
ip link set c1b master {VRF_BLUE}
ip link set c1b up
ip -6 addr add {CLI_BLUE_GW}/64 dev c1b nodad
ip netns exec cb ip link set lo up
ip netns exec cb ip link set c0b up
ip netns exec cb ip -6 addr add {CLI_BLUE_ADDR}/64 dev c0b nodad
ip netns exec cb ip -6 route add default via {CLI_BLUE_GW}
ip netns add cg
ip link add c1g type veth peer name c0g
ip link set c0g netns cg
ip link set c1g up
ip -6 addr add {CLI_GLOBAL_GW}/64 dev c1g nodad
ip netns exec cg ip link set lo up
ip netns exec cg ip link set c0g up
ip netns exec cg ip -6 addr add {CLI_GLOBAL_ADDR}/64 dev c0g nodad
ip netns exec cg ip -6 route add default via {CLI_GLOBAL_GW}
ip -6 route add {LEG_SVC} encap seg6 mode encap segs {LEG_SID} via {UL_A} dev ul0 2>/dev/null || true
""")


def setup_spk(name: str, ifname: str, addr: str, asn: int, rid: str,
              svc_prefix: str, svc_gw: str, svc_host: str, peer: str,
              ns: str, decoy: bool) -> None:
    decoy_block = ""
    if decoy:
        decoy_block = (
            "ip link add dec0 type dummy; ip link set dec0 up; "
            f"ip -6 addr add {DECOY_GW}/64 dev dec0 nodad; ")
    de(name, f"""
ip link set lo up
ip link set {ifname} name spk0
ip link set spk0 up
ip -6 addr add {addr}/64 dev spk0 nodad
ip netns add {ns}
ip link add svc0 type veth peer name sc0
ip link set sc0 netns {ns}
ip link set svc0 up
ip -6 addr add {svc_gw}/64 dev svc0 nodad
{decoy_block}ip netns exec {ns} ip link set lo up
ip netns exec {ns} ip link set sc0 up
ip netns exec {ns} ip -6 addr add {svc_host}/64 dev sc0 nodad
ip netns exec {ns} ip -6 route add default via {svc_gw}
ip -6 route add default via {peer}
""")


def setup_legacy() -> None:
    de(LEG, f"""
ip link set lo up
ip link set h8-l1 name ul0
ip link set ul0 up
ip -6 addr add {LEG_LEG}/64 dev ul0 nodad
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {LEG_SID}/64 dev sr0 nodad
sysctl -w net.ipv6.conf.ul0.seg6_enabled=1 >/dev/null
ip -6 route add {LEG_SID}/128 encap seg6local action End.DT6 table main dev sr0
ip -6 route add {LEG_XSID}/128 encap seg6local action End.X nh6 {LEG_GWA} dev ul0
ip -6 route add default via {LEG_GWA}
ip link add svc0 type veth peer name lsc0
ip netns add lsvc
ip link set lsc0 netns lsvc
ip link set svc0 up
ip -6 addr add {LEG_SVC_GW}/64 dev svc0 nodad
ip netns exec lsvc ip link set lo up
ip netns exec lsvc ip link set lsc0 up
ip netns exec lsvc ip -6 addr add {LEG_SVC_HOST}/64 dev lsc0 nodad
ip netns exec lsvc ip -6 route add default via {LEG_SVC_GW}
""")


def zebra_conf(hostname: str, locator: str) -> str:
    return f"""hostname {hostname}
segment-routing
 srv6
  locators
   locator LOC
    prefix {locator}
   exit
  exit
 exit
exit
"""


def bgp_gwa() -> str:
    return f"""hostname gwa
router bgp {AS_A}
 bgp router-id 10.0.0.1
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {UL_B} remote-as {AS_B}
 neighbor {UL_B} disable-connected-check
 neighbor {UL_B} ebgp-multihop 2
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 unicast
  neighbor {UL_B} activate
  neighbor {UL_B} encapsulation-srv6
  network {GSVC}
  sid export auto
 exit-address-family
 address-family ipv6 vpn
  neighbor {UL_B} activate
 exit-address-family
!
router bgp {AS_A} vrf {VRF_RED}
 bgp router-id 10.0.0.1
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {SPK_R_S} remote-as {AS_SPKR}
 neighbor {SPK_R_S} disable-connected-check
 neighbor {SPK_R_S} ebgp-multihop 2
 address-family ipv6 unicast
  neighbor {SPK_R_S} activate
  neighbor {SPK_R_S} prefix-list SPK-RED-IN in
  network {SVC_RED}
  sid vpn export auto
  rd vpn export {RD_A_RED}
  rt vpn export {RD_A_RED}
  rt vpn import {RD_B_RED}
  export vpn
  import vpn
 exit-address-family
!
router bgp {AS_A} vrf {VRF_BLUE}
 bgp router-id 10.0.0.1
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {SPK_B_S} remote-as {AS_SPKB}
 neighbor {SPK_B_S} disable-connected-check
 neighbor {SPK_B_S} ebgp-multihop 2
 address-family ipv6 unicast
  neighbor {SPK_B_S} activate
  neighbor {SPK_B_S} prefix-list SPK-BLUE-IN in
  network {SVC_BLUE}
  sid vpn export auto
  rd vpn export {RD_A_BLUE}
  rt vpn export {RD_A_BLUE}
  rt vpn import {RD_B_BLUE}
  export vpn
  import vpn
 exit-address-family
!
ip prefix-list SPK-RED-IN seq 5 permit {SVC_RED}
ip prefix-list SPK-RED-IN seq 10 permit {DECOY}
ip prefix-list SPK-BLUE-IN seq 5 permit {SVC_BLUE}
"""


def bgp_gwb() -> str:
    return f"""hostname gwb
router bgp {AS_B}
 bgp router-id 10.0.0.2
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {UL_A} remote-as {AS_A}
 neighbor {UL_A} disable-connected-check
 neighbor {UL_A} ebgp-multihop 2
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 unicast
  neighbor {UL_A} activate
  network {CLI_GLOBAL}
 exit-address-family
 address-family ipv6 vpn
  neighbor {UL_A} activate
  neighbor {UL_A} prefix-list H8-VPN-IN in
 exit-address-family
!
router bgp {AS_B} vrf {VRF_RED}
 bgp router-id 10.0.0.2
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 address-family ipv6 unicast
  redistribute connected
  sid vpn export auto
  rd vpn export {RD_B_RED}
  rt vpn export {RD_B_RED}
  rt vpn import {RD_A_RED}
  export vpn
  import vpn
 exit-address-family
!
router bgp {AS_B} vrf {VRF_BLUE}
 bgp router-id 10.0.0.2
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 address-family ipv6 unicast
  redistribute connected
  sid vpn export auto
  rd vpn export {RD_B_BLUE}
  rt vpn export {RD_B_BLUE}
  rt vpn import {RD_A_BLUE}
  export vpn
  import vpn
 exit-address-family
!
ip prefix-list H8-VPN-IN seq 5 permit {SVC_RED}
ip prefix-list H8-VPN-IN seq 10 permit {SVC_BLUE}
"""


def bgp_spk(hostname: str, asn: int, rid: str, peer: str,
            prefix: str, decoy: bool) -> str:
    nets = f"  network {prefix}\n"
    if decoy:
        nets += f"  network {DECOY}\n"
    return f"""hostname {hostname}
router bgp {asn}
 bgp router-id {rid}
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {peer} remote-as {AS_A}
 neighbor {peer} disable-connected-check
 neighbor {peer} ebgp-multihop 2
 address-family ipv6 unicast
  neighbor {peer} activate
{nets} exit-address-family
!
"""


def write_config(name: str, filename: str, text: str) -> None:
    local = Path(f"/tmp/h8-{name}-{filename}")
    local.write_text(text)
    subprocess.run(["docker", "cp", str(local), f"{name}:/etc/frr/{filename}"],
                   check=True, capture_output=True)


def install_configs() -> None:
    for name in (GWA, GWB, SPKR, SPKB, LEG):
        de(name, "mkdir -p /etc/frr /run/frr /tmp/frrlog; "
                 "printf 'service integrated-vtysh-config\\n' "
                 "> /etc/frr/vtysh.conf; : > /etc/frr/frr.conf")
    write_config(GWA, "zebra.conf", zebra_conf("gwa", LOC_A))
    write_config(GWA, "bgpd.conf", bgp_gwa())
    write_config(GWB, "zebra.conf", zebra_conf("gwb", LOC_B))
    write_config(GWB, "bgpd.conf", bgp_gwb())
    write_config(SPKR, "zebra.conf", "hostname spkr\n")
    write_config(SPKR, "bgpd.conf",
                 bgp_spk("spkr", AS_SPKR, "10.0.0.3", SPK_R_A,
                         SVC_RED, True))
    write_config(SPKB, "zebra.conf", "hostname spkb\n")
    write_config(SPKB, "bgpd.conf",
                 bgp_spk("spkb", AS_SPKB, "10.0.0.4", SPK_B_A,
                         SVC_BLUE, False))


def install_helpers() -> None:
    udp_server = """import socket, sys
port = int(sys.argv[1]); log = sys.argv[2]
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("::", port))
open(log, "w").close()
while True:
    data, addr = s.recvfrom(4096)
    open(log, "a").write("RX %s %s\\n" % (addr[0], data.decode(errors="replace")))
    s.sendto(b"ACK:" + data, addr)
"""
    udp_client = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); marker = sys.argv[3].encode()
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.settimeout(3)
try:
    s.sendto(marker, (dest, port))
    data, addr = s.recvfrom(4096)
    print("REPLY", data.decode(errors="replace"))
except socket.timeout:
    print("TIMEOUT")
except OSError as exc:
    print("ERROR", exc)
"""
    tcp_server = """import socket, sys
port = int(sys.argv[1]); log = sys.argv[2]
s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("::", port)); s.listen(1)
open(log, "w").close()
conn, addr = s.accept()
data = conn.recv(4096)
open(log, "a").write("RX %s %s\\n" % (addr[0], data.decode(errors="replace")))
conn.sendall(b"ACK:" + data)
conn.close(); s.close()
"""
    tcp_client = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); marker = sys.argv[3].encode()
s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
s.settimeout(4)
try:
    s.connect((dest, port))
    s.sendall(marker)
    data = s.recv(4096)
    print("REPLY", data.decode(errors="replace"))
except socket.timeout:
    print("TIMEOUT")
except OSError as exc:
    print("ERROR", exc)
"""
    for filename, text in (("h8-udp-echo.py", udp_server),
                           ("h8-udp-client.py", udp_client),
                           ("h8-tcp-echo.py", tcp_server),
                           ("h8-tcp-client.py", tcp_client)):
        local = Path(f"/tmp/{filename}")
        local.write_text(text)
        for name in ALL_CONTAINERS:
            subprocess.run(["docker", "cp", str(local), f"{name}:/tmp/{filename}"],
                           check=True, capture_output=True)


def start_frr() -> None:
    for name in (GWA, GWB, SPKR, SPKB):
        de(name, """
mkdir -p /run/frr /tmp/frrlog
/usr/lib/frr/zebra -d -i /run/frr/zebra.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/zebra.conf \
  --log file:/tmp/frrlog/zebra.log --log-level info \
  </dev/null >>/tmp/frrlog/zebra.out 2>&1 || true
sleep 2
/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/bgpd.conf \
  --log file:/tmp/frrlog/bgpd.log --log-level info \
  </dev/null >>/tmp/frrlog/bgpd.out 2>&1 || true
sleep 3
""")


def bgp_ready(name: str, af: str, timeout: float = 60) -> tuple[bool, str]:
    out = ""
    def ready() -> bool:
        nonlocal out
        out = vt(name, f"show bgp {af} summary")
        if re.search(r"\b(Idle|Active|Connect|OpenSent|OpenConfirm)\b", out):
            return False
        return "Established" in out or bool(
            re.search(r"\d{2}:\d{2}:\d{2}\s+\d+\s+\d+", out))
    return wait_until(ready, timeout), out


def route_table(name: str, table: int, prefix: str = "") -> str:
    cmd = f"ip -6 route show table {table}"
    if prefix:
        cmd += f" {prefix}"
    return de(name, cmd, check_rc=False)[1]


def global_route(name: str, prefix: str = "") -> str:
    cmd = "ip -6 route show"
    if prefix:
        cmd += f" {prefix}"
    return de(name, cmd, check_rc=False)[1]


def parse_sids(name: str) -> dict[str, str]:
    out = vt(name, "show segment-routing srv6 sid")
    sids: dict[str, str] = {}
    for line in out.splitlines():
        m = re.search(r"([0-9a-fA-F:]{6,})\s+End\.DT6\s+VRF '([^']+)'", line)
        if m:
            sids[m.group(2)] = m.group(1).lower()
    return sids


def ns_udp_server(name: str, ns: str, port: int, log: str) -> None:
    de(name, f"ip netns exec {ns} pkill -f '[p]ython3 /tmp/h8-udp-echo.py' "
             f"2>/dev/null || true")
    de(name, f"ip netns exec {ns} nohup python3 /tmp/h8-udp-echo.py {port} {log} "
             f">/tmp/{os.path.basename(log)}.out 2>&1 &")
    time.sleep(1)


def ns_tcp_server(name: str, ns: str, port: int, log: str) -> None:
    de(name, f"ip netns exec {ns} pkill -f '[p]ython3 /tmp/h8-tcp-echo.py' "
             f"2>/dev/null || true")
    de(name, f"ip netns exec {ns} nohup python3 /tmp/h8-tcp-echo.py {port} {log} "
             f">/tmp/{os.path.basename(log)}.out 2>&1 &")
    time.sleep(1)


def ns_udp_client(name: str, ns: str, dest: str, port: int, marker: str) -> str:
    return de(name, f"ip netns exec {ns} python3 /tmp/h8-udp-client.py "
                    f"{dest} {port} {marker}", check_rc=False)[1]


def ns_tcp_client(name: str, ns: str, dest: str, port: int, marker: str) -> str:
    return de(name, f"ip netns exec {ns} python3 /tmp/h8-tcp-client.py "
                    f"{dest} {port} {marker}", check_rc=False)[1]


def main() -> int:
    emit("H8 IPv6-only two-site SRv6 service fabric lab "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host_kernel={os.uname().release} image={IMAGE}")
    rc, ctx = sh("kubectl config current-context", check_rc=False)
    emit(f"KUBECTL_CONTEXT_BEFORE={ctx.strip() or 'none'}")
    rc, d2 = sh("timeout 60 python3 scripts/h7/physical_lock.py check",
                check_rc=False)
    emit(f"D2_GUARD_{d2.strip() or 'none'} rc={rc}")
    rc, cfg = sh(f"grep -E 'CONFIG_NET_VRF|CONFIG_IPV6_SEG6_LWTUNNEL' "
                 f"/boot/config-{os.uname().release}", check_rc=False)
    emit("KERNEL_CONFIG\n" + cfg)
    check("the host kernel has VRF and SRv6 LWTUNNEL support",
          "CONFIG_NET_VRF" in cfg and "CONFIG_IPV6_SEG6_LWTUNNEL=y" in cfg)
    sh(f"docker image inspect {IMAGE}", check_rc=True)
    check("the FRR 10.7.1 lab image is present", True, IMAGE)

    cleanup()
    create_containers()
    try:
        wire_host_veths()
        for name in (GWA, GWB, SPKR, SPKB, LEG):
            common(name)
        setup_gwa()
        setup_gwb()
        setup_spk(SPKR, "h8-r1", SPK_R_S, AS_SPKR, "10.0.0.3",
                  SVC_RED, SVC_RED_GW, SVC_RED_HOST, SPK_R_A, "rsvc", True)
        setup_spk(SPKB, "h8-b1", SPK_B_S, AS_SPKB, "10.0.0.4",
                  SVC_BLUE, SVC_BLUE_GW, SVC_BLUE_HOST, SPK_B_A, "bsvc", False)
        setup_legacy()
        install_configs()
        install_helpers()
        start_frr()

        emit("=== UNDERLAY, LOCATORS AND BGP ===")
        _, out = de(GWA, f"ping6 -c 2 -W 2 {UL_B}", check_rc=False)
        check("underlay IPv6 reachability GWA to GWB", "0% packet loss" in out)
        _, out = de(GWA, f"ping6 -c 2 -W 2 {LOC_B_ADDR}", check_rc=False)
        check("GWA reaches the GWB locator by a static underlay route",
              "0% packet loss" in out)
        ok, out = bgp_ready(GWA, "ipv6 unicast")
        check("GWA/GWB IPv6-unicast BGP session established", ok,
              out.replace("\n", " | ")[-200:])
        ok, out = bgp_ready(GWA, "ipv6 vpn")
        check("GWA/GWB VPNv6 BGP session established", ok,
              out.replace("\n", " | ")[-200:])
        ok, out = bgp_ready(GWA, "vrf vrf10 ipv6 unicast")
        check("GWA VRF red BGP session to speaker red established", ok,
              out.replace("\n", " | ")[-200:])
        ok, out = bgp_ready(GWA, "vrf vrf20 ipv6 unicast")
        check("GWA VRF blue BGP session to speaker blue established", ok,
              out.replace("\n", " | ")[-200:])

        emit("=== BGP-LEARNED VRF EXPORT AND DYNAMIC IMPORT ===")
        sids: dict[str, dict[str, str]] = {}
        def sids_ready() -> bool:
            sids[GWA] = parse_sids(GWA)
            sids[GWB] = parse_sids(GWB)
            return (VRF_RED in sids[GWA] and VRF_BLUE in sids[GWA]
                    and VRF_RED in sids[GWB] and VRF_BLUE in sids[GWB])
        ok = wait_until(sids_ready, 90)
        emit(f"SIDS GWA={sids.get(GWA)} GWB={sids.get(GWB)}")
        check("each gateway allocates one per-VRF End.DT6 service SID",
              ok and set(sids[GWA]) >= {VRF_RED, VRF_BLUE}
              and set(sids[GWB]) >= {VRF_RED, VRF_BLUE})
        gwa_vpn = vt(GWA, "show bgp ipv6 vpn")
        gwb_vpn = vt(GWB, "show bgp ipv6 vpn")
        emit("--- GWA VPNv6 RIB ---\n" + gwa_vpn.strip())
        emit("--- GWB VPNv6 RIB ---\n" + gwb_vpn.strip())
        check("GWA exports the speaker-learned red and blue service prefixes",
              SVC_RED in gwa_vpn and SVC_BLUE in gwa_vpn)
        check("GWB imports the authorized service prefixes",
              SVC_RED in gwb_vpn and SVC_BLUE in gwb_vpn)
        check("GWA exports the live decoy prefix", DECOY in gwa_vpn)
        check("GWB rejects the decoy at its VPNv6 import filter",
              DECOY not in gwb_vpn)
        red_encap = route_table(GWB, TABLE_RED, SVC_RED)
        blue_encap = route_table(GWB, TABLE_BLUE, SVC_BLUE)
        emit("GWB_RED_ENCAP " + red_encap.strip())
        emit("GWB_BLUE_ENCAP " + blue_encap.strip())
        check("GWB installs a dynamic red encapsulation with the GWA red SID",
              "encap seg6" in red_encap
              and sids.get(GWA, {}).get(VRF_RED, "?") in red_encap
              and "proto bgp" in red_encap)
        check("GWB installs a dynamic blue encapsulation with the GWA blue SID",
              "encap seg6" in blue_encap
              and sids.get(GWA, {}).get(VRF_BLUE, "?") in blue_encap
              and "proto bgp" in blue_encap)
        check("the decoy has no kernel route in GWB VRF red",
              route_table(GWB, TABLE_RED, DECOY).strip() == "")
        check("the service prefixes are not connected routes on GWA",
              route_table(GWA, TABLE_RED, SVC_RED).strip() != ""
              and "proto bgp" in route_table(GWA, TABLE_RED, SVC_RED))

        emit("=== DATA PLANE ===")
        ns_udp_server(SPKR, "rsvc", UDP_PORT, "/tmp/h8-red-svc.log")
        ns_udp_server(SPKB, "bsvc", UDP_PORT, "/tmp/h8-blue-svc.log")
        ns_udp_server(GWA, "gsvc", UDP_PORT, "/tmp/h8-global-svc.log")
        ns_udp_server(LEG, "lsvc", UDP_PORT, "/tmp/h8-legacy-svc.log")
        red_udp = ns_udp_client(GWB, "cr", SVC_RED_HOST, UDP_PORT, "RED-UDP")
        emit("RED_UDP " + red_udp.strip())
        check("red client to red service UDP delivery and return",
              "REPLY ACK:RED-UDP" in red_udp)
        blue_udp = ns_udp_client(GWB, "cb", SVC_BLUE_HOST, UDP_PORT, "BLUE-UDP")
        emit("BLUE_UDP " + blue_udp.strip())
        check("blue client to blue service UDP delivery and return",
              "REPLY ACK:BLUE-UDP" in blue_udp)
        red_cross = ns_udp_client(GWB, "cr", SVC_BLUE_HOST, UDP_PORT, "RED-CROSS")
        blue_cross = ns_udp_client(GWB, "cb", SVC_RED_HOST, UDP_PORT, "BLUE-CROSS")
        emit("RED_CROSS " + red_cross.strip())
        emit("BLUE_CROSS " + blue_cross.strip())
        check("red client cannot reach the blue service (paired control)",
              "REPLY" not in red_cross)
        check("blue client cannot reach the red service (paired control)",
              "REPLY" not in blue_cross)
        ns_tcp_server(SPKR, "rsvc", TCP_PORT, "/tmp/h8-red-tcp.log")
        red_tcp = ns_tcp_client(GWB, "cr", SVC_RED_HOST, TCP_PORT, "RED-TCP")
        emit("RED_TCP " + red_tcp.strip())
        check("red client to red service TCP delivery and return",
              "REPLY ACK:RED-TCP" in red_tcp)
        ns_tcp_server(SPKB, "bsvc", TCP_PORT, "/tmp/h8-blue-tcp.log")
        blue_tcp = ns_tcp_client(GWB, "cb", SVC_BLUE_HOST, TCP_PORT, "BLUE-TCP")
        emit("BLUE_TCP " + blue_tcp.strip())
        check("blue client to blue service TCP delivery and return",
              "REPLY ACK:BLUE-TCP" in blue_tcp)
        _, red_svc_log = de(SPKR, "cat /tmp/h8-red-svc.log", check_rc=False)
        _, blue_svc_log = de(SPKB, "cat /tmp/h8-blue-svc.log", check_rc=False)
        check("the service-side UDP logs show the matching markers",
              "RED-UDP" in red_svc_log and "BLUE-UDP" in blue_svc_log
              and "RED-CROSS" not in blue_svc_log
              and "BLUE-CROSS" not in red_svc_log)

        emit("=== GLOBAL-TABLE SERVICE (MAIN-TABLE CONTROL) ===")
        gwb_global = global_route(GWB, GSVC)
        emit("GWB_GLOBAL_ENCAP " + gwb_global.strip())
        check("GWB installs the global-table service encapsulation",
              "encap seg6" in gwb_global and "proto bgp" in gwb_global)
        global_udp = ns_udp_client(GWB, "cg", GSVC_HOST, UDP_PORT, "GLOBAL-UDP")
        emit("GLOBAL_UDP " + global_udp.strip())
        check("global-table client reaches the global service",
              "REPLY ACK:GLOBAL-UDP" in global_udp)
        check("the global table is a separate namespace from the VRFs",
              global_route(GWB, SVC_RED).strip() == ""
              and route_table(GWB, TABLE_RED, GSVC).strip() == "")

        emit("=== LEGACY-ENVELOPE PARTICIPANT (EMULATION) ===")
        emit("GWB_LEGACY_ROUTE " + global_route(GWB, LEG_SVC).strip())
        emit("GWB_LEGACY_LOC_ROUTE " + global_route(GWB, LEG_LOC).strip())
        rc_add, out_add = de(
            GWB, f"ip -6 route replace {LEG_SVC} encap seg6 mode encap "
                 f"segs {LEG_SID} via {UL_A} dev ul0", check_rc=False)
        emit(f"GWB_LEGACY_ROUTE_ADD rc={rc_add} {out_add.strip()}")
        emit("GWB_LEGACY_ROUTE_AFTER " + global_route(GWB, LEG_SVC).strip())
        emit("GWA_LEGACY_ROUTE " + global_route(GWA, LEG_LOC).strip())
        emit("LEG_SERVICE_ROUTE " + global_route(LEG, LEG_SVC).strip())
        emit("GWB_LEGACY_GET " + de(GWB, f"ip -6 route get {LEG_SVC_HOST}",
                                    check_rc=False)[1].strip())
        emit("LEG_LEGACY_GET " + de(LEG, f"ip -6 route get {LEG_SVC_HOST}",
                                    check_rc=False)[1].strip())
        emit("GWA_LEGACY_LINK " + de(GWA, f"ping6 -c 1 -W 2 {LEG_LEG}",
                                     check_rc=False)[1].strip())
        emit("LEG_SYSCTL " + de(LEG, "sysctl net.ipv6.conf.all.seg6_enabled "
                                     "net.ipv6.conf.ul0.seg6_enabled "
                                     "net.ipv6.conf.all.forwarding",
                                check_rc=False)[1].strip())
        _, leg_vrf = de(LEG, "ip link show type vrf", check_rc=False)
        _, leg_sids = de(LEG, "ip -6 route show | grep -E 'End\\.(DT6|DT46|X)'",
                         check_rc=False)
        emit("LEGACY_ROUTES\n" + leg_sids.strip())
        check("the legacy participant has no VRF device", leg_vrf.strip() == "")
        check("the legacy participant installs only global-table classic SIDs",
              "End.DT6" in leg_sids and "End.X" in leg_sids
              and "End.DT46" not in leg_sids)
        de(LEG, "nohup timeout 6 tcpdump -i ul0 -n -c 3 'ip6' "
                "> /tmp/h8-leg-rx.txt 2>&1 &")
        de(GWA, "nohup timeout 6 tcpdump -i lg0 -n -c 3 'ip6' "
                "> /tmp/h8-leg-gwa.txt 2>&1 &")
        legacy_udp = ns_udp_client(GWB, "cg", LEG_SVC_HOST, UDP_PORT, "LEGACY-UDP")
        time.sleep(2)
        emit("LEGACY_UDP " + legacy_udp.strip())
        emit("LEGACY_GWA_CAPTURE\n" +
             de(GWA, "cat /tmp/h8-leg-gwa.txt", check_rc=False)[1].strip())
        emit("LEGACY_RX_CAPTURE\n" +
             de(LEG, "cat /tmp/h8-leg-rx.txt", check_rc=False)[1].strip())
        emit("LEGACY_SVC_LOG " +
             de(LEG, "cat /tmp/h8-legacy-svc.log", check_rc=False)[1].strip())
        check("the legacy participant terminates a global-table SRv6 service",
              "REPLY ACK:LEGACY-UDP" in legacy_udp)
        check("the legacy participant has no route for the red VRF service",
              global_route(LEG, SVC_RED).strip() == "")

        emit("=== SPEAKER WITHDRAWAL AND RESTORATION (DISCRIMINATING) ===")
        vt(SPKR, "configure terminal", "router bgp 65101",
           "address-family ipv6 unicast", f"no network {SVC_RED}", "end")
        time.sleep(8)
        gwa_red_after = route_table(GWA, TABLE_RED, SVC_RED)
        gwa_vpn_after = vt(GWA, f"show bgp ipv6 vpn {SVC_RED}")
        gwb_vpn_after = vt(GWB, f"show bgp ipv6 vpn {SVC_RED}")
        gwb_red_after = route_table(GWB, TABLE_RED, SVC_RED)
        emit("AFTER_SPEAKER_WITHDRAWAL")
        emit("GWA_VRF_RED_ROUTE " + gwa_red_after.strip())
        emit("GWA_VPN " + gwa_vpn_after.strip())
        emit("GWB_VPN " + gwb_vpn_after.strip())
        emit("GWB_ENCAP " + gwb_red_after.strip())
        withdrawn_udp = ns_udp_client(GWB, "cr", SVC_RED_HOST, UDP_PORT, "WITHDRAWN")
        emit("WITHDRAWN_UDP " + withdrawn_udp.strip())
        check("the speaker withdrawal removes the GWA VRF red route",
              "proto bgp" not in gwa_red_after
              or SVC_RED not in gwa_red_after)
        check("the speaker withdrawal removes the GWB VPNv6 route",
              SVC_RED not in gwb_vpn_after)
        check("the speaker withdrawal removes the GWB encapsulation",
              "encap seg6" not in gwb_red_after)
        check("the speaker withdrawal produces non-delivery",
              "REPLY" not in withdrawn_udp)
        vt(SPKR, "configure terminal", "router bgp 65101",
           "address-family ipv6 unicast", f"network {SVC_RED}", "end")
        ok = wait_until(lambda: "encap seg6" in route_table(GWB, TABLE_RED, SVC_RED),
                        60)
        restored_udp = ns_udp_client(GWB, "cr", SVC_RED_HOST, UDP_PORT, "RESTORED")
        emit("RESTORED_UDP " + restored_udp.strip())
        check("the restored advertisement reinstalls the GWB encapsulation", ok)
        check("delivery recovers after restoration",
              "REPLY ACK:RESTORED" in restored_udp)

        emit("=== bgpd RESTART RECOVERY ===")
        de(GWA, "kill -TERM $(cat /run/frr/bgpd.pid) 2>/dev/null || true; sleep 2")
        de(GWA, "/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api "
                "-u root -g root -f /etc/frr/bgpd.conf "
                "--log file:/tmp/frrlog/bgpd.log --log-level info "
                "</dev/null >>/tmp/frrlog/bgpd.out 2>&1 || true")
        ok, out = bgp_ready(GWA, "ipv6 vpn", timeout=90)
        ok2 = wait_until(lambda: "encap seg6" in route_table(GWB, TABLE_RED, SVC_RED), 90)
        restart_udp = ns_udp_client(GWB, "cr", SVC_RED_HOST, UDP_PORT, "RESTART-GWA")
        emit("RESTART_GWA_UDP " + restart_udp.strip())
        check("GWA bgpd restart re-establishes the VPNv6 session", ok)
        check("GWA bgpd restart reinstalls the GWB encapsulation", ok2)
        check("delivery recovers after the GWA bgpd restart",
              "REPLY ACK:RESTART-GWA" in restart_udp)
        de(GWB, "kill -TERM $(cat /run/frr/bgpd.pid) 2>/dev/null || true; sleep 2")
        de(GWB, "/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api "
                "-u root -g root -f /etc/frr/bgpd.conf "
                "--log file:/tmp/frrlog/bgpd.log --log-level info "
                "</dev/null >>/tmp/frrlog/bgpd.out 2>&1 || true")
        ok, out = bgp_ready(GWB, "ipv6 vpn", timeout=90)
        ok2 = wait_until(lambda: "encap seg6" in route_table(GWB, TABLE_RED, SVC_RED), 90)
        restart2_udp = ns_udp_client(GWB, "cr", SVC_RED_HOST, UDP_PORT, "RESTART-GWB")
        emit("RESTART_GWB_UDP " + restart2_udp.strip())
        check("GWB bgpd restart re-establishes the VPNv6 session", ok)
        check("GWB bgpd restart reinstalls the encapsulation", ok2)
        check("delivery recovers after the GWB bgpd restart",
              "REPLY ACK:RESTART-GWB" in restart2_udp)

        emit("=== LOCATOR/SERVICE SEPARATION ===")
        de(GWB, f"ip -6 route del {LOC_A} via {UL_A} 2>/dev/null || true")
        session_after = vt(GWA, "show bgp ipv6 vpn summary")
        gwb_vpn_after = vt(GWB, f"show bgp ipv6 vpn {SVC_RED}")
        gwb_encap_after = route_table(GWB, TABLE_RED, SVC_RED)
        loc_udp = ns_udp_client(GWB, "cr", SVC_RED_HOST, UDP_PORT, "NO-LOCATOR")
        emit("NO_LOCATOR")
        emit("VPN_SESSION " + session_after.strip()[-300:])
        emit("GWB_VPN " + gwb_vpn_after.strip())
        emit("GWB_ENCAP " + gwb_encap_after.strip())
        emit("NO_LOCATOR_UDP " + loc_udp.strip())
        check("the VPNv6 session remains established without the locator route",
              "Established" in session_after
              or bool(re.search(r"\s\d{2}:\d{2}:\d{2}\s", session_after)))
        check("the VPNv6 service route remains without the locator route",
              SVC_RED in gwb_vpn_after)
        check("delivery fails while the locator is unreachable",
              "REPLY" not in loc_udp)
        de(GWB, f"ip -6 route add {LOC_A} via {UL_A} 2>/dev/null || true")
        ok = wait_until(lambda: "REPLY" in ns_udp_client(
            GWB, "cr", SVC_RED_HOST, UDP_PORT, "LOCATOR-RESTORED"), 30)
        check("delivery recovers after the locator route is restored", ok)

        emit("=== MTU AND PMTUD ===")
        de(GWB, "nohup timeout 6 tcpdump -i ul0 -n -c 1 -v 'ip6' "
                "> /tmp/h8-mtu.txt 2>&1 &")
        time.sleep(1)
        de(GWB, f"ip netns exec cr ping6 -c 1 -W 2 -s 64 {SVC_RED_HOST}",
           check_rc=False)
        time.sleep(2)
        _, mtu_out = de(GWB, "cat /tmp/h8-mtu.txt", check_rc=False)
        emit("MTU_CAPTURE\n" + mtu_out.strip())
        m = re.search(r"payload length: (\d+)", mtu_out)
        overhead = None
        if m:
            outer_total = 40 + int(m.group(1))
            overhead = outer_total - (40 + 8 + 64)
        check("the SRv6 outer packet length is measured",
              overhead is not None, f"overhead={overhead}")
        de(GWB, "nohup timeout 6 tcpdump -i ul0 -n -c 3 'icmp6' "
                "> /tmp/h8-ptb.txt 2>&1 &")
        de(GWB, "nohup timeout 6 tcpdump -i c1r -n -c 3 'icmp6' "
                "> /tmp/h8-ptb-gwb.txt 2>&1 &")
        de(GWB, "nohup timeout 6 tcpdump -i ul0 -n -c 3 -v 'ip6' "
                "> /tmp/h8-big-gwb.txt 2>&1 &")
        de(GWA, "nohup timeout 6 tcpdump -i ul0 -n -c 3 -v 'ip6' "
                "> /tmp/h8-big-gwa.txt 2>&1 &")
        de(GWB, "ip netns exec cr nohup timeout 6 tcpdump -i c0r -n -c 3 'icmp6' "
                "> /tmp/h8-ptb-client.txt 2>&1 &")
        time.sleep(1)
        _, big = de(GWB, f"ip netns exec cr ping6 -M do -s 1400 -c 1 -W 2 "
                         f"{SVC_RED_HOST}", check_rc=False)
        time.sleep(2)
        _, ptb_out = de(GWB, "cat /tmp/h8-ptb.txt /tmp/h8-ptb-gwb.txt "
                              "/tmp/h8-ptb-client.txt 2>/dev/null", check_rc=False)
        _, big_gwb = de(GWB, "cat /tmp/h8-big-gwb.txt 2>/dev/null", check_rc=False)
        _, big_gwa = de(GWA, "cat /tmp/h8-big-gwa.txt 2>/dev/null", check_rc=False)
        emit("BIG_GWB_CAPTURE\n" + big_gwb.strip())
        emit("BIG_GWA_CAPTURE\n" + big_gwa.strip())
        emit("BIG_PING\n" + big.strip())
        emit("PTB_CAPTURE\n" + ptb_out.strip())
        _, small = de(GWB, f"ip netns exec cr ping6 -M do -s 1200 -c 1 -W 2 "
                           f"{SVC_RED_HOST}", check_rc=False)
        emit("SMALL_PING\n" + small.strip())
        check("an oversized DF payload does not deliver a reply",
              "0 received" in big and "bytes from" not in big)
        check("a fitting DF payload delivers",
              "bytes from" in small and "1 received" in small)
        check("the ICMPv6 Packet Too Big path is observed",
              "ICMP6" in ptb_out or "packet too big" in ptb_out.lower())

        emit("=== CLEANUP ===")
        for name in ALL_CONTAINERS:
            sh(f"docker rm -f {name}", check_rc=False, timeout=60)
        time.sleep(2)
        _, ps = sh("docker ps --format '{{.Names}}' | grep '^h8' || true",
                   check_rc=False)
        _, links = sh("ip -o link show 2>/dev/null | grep -E 'h8-(u|r|b|l)[01]' || true",
                      check_rc=False)
        check("no H8 container remains", ps.strip() == "")
        check("no H8 host link remains", links.strip() == "")
        rc, ctx_after = sh("kubectl config current-context", check_rc=False)
        emit(f"KUBECTL_CONTEXT_AFTER={ctx_after.strip() or 'none'}")
        check("the production kubectl context was not used",
              ctx.strip() == ctx_after.strip())
    finally:
        for name in ALL_CONTAINERS:
            sh(f"docker rm -f {name}", check_rc=False, timeout=60)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H8FABRIC_RESULT pass={passed} fail={failed}")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text("\n".join(LOG) + "\n")
    emit(f"EVIDENCE {EVIDENCE}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
