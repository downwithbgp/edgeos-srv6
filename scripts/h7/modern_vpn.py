#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 modern RFC 9252 SRv6 VPNv6 positive control (disposable lab).

Builds a two-PE IPv6-only topology in privileged containers on the host
kernel, using the qualified FRR 10.7.1 runtime image:

  PE1 (AS 65001) === underlay 2001:db8:ff::/64 === PE2 (AS 65002)

Each PE has two Linux VRFs (red/blue) with independent End.DT6 service SIDs,
import/export route targets and customer sites.  Both services use the same
customer prefixes (2001:db8:1000::/64 and 2001:db8:2000::/64) to exercise
route-target isolation.

The campaign requires actual control-plane and data-plane evidence:
SID allocation, local endpoint installation, VPNv6 UPDATE exchange with
SRv6 L3 service information, remote import, dynamic ingress encapsulation,
bidirectional TCP/UDP delivery, withdrawal/non-delivery, restoration,
FRR restart/reconvergence, and two independent services.

No production hardware is touched.  The host veth and containers are removed
on exit.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import struct
import subprocess
import sys
import time
from pathlib import Path

PE1, PE2 = "h7mv-pe1", "h7mv-pe2"
IMAGE = os.environ.get("H7_FRR_IMAGE", "evpn-frr-lab:10.7.1")
LOC1, LOC2 = "2001:db8:1:1::/64", "2001:db8:2:2::/64"
UL_PREFIX = "2001:db8:ff::/64"
UL1, UL2 = "2001:db8:ff::1/64", "2001:db8:ff::2/64"
ULADDR1, ULADDR2 = "2001:db8:ff::1", "2001:db8:ff::2"
SITE1, SITE2 = "2001:db8:1000::/64", "2001:db8:2000::/64"
SITE1_HOST, SITE2_HOST = "2001:db8:1000::1", "2001:db8:2000::1"
SITE1_GW, SITE2_GW = "2001:db8:1000::fe", "2001:db8:2000::fe"
VRF_RED, VRF_BLUE = "vrf10", "vrf20"
TABLE_RED, TABLE_BLUE = 100, 200
AS1, AS2 = 65001, 65002
RD1_RED, RD1_BLUE = "65001:100", "65001:200"
RD2_RED, RD2_BLUE = "65002:100", "65002:200"
RT1_RED, RT1_BLUE = "65001:100", "65001:200"
RT2_RED, RT2_BLUE = "65002:100", "65002:200"
TCP_PORT, UDP_PORT = 9100, 9101
EVIDENCE = Path("manifests/h7/evidence/h9-modern-rfc9252.log")
PCAP_DIR = Path("/tmp/h7mv-pcap")

RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def sh(cmd: str, check: bool = True, quiet: bool = False,
       timeout: int = 180) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = r.stdout + r.stderr
    if not quiet and out.strip():
        emit(out.rstrip())
    if check and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n{out[-4000:]}")
    return r.returncode, out


def de(name: str, script: str, check: bool = True, quiet: bool = False,
       timeout: int = 180) -> tuple[int, str]:
    return sh(f"docker exec {name} sh -c {shlex.quote(script)}", check=check,
              quiet=quiet, timeout=timeout)


def dpid(name: str) -> int:
    _, out = sh(f"docker inspect -f '{{{{.State.Pid}}}}' {name}", quiet=True)
    return int(out.strip())


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def cleanup() -> None:
    for name in (PE1, PE2):
        sh(f"docker rm -f {name}", check=False, quiet=True)
    sh("sudo -n ip link del h7mv-p1u 2>/dev/null || true", check=False,
       quiet=True)
    sh(f"rm -rf {PCAP_DIR}", check=False, quiet=True)


def image_present() -> bool:
    rc, _ = sh(f"docker image inspect {IMAGE}", check=False, quiet=True)
    return rc == 0


def create_topology() -> None:
    for name in (PE1, PE2):
        sh(f"docker run -d --name {name} --privileged --network none "
           f"--entrypoint sleep {IMAGE} infinity", quiet=True)
    p1, p2 = dpid(PE1), dpid(PE2)
    sh("sudo -n ip link add h7mv-p1u type veth peer name h7mv-p2u")
    sh(f"sudo -n ip link set h7mv-p1u netns {p1}")
    sh(f"sudo -n ip link set h7mv-p2u netns {p2}")

    def base(name: str, ifname: str, addr: str) -> None:
        de(name, f"ip link set lo up; ip link set {ifname} name ul0; "
                 f"ip link set ul0 up; ip -6 addr add {addr} dev ul0")
        for key in ("net.ipv6.conf.all.forwarding=1",
                    "net.ipv6.conf.all.seg6_enabled=1",
                    "net.ipv6.conf.ul0.seg6_enabled=1",
                    "net.ipv6.conf.ul0.forwarding=1"):
            de(name, f"sysctl -w {key} >/dev/null")
        de(name, "sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true")
        for vrf, table in ((VRF_RED, TABLE_RED), (VRF_BLUE, TABLE_BLUE)):
            de(name, f"ip link add {vrf} type vrf table {table}")
            de(name, f"ip link set {vrf} up")

    base(PE1, "h7mv-p1u", UL1)
    base(PE2, "h7mv-p2u", UL2)

    # Customer namespaces: red/blue on each PE, with deliberately identical
    # site prefixes across the two services.
    for name, site_host, gw, site_net in (
            (PE1, SITE1_HOST, SITE1_GW, SITE1),
            (PE2, SITE2_HOST, SITE2_GW, SITE2)):
        for tag, vrf in (("r", VRF_RED), ("b", VRF_BLUE)):
            de(name, f"ip netns add c{tag}")
            de(name, f"ip link add v1{tag} type veth peer name c1{tag}0")
            de(name, f"ip link set c1{tag}0 netns c{tag}")
            de(name, f"ip link set v1{tag} master {vrf}")
            de(name, f"ip link set v1{tag} up")
            de(name, f"ip -6 addr add {gw}/64 dev v1{tag}")
            de(name, f"ip netns exec c{tag} ip link set lo up")
            de(name, f"ip netns exec c{tag} ip link set c1{tag}0 up")
            de(name, f"ip netns exec c{tag} ip -6 addr add {site_host}/64 "
                     f"dev c1{tag}0")
            de(name, f"ip netns exec c{tag} ip -6 route add default via {gw}")


def zebra_conf(loc: str) -> str:
    return f"""hostname pe
segment-routing
 srv6
  locators
   locator LOC
    prefix {loc}
   exit
  exit
 exit
exit
"""


def bgp_conf(asn: int, rid: str, peer: str, loc: str,
             rd_red: str, rd_blue: str, rt_red: str, rt_blue: str,
             import_red: str, import_blue: str) -> str:
    return f"""hostname pe
router bgp {asn}
 bgp router-id {rid}
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 no bgp network import-check
 neighbor {peer} remote-as {AS1 if asn == AS2 else AS2}
 neighbor {peer} disable-connected-check
 neighbor {peer} ebgp-multihop 2
 segment-routing srv6
  locator LOC
 exit
 !
 address-family ipv6 unicast
  neighbor {peer} activate
  network {loc}
 exit-address-family
 !
 address-family ipv6 vpn
  neighbor {peer} activate
 exit-address-family
!
router bgp {asn} vrf {VRF_RED}
 address-family ipv6 unicast
  redistribute connected
  sid vpn export auto
  rd vpn export {rd_red}
  rt vpn export {rt_red}
  rt vpn import {import_red}
  export vpn
  import vpn
 exit-address-family
!
router bgp {asn} vrf {VRF_BLUE}
 address-family ipv6 unicast
  redistribute connected
  sid vpn export auto
  rd vpn export {rd_blue}
  rt vpn export {rt_blue}
  rt vpn import {import_blue}
  export vpn
  import vpn
 exit-address-family
!
"""


def write_configs() -> None:
    confs = {
        PE1: (zebra_conf(LOC1),
              bgp_conf(AS1, "10.0.0.1", ULADDR2, LOC1,
                       RD1_RED, RD1_BLUE, RT1_RED, RT1_BLUE,
                       RT2_RED, RT2_BLUE)),
        PE2: (zebra_conf(LOC2),
              bgp_conf(AS2, "10.0.0.2", ULADDR1, LOC2,
                       RD2_RED, RD2_BLUE, RT2_RED, RT2_BLUE,
                       RT1_RED, RT1_BLUE)),
    }
    for name, (zebra, bgp) in confs.items():
        de(name, "mkdir -p /etc/frr /run/frr /tmp/frrlog /tmp/h7mv")
        for filename, text in (("zebra.conf", zebra), ("bgpd.conf", bgp),
                               ("vtysh.conf", "service integrated-vtysh-config\n")):
            local = Path(f"/tmp/h7mv-{name}-{filename}")
            local.write_text(text)
            subprocess.run(["docker", "cp", str(local),
                            f"{name}:/etc/frr/{filename}"], check=True,
                           capture_output=True)
        de(name, "printf '' > /etc/frr/frr.conf")


def start_daemons() -> None:
    for name in (PE1, PE2):
        de(name, """
killall -q zebra bgpd 2>/dev/null
sleep 1
rm -f /run/frr/*.pid /run/frr/*.vty /run/frr/zserv.api
/usr/lib/frr/zebra -d -i /run/frr/zebra.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/zebra.conf --log stdout \
  </dev/null >/tmp/frrlog/zebra.out 2>&1
sleep 2
/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/bgpd.conf --log stdout \
  </dev/null >/tmp/frrlog/bgpd.out 2>&1
sleep 3
""")


def wait_until(predicate, timeout: float, interval: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def vt(name: str, *cmds: str) -> str:
    args = " ".join(f"-c {shlex.quote(c)}" for c in cmds)
    return de(name, f"vtysh {args} 2>&1", check=False, quiet=True)[1]


def router_has_route(name: str, prefix: str, table: int | None = None,
                     needle: str = "") -> bool:
    cmd = f"ip -6 route show {prefix}"
    if table is not None:
        cmd += f" table {table}"
    _, out = de(name, cmd, check=False, quiet=True)
    return bool(out.strip()) and needle in out


def routes(name: str, prefix: str = "", table: int | None = None) -> str:
    cmd = "ip -6 route show"
    if prefix:
        cmd += f" {prefix}"
    if table is not None:
        cmd += f" table {table}"
    return de(name, cmd, check=False, quiet=True)[1]


def test_topology() -> None:
    emit("=== UNDERLAY AND LOCATOR REACHABILITY ===")
    _, out = de(PE1, f"ping -6 -c 2 -W 2 {ULADDR2}", check=False)
    check("IPv6 underlay reachability PE1 to PE2", "0% packet loss" in out)
    ok = wait_until(lambda: "Established" in vt(PE1, "show bgp ipv6 unicast summary")
                    or "00:00:" in vt(PE1, "show bgp ipv6 unicast summary"), 60)
    check("BGP IPv6 unicast session established", ok)
    ok = wait_until(lambda: router_has_route(PE1, LOC2, needle="proto bgp"), 60)
    check("PE1 installs the PE2 locator dynamically", ok,
          routes(PE1, LOC2).strip())
    ok = wait_until(lambda: router_has_route(PE2, LOC1, needle="proto bgp"), 60)
    check("PE2 installs the PE1 locator dynamically", ok,
          routes(PE2, LOC1).strip())
    loc1 = vt(PE1, "show segment-routing srv6 locator")
    loc2 = vt(PE2, "show segment-routing srv6 locator")
    check("zebra SRv6 locators are present", LOC1 in loc1 and LOC2 in loc2)


def parse_sids(name: str) -> dict[str, str]:
    out = vt(name, "show segment-routing srv6 sid")
    sids: dict[str, str] = {}
    for line in out.splitlines():
        m = re.search(r"([0-9a-fA-F:]{6,})\s+End\.DT6\s+VRF '("
                      r"[^']+)'", line)
        if m:
            sids[m.group(2)] = m.group(1).lower()
    return sids


def test_sid_allocation() -> dict[str, dict[str, str]]:
    emit("=== SERVICE SID ALLOCATION AND LOCAL ENDPOINT INSTALLATION ===")
    sids = {PE1: parse_sids(PE1), PE2: parse_sids(PE2)}
    for name in (PE1, PE2):
        check(f"{name} allocates one service SID per VRF",
              set(sids[name]) == {VRF_RED, VRF_BLUE}, str(sids[name]))
    for name, sidset in ((PE1, sids[PE1]), (PE2, sids[PE2])):
        for vrf, table in ((VRF_RED, TABLE_RED), (VRF_BLUE, TABLE_BLUE)):
            sid = sidset.get(vrf, "")
            line = routes(name, f"{sid}/128") if sid else ""
            check(f"{name} installs {sid or '?'} as End.DT6 table {table}",
                  "End.DT6" in line and f"table {table}" in line and
                  f"dev {vrf}" in line, line.strip())
    check("the two services use distinct local SIDs on each PE",
          sids[PE1][VRF_RED] != sids[PE1][VRF_BLUE] and
          sids[PE2][VRF_RED] != sids[PE2][VRF_BLUE])
    return sids


def test_vpn_update_and_import(sids: dict[str, dict[str, str]]) -> None:
    emit("=== VPNv6 UPDATE AND DYNAMIC REMOTE IMPORT ===")
    ok = wait_until(lambda: "PfxRcd" in vt(PE1, "show bgp ipv6 vpn summary")
                    and not re.search(r"\sActive\s", vt(PE1, "show bgp ipv6 vpn summary")), 60)
    check("VPNv6 session established", ok,
          vt(PE1, "show bgp ipv6 vpn summary"))
    vpn1 = vt(PE1, "show bgp ipv6 vpn")
    detail = vt(PE1, f"show bgp ipv6 vpn {SITE2}")
    emit("--- PE1 VPNv6 RIB ---")
    emit(vpn1.strip())
    emit("--- PE1 VPNv6 route detail ---")
    emit(detail.strip())
    check("PE1 receives both remote VPNv6 routes",
          RT2_RED in vpn1 and RT2_BLUE in vpn1, "")
    check("received VPNv6 routes carry SRv6 service information",
          LOC2.rstrip("/64") in vpn1 and "label=16" in vpn1 and
          "label=32" in vpn1 and "Remote SID" in detail)
    # Dynamic ingress encapsulation: each VRF table points at the matching
    # remote service SID and carries proto bgp (not a manual route).
    for pe, table, vrf, remote_sid, remote_site in (
            (PE1, TABLE_RED, VRF_RED, sids[PE2][VRF_RED], SITE2),
            (PE1, TABLE_BLUE, VRF_BLUE, sids[PE2][VRF_BLUE], SITE2),
            (PE2, TABLE_RED, VRF_RED, sids[PE1][VRF_RED], SITE1),
            (PE2, TABLE_BLUE, VRF_BLUE, sids[PE1][VRF_BLUE], SITE1)):
        ok = wait_until(lambda: router_has_route(
            pe, remote_site, table=table, needle="proto bgp"), 60)
        line = routes(pe, remote_site, table=table).strip()
        check(f"{pe} {vrf} installs the remote service prefix dynamically",
              ok and "encap seg6 mode encap" in line and remote_sid in line and
              "proto bgp" in line, line)
    # The VRF RIBs must not contain the other service's remote route twice.
    for pe, vrf, good_sid in ((PE1, VRF_RED, sids[PE2][VRF_RED]),
                              (PE1, VRF_BLUE, sids[PE2][VRF_BLUE])):
        table = TABLE_RED if vrf == VRF_RED else TABLE_BLUE
        out = routes(pe, SITE2, table=table)
        other = sids[PE2][VRF_BLUE if vrf == VRF_RED else VRF_RED]
        check(f"{vrf} encapsulation selects only its own remote SID",
              good_sid in out and other not in out, out.strip())
    # Capture the wire UPDATEs and decode the SRv6 L3 Service TLV.
    capture_vpn_updates(sids)


def capture_vpn_updates(sids: dict[str, dict[str, str]]) -> None:
    emit("=== VPNv6 UPDATE WIRE CAPTURE (PREFIX-SID / SRv6 L3 SERVICE) ===")
    PCAP_DIR.mkdir(parents=True, exist_ok=True)
    pcap = "/tmp/h7mv-bgp.pcap"
    de(PE1, f"rm -f {pcap}; nohup tcpdump -i ul0 -s0 -w {pcap} "
            f"'tcp port 179' >/tmp/h7mv-tcpdump.out 2>&1 & echo $! "
            f">/tmp/h7mv-tcpdump.pid; sleep 2")
    # Force a deterministic re-advertisement in both directions.
    vt(PE2, f"clear bgp ipv6 vpn {ULADDR1} soft in")
    vt(PE1, f"clear bgp ipv6 vpn {ULADDR2} soft out")
    vt(PE1, f"clear bgp ipv6 vpn {ULADDR2} soft in")
    vt(PE2, f"clear bgp ipv6 vpn {ULADDR1} soft out")
    time.sleep(5)
    de(PE1, "kill $(cat /tmp/h7mv-tcpdump.pid) 2>/dev/null || true; sleep 1; "
            f"ls -l {pcap}", check=False)
    local = PCAP_DIR / "bgp.pcap"
    subprocess.run(["docker", "cp", f"{PE1}:{pcap}", str(local)], check=True,
                   capture_output=True)
    parsed = parse_pcap_srv6(local)
    emit(f"captured packets={parsed['packets']} "
         f"updates={parsed['updates']} srv6_tlv={parsed['tlv_count']}")
    for direction, count in parsed["directions"].items():
        emit(f"  {direction}: updates={count}")
    emit(f"  captured SID union={sorted(parsed['all_sids'])} "
         f"behaviors={sorted(parsed['all_behaviors'])}")
    expected = {LOC1.rstrip("/64"), LOC2.rstrip("/64")}
    check("VPNv6 UPDATEs were transmitted and received on the wire",
          parsed["updates"] >= 2 and
          parsed["directions"].get("pe1->pe2", 0) > 0 and
          parsed["directions"].get("pe2->pe1", 0) > 0)
    check("SRv6 L3 Service TLV is present in the UPDATEs",
          parsed["tlv_count"] >= 2)
    check("the advertised locators match the configured SRv6 locators",
          expected <= parsed["all_sids"],
          str(sorted(parsed["all_sids"])))
    check("the advertised endpoint behavior is End.DT6 (18)",
          18 in parsed["all_behaviors"], str(sorted(parsed["all_behaviors"])))


def parse_pcap_srv6(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 24:
        return {"packets": 0, "updates": 0, "tlv_count": 0,
                "directions": {}, "all_sids": set(), "all_behaviors": set()}
    magic = struct.unpack_from("<I", data, 0)[0]
    endian = "<" if magic in (0xa1b2c3d4, 0xa1b23c4d) else ">"
    offset = 24
    packets = 0
    updates = 0
    tlv_count = 0
    directions: dict[str, int] = {"pe1->pe2": 0, "pe2->pe1": 0}
    all_sids: set[str] = set()
    all_behaviors: set[int] = set()

    sig = bytes.fromhex("c028250500220001001e00")
    while offset + 16 <= len(data):
        _, _, incl, _ = struct.unpack_from(endian + "IIII", data, offset)
        offset += 16
        if incl > len(data) - offset:
            break
        pkt = data[offset:offset + incl]
        offset += incl
        packets += 1
        if len(pkt) < 14 + 40 + 20 or pkt[12:14] != b"\x86\xdd":
            continue
        ip = pkt[14:]
        if ip[6] != 6:  # TCP
            continue
        src = ip_address_str(ip[8:24])
        dst = ip_address_str(ip[24:40])
        if src not in (ULADDR1, ULADDR2) or dst not in (ULADDR1, ULADDR2):
            continue
        tcp_off = (ip[40 + 12] >> 4) * 4
        bgp = ip[40 + tcp_off:]
        if len(bgp) < 19:
            continue
        # BGP message type is the second byte after the 16-byte marker.
        if bgp[18] != 2:  # UPDATE
            continue
        updates += 1
        direction = "pe1->pe2" if src == ULADDR1 else "pe2->pe1"
        directions[direction] += 1
        pos = 0
        while True:
            pos = bgp.find(sig, pos)
            if pos < 0:
                break
            sid_start = pos + len(sig)
            sid_bytes = bgp[sid_start:sid_start + 16]
            if len(sid_bytes) == 16:
                sid = ip_address_str(sid_bytes)
                beh_off = sid_start + 17
                beh = struct.unpack_from(">H", bgp, beh_off)[0] if len(bgp) >= beh_off + 2 else -1
                all_sids.add(sid)
                all_behaviors.add(beh)
                tlv_count += 1
            pos += len(sig)
    return {"packets": packets, "updates": updates, "tlv_count": tlv_count,
            "directions": directions, "all_sids": all_sids,
            "all_behaviors": all_behaviors}


def ip_address_str(raw: bytes) -> str:
    import ipaddress
    return str(ipaddress.IPv6Address(raw))


SERVER = """import socket, threading, sys, time
addr, tport, uport, log, marker = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
open(log, 'w').close()
def note(kind, data, peer):
    with open(log, 'a') as f:
        f.write('%s %s %s from %s\\n' % (marker, kind, data, peer))
def tcp():
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((addr, tport)); s.listen(1)
    c, a = s.accept(); d = c.recv(4096)
    note('TCP', d.decode(errors='replace'), a[0])
    c.sendall(b'TCP-ACK'); c.close(); s.close()
def udp():
    s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((addr, uport))
    d, a = s.recvfrom(4096)
    note('UDP', d.decode(errors='replace'), a[0])
    s.sendto(b'UDP-ACK', a); s.close()
threading.Thread(target=tcp, daemon=True).start()
threading.Thread(target=udp, daemon=True).start()
time.sleep(90)
"""

CLIENT = """import socket, sys
addr, tport, uport, marker = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
s = socket.create_connection((addr, tport), timeout=10)
s.sendall((marker + '-TCP').encode()); a = s.recv(64); s.close()
assert a == b'TCP-ACK', a
u = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM); u.settimeout(10)
u.sendto((marker + '-UDP').encode(), (addr, uport)); a, _ = u.recvfrom(64); u.close()
assert a == b'UDP-ACK', a
print(marker + ' TCP_ACK UDP_ACK')
"""


def install_dataplane_helpers() -> None:
    for name in (PE1, PE2):
        for filename, text in (("h7mv-srv.py", SERVER), ("h7mv-cli.py", CLIENT)):
            local = Path(f"/tmp/{name}-{filename}")
            local.write_text(text)
            subprocess.run(["docker", "cp", str(local),
                            f"{name}:/tmp/{filename}"], check=True,
                           capture_output=True)


def restart_servers(pe: str, site_host: str) -> None:
    de(pe, "pkill -f '^python3 /tmp/h7mv-srv.py' 2>/dev/null || true; sleep 1")
    for tag, vrf in (("r", VRF_RED), ("b", VRF_BLUE)):
        de(pe, f"rm -f /tmp/h7mv-srv-{tag}.log; "
               f"ip netns exec c{tag} nohup python3 /tmp/h7mv-srv.py "
               f"{site_host} {TCP_PORT} {UDP_PORT} "
               f"/tmp/h7mv-srv-{tag}.log {tag.upper()} "
               f">/tmp/h7mv-srv-{tag}.out 2>&1 &")
    time.sleep(2)


def service_delivery(pe_client: str, site_host: str, tag: str,
                     label: str) -> tuple[bool, str]:
    out = de(pe_client, f"ip netns exec c{tag} python3 /tmp/h7mv-cli.py "
                        f"{site_host} {TCP_PORT} {UDP_PORT} {label}",
             check=False)[1]
    return ("TCP_ACK UDP_ACK" in out, out.strip())


def srv_log(pe: str, tag: str) -> str:
    return de(pe, f"cat /tmp/h7mv-srv-{tag}.log 2>/dev/null || true",
              check=False, quiet=True)[1]


def test_data_plane(sids: dict[str, dict[str, str]]) -> None:
    emit("=== BIDIRECTIONAL TCP/UDP THROUGH BOTH SERVICES ===")
    install_dataplane_helpers()
    # PE1 servers, PE2 clients: forward direction.
    restart_servers(PE1, SITE1_HOST)
    for tag, vrf, sid in (("r", VRF_RED, sids[PE2][VRF_RED]),
                          ("b", VRF_BLUE, sids[PE2][VRF_BLUE])):
        ok, out = service_delivery(PE2, SITE1_HOST, tag, f"FWD-{tag.upper()}")
        log = srv_log(PE1, tag)
        check(f"PE2 {vrf} to PE1 {vrf} TCP and UDP delivery",
              ok and f"{tag.upper()} TCP FWD-{tag.upper()}-TCP" in log and
              f"{tag.upper()} UDP FWD-{tag.upper()}-UDP" in log,
              (out + " | " + log.strip()).replace("\n", " | "))
    # PE2 servers, PE1 clients: reverse direction.
    restart_servers(PE2, SITE2_HOST)
    for tag, vrf in (("r", VRF_RED), ("b", VRF_BLUE)):
        ok, out = service_delivery(PE1, SITE2_HOST, tag, f"REV-{tag.upper()}")
        log = srv_log(PE2, tag)
        check(f"PE1 {vrf} to PE2 {vrf} TCP and UDP delivery",
              ok and f"{tag.upper()} TCP REV-{tag.upper()}-TCP" in log and
              f"{tag.upper()} UDP REV-{tag.upper()}-UDP" in log,
              (out + " | " + log.strip()).replace("\n", " | "))


def withdraw_vpn_export(name: str, vrf: str) -> None:
    vt(name, "configure terminal", f"router bgp {AS2 if name == PE2 else AS1} "
       f"vrf {vrf}", "address-family ipv6 unicast",
       "no redistribute connected", "end")


def restore_vpn_export(name: str, vrf: str) -> None:
    vt(name, "configure terminal", f"router bgp {AS2 if name == PE2 else AS1} "
       f"vrf {vrf}", "address-family ipv6 unicast",
       "redistribute connected", "end")


def test_withdrawal_restore(sids: dict[str, dict[str, str]]) -> None:
    emit("=== SERVICE WITHDRAWAL, NON-DELIVERY AND RESTORATION ===")
    # A fresh red server remains available for the post-restore check.
    restart_servers(PE1, SITE1_HOST)
    withdraw_vpn_export(PE2, VRF_RED)
    gone = wait_until(lambda: not routes(PE1, SITE2, table=TABLE_RED).strip(), 60)
    check("red withdrawal removes the remote route from PE1", gone)
    ok, out = service_delivery(PE2, SITE1_HOST, "r", "WITHDRAWN-RED")
    check("red service is not delivered after withdrawal", not ok, out)
    ok, out = service_delivery(PE2, SITE1_HOST, "b", "BLUE-STILL-UP")
    log = srv_log(PE1, "b")
    check("blue service remains isolated and delivered after red withdrawal",
          ok and "B TCP BLUE-STILL-UP-TCP" in log and
          "B UDP BLUE-STILL-UP-UDP" in log,
          (out + " | " + log.strip()).replace("\n", " | "))
    restore_vpn_export(PE2, VRF_RED)
    back = wait_until(lambda: router_has_route(
        PE1, SITE2, table=TABLE_RED, needle=sids[PE2][VRF_RED]), 60)
    check("red restoration reinstalls the dynamic encapsulation", back,
          routes(PE1, SITE2, table=TABLE_RED).strip())
    restart_servers(PE1, SITE1_HOST)
    ok, out = service_delivery(PE2, SITE1_HOST, "r", "RESTORED-RED")
    log = srv_log(PE1, "r")
    check("red service delivery recovers after restoration",
          ok and "R TCP RESTORED-RED-TCP" in log and
          "R UDP RESTORED-RED-UDP" in log,
          (out + " | " + log.strip()).replace("\n", " | "))


def restart_bgpd(name: str) -> None:
    de(name, "kill $(cat /run/frr/bgpd.pid) 2>/dev/null || true; sleep 2; "
            "/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api "
            "-u root -g root -f /etc/frr/bgpd.conf --log stdout "
            "</dev/null >/tmp/frrlog/bgpd-restart.out 2>&1; sleep 3")


def test_restart(sids_before: dict[str, dict[str, str]]) -> None:
    emit("=== FRR bgpd RESTART AND SERVICE RECONVERGENCE ===")
    restart_bgpd(PE2)
    ok = wait_until(lambda: "Established" in vt(PE2, "show bgp ipv6 unicast summary")
                    or "00:00:" in vt(PE2, "show bgp ipv6 unicast summary"), 90)
    check("PE2 bgpd restart re-establishes the BGP session", ok)
    ok = wait_until(lambda: router_has_route(
        PE1, SITE2, table=TABLE_RED, needle="proto bgp") and
        router_has_route(PE1, SITE2, table=TABLE_BLUE, needle="proto bgp"), 90)
    check("dynamic remote encapsulation returns after PE2 bgpd restart", ok)
    sids_after = {PE1: parse_sids(PE1), PE2: parse_sids(PE2)}
    check("service SIDs are reallocated and installed after PE2 restart",
          set(sids_after[PE2]) == {VRF_RED, VRF_BLUE},
          str(sids_after[PE2]))
    restart_servers(PE1, SITE1_HOST)
    for tag, vrf in (("r", VRF_RED), ("b", VRF_BLUE)):
        ok, out = service_delivery(PE2, SITE1_HOST, tag, f"RESTART-{tag.upper()}")
        log = srv_log(PE1, tag)
        check(f"{vrf} TCP and UDP delivery after PE2 restart",
              ok and f"{tag.upper()} TCP RESTART-{tag.upper()}-TCP" in log and
              f"{tag.upper()} UDP RESTART-{tag.upper()}-UDP" in log,
              (out + " | " + log.strip()).replace("\n", " | "))
    # Restart the other PE too and verify the reverse direction.
    restart_bgpd(PE1)
    ok = wait_until(lambda: "Established" in vt(PE1, "show bgp ipv6 unicast summary")
                    or "00:00:" in vt(PE1, "show bgp ipv6 unicast summary"), 90)
    check("PE1 bgpd restart re-establishes the BGP session", ok)
    restart_servers(PE2, SITE2_HOST)
    for tag, vrf in (("r", VRF_RED), ("b", VRF_BLUE)):
        ok, out = service_delivery(PE1, SITE2_HOST, tag, f"RESTART-REV-{tag.upper()}")
        log = srv_log(PE2, tag)
        check(f"{vrf} reverse TCP and UDP delivery after PE1 restart",
              ok and f"{tag.upper()} TCP RESTART-REV-{tag.upper()}-TCP" in log and
              f"{tag.upper()} UDP RESTART-REV-{tag.upper()}-UDP" in log,
              (out + " | " + log.strip()).replace("\n", " | "))


def record_snapshot() -> None:
    emit("=== FINAL CONTROL-PLANE AND DATAPLANE SNAPSHOT ===")
    for name in (PE1, PE2):
        emit(f"--- {name} daemons ---")
        emit(vt(name, "show daemons").strip())
        emit(f"--- {name} SRv6 SIDs ---")
        emit(vt(name, "show segment-routing srv6 sid").strip())
        emit(f"--- {name} SRv6 locator ---")
        emit(vt(name, "show segment-routing srv6 locator").strip())
        emit(f"--- {name} seg6local routes ---")
        emit(de(name, "ip -6 route show | grep seg6local", check=False,
                quiet=True)[1].strip())
        for table in (TABLE_RED, TABLE_BLUE):
            emit(f"--- {name} table {table} ---")
            emit(routes(name, table=table).strip())
        emit(f"--- {name} VPNv6 summary ---")
        emit(vt(name, "show bgp ipv6 vpn summary").strip())


def test_cleanup_state() -> None:
    emit("=== DISPOSABLE LAB CLEANUP ===")
    cleanup()
    _, out = sh("docker ps -a --format '{{.Names}}' | grep '^h7mv-' || true",
                check=False, quiet=True)
    check("no disposable containers remain", not out.strip(), out.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default=str(EVIDENCE))
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    if not image_present():
        print(f"missing container image {IMAGE}", file=sys.stderr)
        return 2
    cleanup()
    try:
        emit(f"H7 modern RFC 9252 positive control ({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
        emit(f"host_kernel={os.uname().release}")
        emit(f"image={IMAGE}")
        _, image_id = sh(f"docker image inspect --format '{{{{.Id}}}}' {IMAGE}",
                         quiet=True)
        emit(f"image_id={image_id.strip()}")
        create_topology()
        write_configs()
        start_daemons()
        test_topology()
        sids = test_sid_allocation()
        test_vpn_update_and_import(sids)
        test_data_plane(sids)
        test_withdrawal_restore(sids)
        test_restart(sids)
        record_snapshot()
        test_cleanup_state()
    finally:
        if args.keep:
            emit("preserving containers for inspection (--keep)")
        else:
            cleanup()
    bad = [n for n, ok, _ in RESULTS if not ok]
    emit(f"H7MODERN_RESULT pass={len(RESULTS) - len(bad)} fail={len(bad)}")
    ev = Path(args.evidence)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(LOG) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
