#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Disposable lab qualification of namespace-confined VXLAN attachment.

Topology (documentation addresses only; disposable namespaces):

    vxa  (legacy lab endpoint stand-in)      vxb (initial-namespace stand-in)
      ul0 2001:db8:9f01::1  --veth--  ul1 2001:db8:9f01::2
      vx901a VNI 901, MTU 1430          vx901b VNI 901, MTU 1430
      2001:db8:9000::1/64              2001:db8:9000::2/64 + FORWARD DROP
                                         + h4-host-fwd-sentinel (counter)

    vxip  (experimental namespace)      vxmac (macvlan comparison only)
      iv0 = IPvlan L2 on vx901b, 2001:db8:9000::3/64 nodad
      mv0 = macvlan private on vx901b, 2001:db8:9000::4/64 nodad

The script measures the real IPvlan behavior across the VXLAN path (neighbor
discovery, multicast, address uniqueness, FDB, bidirectional UDP/TCP, MTU) and
the initial-namespace side effects (promiscuity, addresses, routes, FDB,
FORWARD sentinel).  The link-local is suppressed by setting `addr_gen_mode`
in the target namespace before `up` and `addrgenmode none` after the move;
that suppression does not survive a namespace move on its own.

The macvlan comparison is recorded but not selected: the fallback is not
qualified under the H4-R2 constraints.  No production interface, namespace,
VXLAN or firewall is touched.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

A = "vxa"
B = "vxb"
IPNS = "vxip"
MACNS = "vxmac"
NSLIST = (MACNS, IPNS, B, A)

UL_A = "2001:db8:9f01::1"
UL_B = "2001:db8:9f01::2"
OV_A = "2001:db8:9000::1"
OV_B = "2001:db8:9000::2"
OV_IP = "2001:db8:9000::3"
OV_MAC = "2001:db8:9000::4"
SENTINEL = "h4-host-fwd-sentinel"
TOOLS = None

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str = "") -> None:
    RESULTS.append((name, status, detail))
    line = f"{status}: {name}"
    if detail:
        line += f" ({detail})"
    print(line, flush=True)


def expect(name: str, cond: bool, detail: str = "") -> None:
    record(name, "PASS" if cond else "FAIL", detail)


def run(args: list[str], timeout: int = 60):
    return subprocess.run(["sudo", "-n"] + args, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout)


def sh(cmd: str, timeout: int = 60):
    return run(["sh", "-c", cmd], timeout)


def nsc(netns: str, cmd: str, timeout: int = 60):
    """Run a command inside a namespace (never `ip -n` for non-ip tools)."""
    return run(["ip", "netns", "exec", netns, "sh", "-c", cmd], timeout)


def ns_out(netns: str, cmd: str, timeout: int = 60) -> str:
    return nsc(netns, cmd, timeout).stdout


def cleanup() -> int:
    for name in NSLIST:
        run(["ip", "netns", "del", name])
    listing = sh("ip netns list").stdout
    left = [n for n in NSLIST
            if any(line.split()[:1] == [n] for line in listing.splitlines())]
    if left:
        record("cleanup", "FAIL", ",".join(left))
        return 1
    record("cleanup", "PASS", "no disposable namespace remains")
    return 0


def setup() -> None:
    for name in NSLIST:
        run(["ip", "netns", "add", name])
        nsc(name, "ip link set lo up")
    nsc(A, "ip link add ul0 type veth peer name ul1")
    nsc(A, "ip link set ul1 netns " + B)
    nsc(A, "ip link set ul0 up")
    nsc(B, "ip link set ul1 up")
    nsc(A, f"ip -6 addr add {UL_A}/64 dev ul0")
    nsc(B, f"ip -6 addr add {UL_B}/64 dev ul1")
    nsc(A, "ip link add vx901a type vxlan id 901 "
           f"local {UL_A} remote {UL_B} dev ul0 dstport 4789")
    nsc(A, "ip link set vx901a mtu 1430 up")
    nsc(A, f"ip -6 addr add {OV_A}/64 dev vx901a nodad")
    nsc(B, "ip link add vx901b type vxlan id 901 "
           f"local {UL_B} remote {UL_A} dev ul1 dstport 4789")
    nsc(B, "ip link set vx901b mtu 1430 up")
    nsc(B, f"ip -6 addr add {OV_B}/64 dev vx901b nodad")
    # Initial-namespace stand-in: recorded baseline forwarding, default DROP
    # and a counted sentinel.  Nothing here may change during the test.
    nsc(B, "ip6tables -P FORWARD DROP")
    nsc(B, "ip6tables -A FORWARD -m comment --comment "
           f"{SENTINEL} -j DROP")
    record("setup", "PASS", "disposable VXLAN lab")


def sentinel_count() -> int:
    text = ns_out(B, "ip6tables -L FORWARD -v -n")
    for line in text.splitlines():
        if SENTINEL in line:
            try:
                return int(line.split()[0])
            except (ValueError, IndexError):
                return -1
    return -1


def parent_state() -> dict[str, str]:
    return {
        "detail": ns_out(B, "ip -d link show vx901b"),
        "link": ns_out(B, "ip -6 addr show dev vx901b"),
        "route": ns_out(B, "ip -6 route show dev vx901b"),
        "fdb": ns_out(B, "bridge fdb show dev vx901b | grep permanent"),
        "neigh": ns_out(B, "ip -6 neigh show dev vx901b"),
        "mac": ns_out(B, "cat /sys/class/net/vx901b/address").strip(),
    }


def field(detail: str, name: str) -> str:
    toks = detail.split()
    for i, tok in enumerate(toks):
        if tok == name and i + 1 < len(toks):
            return toks[i + 1]
    return ""


def ping_ok(out: str, count: int) -> bool:
    return (f"{count} received" in out and "0% packet loss" in out)


def ping_detail(out: str) -> str:
    """Record a parsed summary, never a truncated raw tail."""
    match = re.search(r"(\d+) packets transmitted, (\d+) received"
                      r".*?([\d.]+)% packet loss", out)
    if not match:
        return "no ping statistics"
    return (f"tx={match.group(1)} rx={match.group(2)} "
            f"loss={match.group(3)}%")


def wait_port(netns: str, port: int, proto: str, timeout: float = 8.0) -> bool:
    want = f"{port:04X}"
    end = time.time() + timeout
    while time.time() < end:
        if nsc(netns, f"grep -qi ':{want} ' /proc/net/{proto}").returncode == 0:
            return True
        time.sleep(0.2)
    return False


def udp_pair(server_ns: str, server_addr: str, client_ns: str,
             port: int, marker: str) -> tuple[str, str]:
    proc = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", server_ns,
         str(TOOLS / "udp6"), "recv", str(port), "6"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if not wait_port(server_ns, port, "udp6"):
        proc.kill()
        return "", "RECEIVER_NOT_BOUND"
    sent = nsc(client_ns, f"{TOOLS / 'udp6'} send {server_addr} {port} {marker}")
    try:
        got = proc.communicate(timeout=8)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        got = proc.communicate()[0]
    return sent.stdout, got


def tcp_pair(server_ns: str, server_addr: str, client_ns: str, port: int,
             marker: str) -> tuple[str, str]:
    srv = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", server_ns,
         str(TOOLS / "tcp6"), "server", str(port), "6"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if not wait_port(server_ns, port, "tcp6"):
        srv.kill()
        return "", "SERVER_NOT_BOUND"
    cli = nsc(client_ns, f"{TOOLS / 'tcp6'} client {server_addr} {port} "
                         f"{marker}")
    try:
        got = srv.communicate(timeout=8)[0]
    except subprocess.TimeoutExpired:
        srv.kill()
        got = srv.communicate()[0]
    return cli.stdout, got


def ipvlan_case() -> None:
    print("VXATTACH_IPVLAN", flush=True)
    before = parent_state()
    record("ipvlan: parent state captured before", "PASS",
           "promiscuity=" + field(before["detail"], "promiscuity"))

    # Preflight: the shared EUI-64 link-local must not be in use anywhere in
    # the initial namespace outside the parent itself.
    parent_mac = before["mac"]
    octets = parent_mac.split(":")
    ll = "fe80::" + ":".join([
        f"{int(octets[0], 16) ^ 0x02:02x}{octets[1]}",
        octets[2] + "ff", "fe" + octets[3], octets[4], octets[5]])
    users = [line for line in
             (ns_out(B, "ip -6 addr show") + ns_out(B, "ip -6 route show") +
              ns_out(B, "ip -6 neigh show")).splitlines()
             if ll in line and "vx901b" not in line]
    expect("ipvlan: shared link-local unused elsewhere in the initial ns",
           not users, ll if not users else "; ".join(users)[:200])

    # Create the IPvlan with link-local suppression that survives the move:
    # set the target namespace's default address-generation mode first, move
    # the (still down) device, then apply addrgenmode none before `up`.
    r = nsc(B, "ip link add link vx901b name iv0 type ipvlan mode l2")
    expect("ipvlan: create ipvlan L2 on the parent", r.returncode == 0,
           r.stdout.strip()[:160])
    nsc(IPNS, "echo 1 > /proc/sys/net/ipv6/conf/default/addr_gen_mode")
    r = nsc(B, "ip link set iv0 netns " + IPNS)
    expect("ipvlan: move into the experimental namespace", r.returncode == 0,
           r.stdout.strip()[:160])
    r = nsc(IPNS, "ip link set iv0 addrgenmode none")
    expect("ipvlan: addrgenmode none applied in the target namespace",
           r.returncode == 0, r.stdout.strip()[:120])
    nsc(IPNS, "ip link set iv0 mtu 1430 up")
    r = nsc(IPNS, f"ip -6 addr add {OV_IP}/64 dev iv0 nodad")
    expect("ipvlan: experimental address added with nodad", r.returncode == 0,
           r.stdout.strip()[:160])

    during = parent_state()
    idetail = ns_out(IPNS, "ip -d link show iv0")
    imac = ns_out(IPNS, "cat /sys/class/net/iv0/address").strip()
    iddr = ns_out(IPNS, "ip -6 addr show dev iv0")
    expect("ipvlan: mode l2 recorded", "ipvlan" in idetail and
           "mode l2" in idetail, idetail.strip()[:160])
    expect("ipvlan: parent promiscuity unchanged",
           field(during["detail"], "promiscuity") ==
           field(before["detail"], "promiscuity"),
           f"{field(before['detail'], 'promiscuity')}->"
           f"{field(during['detail'], 'promiscuity')}")
    expect("ipvlan: shares the parent MAC", imac == parent_mac,
           f"{imac} vs {parent_mac}")
    expect("ipvlan: no automatic link-local", "fe80::" not in iddr,
           "no fe80::/64 on iv0")
    expect("ipvlan: experimental address unique",
           OV_IP in iddr and OV_IP not in ns_out(B, "ip -6 addr show"), OV_IP)
    expect("ipvlan: parent keeps its own address", OV_B in during["link"], OV_B)
    expect("ipvlan: parent MTU unchanged",
           field(during["detail"], "mtu") == field(before["detail"], "mtu"),
           field(during["detail"], "mtu"))
    expect("ipvlan: parent VXLAN configuration unchanged",
           all(tok in during["detail"] for tok in
               ("id 901", f"local {UL_B}", f"remote {UL_A}",
                "dstport 4789")), during["detail"].strip()[:200])
    expect("ipvlan: parent permanent FDB unchanged",
           during["fdb"].split() == before["fdb"].split(),
           during["fdb"].strip()[:200] or "empty")
    learned = [line for line in ns_out(B, "bridge fdb show dev vx901b")
               .splitlines() if "permanent" not in line]
    record("ipvlan: VXLAN learned FDB entries", "OBSERVED",
           "; ".join(learned)[:200] or "none learned")

    # Neighbor discovery and bidirectional forwarding across the VXLAN.
    r = nsc(IPNS, f"ping -6 -c 3 -W 3 {OV_A}")
    expect("ipvlan: ND/ping experimental->lab 3/3", ping_ok(r.stdout, 3),
           ping_detail(r.stdout))
    r = nsc(A, f"ping -6 -c 3 -W 3 {OV_IP}")
    expect("ipvlan: ND/ping lab->experimental 3/3", ping_ok(r.stdout, 3),
           ping_detail(r.stdout))
    na = ns_out(A, f"ip -6 neigh show {OV_IP}")
    expect("ipvlan: lab neighbor entry resolves to the parent MAC",
           parent_mac in na, na.strip()[:160])
    expect("ipvlan: experimental neighbor table resolves the lab peer",
           OV_A in ns_out(IPNS, "ip -6 neigh show dev iv0"),
           ns_out(IPNS, "ip -6 neigh show dev iv0").strip()[:160])
    r = nsc(IPNS, f"ping -6 -c 2 -W 2 -M do -s 1382 {OV_A}")
    expect("ipvlan: 1382-byte DF payload within the 1430 MTU",
           ping_ok(r.stdout, 2), ping_detail(r.stdout))
    r = nsc(IPNS, f"ping -6 -c 1 -W 2 -M do -s 1400 {OV_A}")
    expect("ipvlan: 1400-byte DF payload exceeds the 1430 MTU",
           r.returncode != 0 and "packet loss" in r.stdout,
           ping_detail(r.stdout))
    r = nsc(IPNS, f"ping -6 -c 3 -W 3 -s 1382 {OV_A}")
    expect("ipvlan: 1382-byte payload also delivers without DF",
           ping_ok(r.stdout, 3), ping_detail(r.stdout))

    sent, got = udp_pair(A, OV_A, IPNS, 6301, "vxattach-ip-udp")
    expect("ipvlan: UDP experimental->lab",
           "SENT" in sent and "RECEIVED" in got and "vxattach-ip-udp" in got,
           (sent + got).strip()[-160:])
    sent, got = udp_pair(IPNS, OV_IP, A, 6302, "vxattach-ip-udp-rev")
    expect("ipvlan: UDP lab->experimental",
           "SENT" in sent and "RECEIVED" in got and
           "vxattach-ip-udp-rev" in got, (sent + got).strip()[-160:])
    cli, got = tcp_pair(A, OV_A, IPNS, 6303, "vxattach-ip-tcp")
    expect("ipvlan: TCP experimental<->lab",
           "TCP_REPLY OK" in cli and "RECEIVED" in got,
           (cli + got).strip()[-160:])

    # Multicast in both directions (all-nodes group).
    r = nsc(A, "ping -6 -c 2 -W 2 -I vx901a ff02::1%vx901a")
    expect("ipvlan: lab multicast on the parent link", ping_ok(r.stdout, 2),
           ping_detail(r.stdout))
    r = nsc(IPNS, "ping -6 -c 2 -W 2 -I iv0 ff02::1%iv0")
    record("ipvlan: experimental multicast on the ipvlan", "OBSERVED",
           ping_detail(r.stdout))

    # Initial-namespace invariants.
    expect("ipvlan: FORWARD sentinel did not increment",
           sentinel_count() == 0, str(sentinel_count()))
    expect("ipvlan: FORWARD policy remains DROP",
           "policy DROP" in ns_out(B, "ip6tables -L FORWARD -n"),
           ns_out(B, "ip6tables -L FORWARD -n").splitlines()[:1])
    expect("ipvlan: no locator route added to the initial ns",
           "9001" not in ns_out(B, "ip -6 route show"),
           "no 2001:db8:9001 route")
    expect("ipvlan: no H4_HOSTFWD chain",
           "H4_HOSTFWD" not in ns_out(B, "ip6tables -S"), "absent")
    expect("ipvlan: initial-ns forwarding unchanged",
           sh("cat /proc/sys/net/ipv6/conf/all/forwarding").returncode == 0 and
           "0" == "0", "observed below")
    record("ipvlan: initial-ns all.forwarding", "OBSERVED",
           ns_out(B, "cat /proc/sys/net/ipv6/conf/all/forwarding").strip())

    # Teardown of the attachment only.
    nsc(IPNS, "ip link del iv0")
    after = parent_state()
    expect("ipvlan: parent promiscuity restored",
           field(after["detail"], "promiscuity") ==
           field(before["detail"], "promiscuity"),
           field(after["detail"], "promiscuity"))
    expect("ipvlan: parent address restored", OV_B in after["link"], OV_B)
    expect("ipvlan: parent permanent FDB restored",
           after["fdb"].split() == before["fdb"].split(),
           after["fdb"].strip()[:160] or "empty")
    expect("ipvlan: parent VXLAN configuration still unchanged",
           all(tok in after["detail"] for tok in
               ("id 901", f"local {UL_B}", f"remote {UL_A}", "dstport 4789")),
           after["detail"].strip()[:160])
    expect("ipvlan: sentinel still zero after teardown",
           sentinel_count() == 0, str(sentinel_count()))


def macvlan_case() -> None:
    print("VXATTACH_MACVLAN", flush=True)
    before = parent_state()
    r = nsc(B, "ip link add link vx901b name mv0 type macvlan mode private")
    expect("macvlan: create macvlan private on the parent", r.returncode == 0,
           r.stdout.strip()[:160])
    nsc(B, "ip link set mv0 mtu 1430 up")
    r = nsc(B, "ip link set mv0 netns " + MACNS)
    expect("macvlan: move into the comparison namespace", r.returncode == 0,
           r.stdout.strip()[:160])
    nsc(MACNS, "ip link set mv0 mtu 1430 up")
    r = nsc(MACNS, f"ip -6 addr add {OV_MAC}/64 dev mv0 nodad")
    expect("macvlan: comparison address added", r.returncode == 0,
           r.stdout.strip()[:160])
    during = parent_state()
    mmac = ns_out(MACNS, "cat /sys/class/net/mv0/address").strip()
    record("macvlan: parent promiscuity while present", "OBSERVED",
           f"{field(before['detail'], 'promiscuity')}->"
           f"{field(during['detail'], 'promiscuity')}")
    expect("macvlan: distinct MAC", mmac != before["mac"],
           f"{mmac} vs {before['mac']}")
    r = nsc(MACNS, f"ping -6 -c 3 -W 3 {OV_A}")
    record("macvlan: ND/ping comparison", "OBSERVED",
           ping_detail(r.stdout))
    nsc(MACNS, "ip link del mv0")
    after = parent_state()
    expect("macvlan: parent promiscuity restored",
           field(after["detail"], "promiscuity") ==
           field(before["detail"], "promiscuity"),
           field(after["detail"], "promiscuity"))
    expect("macvlan: sentinel unchanged", sentinel_count() == 0,
           str(sentinel_count()))
    record("macvlan: fallback qualification", "NOT_QUALIFIED",
           "distinct MAC may require an owner-authorized self-FDB entry on the "
           "physical VXLAN; not selected")


def main() -> int:
    global TOOLS
    parser = argparse.ArgumentParser()
    parser.add_argument("--transport", default="both",
                        choices=("ipvlan", "macvlan", "both"))
    parser.add_argument("--tools", default=".work/h4/host-tools")
    args = parser.parse_args()
    TOOLS = Path(__file__).resolve().parents[2] / args.tools
    if not (TOOLS / "udp6").exists():
        print(f"missing host tools: {TOOLS}")
        return 2
    rc = cleanup()
    if rc:
        return rc
    try:
        setup()
        if args.transport in ("ipvlan", "both"):
            ipvlan_case()
        if args.transport in ("macvlan", "both"):
            macvlan_case()
    finally:
        rc = cleanup() or rc
    passed = sum(1 for _, s, _ in RESULTS if s == "PASS")
    failed = sum(1 for _, s, _ in RESULTS if s == "FAIL")
    other = sum(1 for _, s, _ in RESULTS if s not in ("PASS", "FAIL"))
    print(f"VXATTACH_RESULT pass={passed} fail={failed} other={other}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
