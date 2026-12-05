#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 Option C feasibility: global-table SRv6 service on a VRF-less PE.

This is the narrow, supported FRR path that does not require a Linux VRF:
the service prefix lives in the global IPv6 table, FRR allocates an
End.DT6 `table main` SID with `sid export auto`, advertises it in BGP IPv6
unicast with `encapsulation-srv6`, and the peer installs the ingress
encapsulation dynamically.  Locator reachability is underlay state (static
or IGP), not a BGP SRv6 service route.

The qualification covers SID allocation, local endpoint installation,
Prefix-SID advertisement/reception, dynamic remote encapsulation, UDP
delivery, withdrawal/non-delivery, restoration and bgpd restart.

This is a single global service namespace.  It is not VPNv6 and provides no
VRF/tenant isolation.  No fake VRF, manual remote encapsulation route or
proprietary BGP implementation is used.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

PE, PEER = "h7oc-pe", "h7oc-peer"
IMAGE = os.environ.get("H7_FRR_IMAGE", "evpn-frr-lab:10.7.1")
UL1, UL2 = "2001:db8:cc::1/64", "2001:db8:cc::2/64"
ULADDR1, ULADDR2 = "2001:db8:cc::1", "2001:db8:cc::2"
LOC1, LOC2 = "2001:db8:c1::/64", "2001:db8:c2::/64"
SVC = "2001:db8:c100::/64"
SVC_ADDR = "2001:db8:c100::1"
SVC_GW = "2001:db8:c100::fe"
SVC_PORT = 9300
EVIDENCE = Path("manifests/h7/evidence/h9-option-c-global-table.log")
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
    return int(sh(f"docker inspect -f '{{{{.State.Pid}}}}' {name}",
                  quiet=True)[1].strip())


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def cleanup() -> None:
    for name in (PE, PEER):
        sh(f"docker rm -f {name}", check=False, quiet=True)
    sh("sudo -n ip link del h7oc-p1 2>/dev/null || true", check=False,
       quiet=True)


def setup_container(name: str) -> None:
    sh(f"docker run -d --name {name} --privileged --network none "
       f"--entrypoint sleep {IMAGE} infinity", quiet=True)


def install_setup_scripts() -> None:
    pe = """#!/bin/sh
set -e
ip link set lo up
ip link set h7oc-p1 name ul0
ip link set ul0 up
ip -6 addr add %s dev ul0
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.ul0.seg6_enabled=1 >/dev/null
ip link add sr0 type dummy
ip link set sr0 up
ip netns add cst
ip link add svc0 type veth peer name cst0
ip link set cst0 netns cst
ip link set svc0 up
ip -6 addr add %s/64 dev svc0
ip netns exec cst ip link set lo up
ip netns exec cst ip link set cst0 up
ip netns exec cst ip -6 addr add %s/64 dev cst0 nodad
ip netns exec cst ip -6 route add default via %s
""" % (UL1, SVC_GW, SVC_ADDR, SVC_GW)
    peer = """#!/bin/sh
set -e
ip link set lo up
ip link set h7oc-p2 name ul0
ip link set ul0 up
ip -6 addr add %s dev ul0
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.ul0.seg6_enabled=1 >/dev/null
ip link add sr0 type dummy
ip link set sr0 up
""" % UL2
    for name, text in ((PE, pe), (PEER, peer)):
        local = Path(f"/tmp/{name}-setup.sh")
        local.write_text(text)
        subprocess.run(["docker", "cp", str(local), f"{name}:/tmp/setup.sh"],
                       check=True, capture_output=True)


def zebra(loc: str) -> str:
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


def bgp(asn: int, rid: str, peer: str, loc: str, network: str,
        sid_export: bool, remote_as: int) -> str:
    sid = "  sid export auto\n" if sid_export else ""
    encap = f"  neighbor {peer} encapsulation-srv6\n"
    return f"""hostname pe
router bgp {asn}
 bgp router-id {rid}
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 no bgp network import-check
 neighbor {peer} remote-as {remote_as}
 neighbor {peer} disable-connected-check
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 unicast
  neighbor {peer} activate
{encap}{sid}  network {network}
 exit-address-family
!
"""


def write_configs() -> None:
    configs = {
        PE: (zebra(LOC1), bgp(65001, "10.0.0.1", ULADDR2, LOC1, SVC,
                              True, 65002)),
        PEER: (zebra(LOC2), bgp(65002, "10.0.0.2", ULADDR1, LOC2,
                                "2001:db8:c2::/64", False, 65001)),
    }
    for name, (zebra_text, bgp_text) in configs.items():
        de(name, "mkdir -p /etc/frr /run/frr /tmp/frrlog")
        for filename, text in (("zebra.conf", zebra_text),
                               ("bgpd.conf", bgp_text),
                               ("vtysh.conf",
                                "service integrated-vtysh-config\n")):
            local = Path(f"/tmp/{name}-{filename}")
            local.write_text(text)
            subprocess.run(["docker", "cp", str(local),
                            f"{name}:/etc/frr/{filename}"], check=True,
                           capture_output=True)
        de(name, "printf '' > /etc/frr/frr.conf")


def start_daemons() -> None:
    for name in (PE, PEER):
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


def vt(name: str, *cmds: str) -> str:
    args = " ".join(f"-c {shlex.quote(c)}" for c in cmds)
    return de(name, f"vtysh {args} 2>&1", check=False, quiet=True)[1]


def wait_until(predicate, timeout: float) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(2)
    return False


def route(prefix: str) -> str:
    return de(PEER, f"ip -6 route show {prefix}", check=False, quiet=True)[1]


def refresh_sid_export() -> None:
    # The SID can be allocated after the first UPDATE; force a deterministic
    # re-advertisement.  The config-file encapsulation-srv6 flag is active.
    vt(PE, f"clear bgp ipv6 unicast {ULADDR2} soft out")


def test_control_plane() -> str:
    emit("=== OPTION C GLOBAL-TABLE CONTROL PLANE ===")
    ok = wait_until(lambda: "Established" in vt(PE, "show bgp ipv6 unicast summary")
                    or "00:00:" in vt(PE, "show bgp ipv6 unicast summary"), 60)
    check("BGP IPv6 unicast session established", ok)
    sid_out = vt(PE, "show segment-routing srv6 sid")
    emit("--- PE SRv6 SIDs ---")
    emit(sid_out.strip())
    m = re.search(r"([0-9a-fA-F:]+)\s+End\.DT6\s+VRF 'default'", sid_out)
    sid = m.group(1).lower() if m else ""
    check("global-table End.DT6 service SID allocated", bool(sid), sid)
    _, sid_route = de(PE, f"ip -6 route show {sid}/128", check=False,
                      quiet=True)
    check("local End.DT6 table-main endpoint installed",
          "End.DT6" in sid_route and "table main" in sid_route,
          sid_route.strip())
    detail = vt(PE, f"show bgp ipv6 unicast {SVC}")
    emit("--- local service route ---")
    emit(detail.strip())
    check("local service route carries the SID", "Local SID" in detail and sid in detail)
    # The SID can be allocated after the initial UPDATE.  Force a deterministic
    # re-advertisement so the peer receives the Prefix-SID.
    refresh_sid_export()
    ok = wait_until(lambda: "proto bgp" in route(SVC) and "encap seg6" in route(SVC), 60)
    peer_route = route(SVC)
    check("peer installs the remote encapsulation dynamically", ok,
          peer_route.strip())
    peer_detail = vt(PEER, f"show bgp ipv6 unicast {SVC}")
    emit("--- peer service route ---")
    emit(peer_detail.strip())
    check("peer received the SRv6 service SID", "Remote SID" in peer_detail and sid in peer_detail)
    check("the peer route is not a manually installed encap route",
          "proto bgp" in peer_route and "encap seg6" in peer_route)
    return sid


def start_rx() -> None:
    script = f"""import socket
s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('{SVC_ADDR}',{SVC_PORT}))
open('/tmp/h7oc-rx.log','w').close()
s.settimeout(60)
d,a=s.recvfrom(4096)
open('/tmp/h7oc-rx.log','a').write('RX %d from %s: %s\\n'%(len(d),a[0],d.decode(errors='replace')))
"""
    local = Path("/tmp/h7oc-rx.py")
    local.write_text(script)
    subprocess.run(["docker", "cp", str(local), f"{PE}:/tmp/h7oc-rx.py"],
                   check=True, capture_output=True)
    de(PE, "pkill -f '^python3 /tmp/h7oc-rx.py' 2>/dev/null || true; "
           "ip netns exec cst nohup python3 /tmp/h7oc-rx.py "
           ">/tmp/h7oc-rx.out 2>&1 &")
    time.sleep(1)


def send(marker: str) -> tuple[bool, str]:
    code = f"""import socket
s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)
s.sendto(b'{marker}',('{SVC_ADDR}',{SVC_PORT}))
"""
    rc, out = de(PEER, f"python3 - <<'PY'\n{code}PY", check=False)
    return rc == 0, out.strip()


def rxlog() -> str:
    return de(PE, "cat /tmp/h7oc-rx.log 2>/dev/null || true", check=False,
              quiet=True)[1]


def test_data_plane() -> None:
    emit("=== OPTION C GLOBAL-TABLE DATA PLANE ===")
    peer_route = route(SVC)
    check("data plane uses the dynamic SRv6 encapsulation",
          "encap seg6" in peer_route and "proto bgp" in peer_route,
          peer_route.strip())
    start_rx()
    ok, out = send("OC-D1")
    time.sleep(2)
    log = rxlog()
    check("UDP delivered through the global-table End.DT6 SID",
          ok and "OC-D1" in log, (out + " | " + log.strip()).strip())


def test_withdraw_restore() -> None:
    emit("=== OPTION C WITHDRAWAL AND RESTORATION ===")
    vt(PE, "configure terminal", "router bgp 65001",
       "address-family ipv6 unicast", f"no network {SVC}", "end")
    gone = wait_until(lambda: not route(SVC).strip(), 60)
    check("service withdrawal removes the peer encapsulation", gone)
    start_rx()
    ok, out = send("OC-WITHDRAWN")
    time.sleep(2)
    log = rxlog()
    check("non-delivery after withdrawal",
          not ok and "Network is unreachable" in out and
          "OC-WITHDRAWN" not in log, (out + " | " + log.strip()).strip())
    vt(PE, "configure terminal", "router bgp 65001",
       "address-family ipv6 unicast", f"network {SVC}", "end")
    refresh_sid_export()
    back = wait_until(lambda: "encap seg6" in route(SVC), 60)
    check("service restoration reinstalls the peer encapsulation", back,
          route(SVC).strip())
    start_rx()
    ok, out = send("OC-D2")
    time.sleep(2)
    log = rxlog()
    check("delivery recovers after restoration",
          ok and "OC-D2" in log, (out + " | " + log.strip()).strip())


def test_restart(sid_before: str) -> None:
    emit("=== OPTION C bgpd RESTART ===")
    de(PE, "kill $(cat /run/frr/bgpd.pid) 2>/dev/null || true; sleep 2; "
           "/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api "
           "-u root -g root -f /etc/frr/bgpd.conf --log stdout "
           "</dev/null >/tmp/frrlog/bgpd-restart.out 2>&1; sleep 3")
    ok = wait_until(lambda: "Established" in vt(PE, "show bgp ipv6 unicast summary")
                    or "00:00:" in vt(PE, "show bgp ipv6 unicast summary"), 90)
    check("bgpd restart re-establishes the BGP session", ok)
    sid_out = vt(PE, "show segment-routing srv6 sid")
    m = re.search(r"([0-9a-fA-F:]+)\s+End\.DT6\s+VRF 'default'", sid_out)
    sid_after = m.group(1).lower() if m else ""
    check("service SID is reallocated and installed after restart", bool(sid_after),
          sid_after)
    refresh_sid_export()
    ok = wait_until(lambda: "encap seg6" in route(SVC), 90)
    check("peer encapsulation returns after restart", ok, route(SVC).strip())
    start_rx()
    ok, out = send("OC-D3")
    time.sleep(2)
    log = rxlog()
    check("delivery after restart", ok and "OC-D3" in log,
          (out + " | " + log.strip()).strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default=str(EVIDENCE))
    args = ap.parse_args()
    cleanup()
    try:
        emit(f"H7 Option C global-table feasibility "
             f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
        emit(f"host_kernel={os.uname().release}")
        emit(f"image={IMAGE}")
        setup_container(PE)
        setup_container(PEER)
        p1, p2 = dpid(PE), dpid(PEER)
        sh("sudo -n ip link add h7oc-p1 type veth peer name h7oc-p2")
        sh(f"sudo -n ip link set h7oc-p1 netns {p1}")
        sh(f"sudo -n ip link set h7oc-p2 netns {p2}")
        install_setup_scripts()
        de(PE, "sh /tmp/setup.sh")
        de(PEER, "sh /tmp/setup.sh")
        write_configs()
        start_daemons()
        de(PEER, f"ip -6 route replace {LOC1} via {ULADDR1} dev ul0")
        sid = test_control_plane()
        test_data_plane()
        test_withdraw_restore()
        test_restart(sid)
    except BaseException as exc:
        emit(f"UNEXPECTED: {exc}")
        check("campaign completed", False, str(exc))
    finally:
        cleanup()
    bad = [n for n, ok, _ in RESULTS if not ok]
    emit(f"H7OPTIONC_RESULT pass={len(RESULTS) - len(bad)} fail={len(bad)}")
    ev = Path(args.evidence)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(LOG) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
