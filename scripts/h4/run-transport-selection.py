#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Namespace-confined transport selection: transit-delivery qualification.

Why this test exists
--------------------
Creating a sub-interface successfully does not establish that it can carry the
SRv6 transport.  The transport must deliver frames whose *L3 destination is a
SID* into the experimental namespace.  An SRv6 transit frame is addressed to a
SID (a `seg6local` route), not to the sub-interface's own address, so a
mechanism that dispatches ingress traffic by destination L3 address cannot
deliver it at all.

Topology (disposable namespaces, documentation addresses):

    vxsa (legacy endpoint stand-in)      vxsb (initial-namespace stand-in)
      ul0 2001:db8:9f08::1  --veth--  ul1 2001:db8:9f08::2
      vxa VNI 908                       vxb VNI 908, 2001:db8:9000::2/64
      2001:db8:9000::1/64               FORWARD policy DROP (no forwarding)

    vxsi (experimental namespace)
      c0 = candidate sub-interface, 2001:db8:9000::3/64 nodad

vxsa routes the SID /128 via the candidate's address, so its neighbour
resolution yields the candidate's MAC while the frame's L3 destination stays
the SID.  The counters distinguish transit delivery (`-d SID`), neighbour
multicast and own-address delivery.  Only transit delivery qualifies the
transport.

The reference tree's `ipvlan_handle_mode_l2()` resolves unicast ingress with
`ipvlan_addr_lookup(port, lyr3h, addr_type, true)` on the *destination*
address, so a SID-addressed frame matches no slave and is passed to the parent
stack.  The measurement below is the authoritative check; the source reading
explains it.
"""
from __future__ import annotations

import argparse
import subprocess
import sys

A = "vxsa"
B = "vxsb"
I = "vxsi"
NSLIST = (I, B, A)

UL_A = "2001:db8:9f08::1"
UL_B = "2001:db8:9f08::2"
OV_A = "2001:db8:9000::1"
OV_B = "2001:db8:9000::2"
OV_C = "2001:db8:9000::3"
SID = "2001:db8:9001:200::1"

CANDIDATES = (
    ("ipvlan_l2", "ipvlan", "l2"),
    ("macvlan_bridge", "macvlan", "bridge"),
    ("macvlan_private", "macvlan", "private"),
)

# Selection policy.  The private mode is preferred: it blocks communication
# between the experimental macvlan and the parent's own address, which is the
# strictest confinement available.  A candidate qualifies only if it delivers
# SID-addressed transit frames.
PREFERENCE = ("macvlan_private", "macvlan_bridge", "ipvlan_l2")
RESULTS: list[tuple[str, str, str]] = []


def record(name: str, status: str, detail: str = "") -> None:
    RESULTS.append((name, status, detail))
    print(f"{status}: {name}" + (f" ({detail})" if detail else ""), flush=True)


def expect(name: str, cond: bool, detail: str = "") -> None:
    record(name, "PASS" if cond else "FAIL", detail)


def run(args: list[str], timeout: int = 60):
    return subprocess.run(["sudo", "-n"] + args, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout)


def nsc(netns: str, cmd: str, timeout: int = 60):
    return run(["ip", "netns", "exec", netns, "sh", "-c", cmd], timeout)


def ns_out(netns: str, cmd: str, timeout: int = 60) -> str:
    return nsc(netns, cmd, timeout).stdout.strip()


def cleanup() -> int:
    for name in NSLIST:
        run(["ip", "netns", "del", name])
    listing = run(["ip", "netns", "list"]).stdout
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
    nsc(A, "ip link add vxa type vxlan id 908 "
           f"local {UL_A} remote {UL_B} dev ul0 dstport 4789")
    nsc(A, "ip link set vxa mtu 1430 up")
    nsc(A, f"ip -6 addr add {OV_A}/64 dev vxa nodad")
    nsc(B, "ip link add vxb type vxlan id 908 "
           f"local {UL_B} remote {UL_A} dev ul1 dstport 4789")
    nsc(B, "ip link set vxb mtu 1430 up")
    nsc(B, f"ip -6 addr add {OV_B}/64 dev vxb nodad")
    # Initial-namespace stand-in: no forwarding, default-DROP FORWARD.
    nsc(B, "ip6tables -P FORWARD DROP")
    record("setup", "PASS", "disposable VXLAN transit lab")


def parent_promiscuity() -> str:
    detail = ns_out(B, "ip -d link show vxb")
    toks = detail.split()
    for i, tok in enumerate(toks):
        if tok == "promiscuity" and i + 1 < len(toks):
            return toks[i + 1]
    return "absent"


def counter(netns: str, comment: str) -> int:
    text = ns_out(netns, "ip6tables -t mangle -L PREROUTING -v -n")
    for line in text.splitlines():
        if comment in line:
            try:
                return int(line.split()[0])
            except (ValueError, IndexError):
                return -1
    return -1


def try_candidate(label: str, kind: str, mode: str) -> None:
    print(f"=== CANDIDATE {label} ({kind} {mode})", flush=True)
    run(["ip", "netns", "del", I])
    run(["ip", "netns", "add", I])
    nsc(I, "ip link set lo up")
    nsc(A, f"ip -6 route del {SID}/128")
    nsc(A, "ip -6 neigh flush dev vxa")

    r = nsc(B, f"ip link add link vxb name c0 type {kind} mode {mode}")
    if r.returncode != 0:
        record(f"{label}: create", "FAIL", r.stdout.strip()[:160])
        return
    record(f"{label}: create", "PASS", f"{kind} mode {mode}")
    nsc(I, "echo 1 > /proc/sys/net/ipv6/conf/default/addr_gen_mode")
    nsc(B, "ip link set c0 netns " + I)
    nsc(I, "ip link set c0 addrgenmode none")
    nsc(I, "ip link set c0 mtu 1430 up")
    nsc(I, f"ip -6 addr add {OV_C}/64 dev c0 nodad")

    # Scoped counters: transit (dest = SID), neighbour multicast, own address.
    for comment, dest in (("vxsel-transit", f"{SID}/128"),
                          ("vxsel-mcast", "ff00::/8"),
                          ("vxsel-own", f"{OV_C}/128")):
        nsc(I, "ip6tables -t mangle -A PREROUTING -i c0 -d "
               f"{dest} -m comment --comment {comment} -j ACCEPT")

    promisc_present = parent_promiscuity()
    detail = ns_out(I, "ip -d link show c0")
    cmac = ns_out(I, "cat /sys/class/net/c0/address")
    pmac = ns_out(B, "cat /sys/class/net/vxb/address")
    record(f"{label}: parent promiscuity while present", "OBSERVED",
           promisc_present)
    record(f"{label}: MAC relationship", "OBSERVED",
           "shared" if cmac == pmac else f"distinct ({cmac})")
    expect(f"{label}: no automatic link-local",
           "fe80::" not in ns_out(I, "ip -6 addr show dev c0"),
           "no fe80::/64")
    expect(f"{label}: experimental address unique",
           OV_C in ns_out(I, "ip -6 addr show dev c0"))

    nsc(A, f"ip -6 route add {SID}/128 via {OV_C} dev vxa")
    neigh = ns_out(A, "ip -6 neigh show dev vxa")
    record(f"{label}: endpoint neighbour", "OBSERVED", neigh or "unresolved")
    nsc(A, f"ping -6 -c 3 -W 2 {SID}")
    transit = counter(I, "vxsel-transit")
    mcast = counter(I, "vxsel-mcast")
    own = counter(I, "vxsel-own")
    record(f"{label}: scoped counters", "OBSERVED",
           f"transit={transit} mcast={mcast} own={own}")
    expect(f"{label}: delivers SID-addressed transit frames",
           transit > 0, f"transit={transit}")
    # Ownership/cleanup: removing the candidate restores the parent flag.
    nsc(I, "ip link del c0")
    expect(f"{label}: parent promiscuity restored",
           parent_promiscuity() == "0", parent_promiscuity())
    run(["ip", "netns", "del", I])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", default="",
                        help="run one candidate only")
    args = parser.parse_args()
    rc = cleanup()
    if rc:
        return rc
    try:
        setup()
        for label, kind, mode in CANDIDATES:
            if args.candidate and label != args.candidate:
                continue
            try_candidate(label, kind, mode)
    finally:
        rc = cleanup() or rc
    # Selection rule: the preferred candidate that delivers transit wins.
    selected = None
    for label in PREFERENCE:
        if any(name == f"{label}: delivers SID-addressed transit frames"
               and status == "PASS" for name, status, _ in RESULTS):
            selected = label
            break
    if selected:
        record("selected transport", "PASS", selected)
    else:
        record("selected transport", "FAIL",
               "no candidate delivered SID-addressed transit")
    passed = sum(1 for _, s, _ in RESULTS if s == "PASS")
    failed = sum(1 for _, s, _ in RESULTS if s == "FAIL")
    other = sum(1 for _, s, _ in RESULTS if s not in ("PASS", "FAIL"))
    print(f"VXSEL_RESULT selected={selected} pass={passed} "
          f"fail={failed} other={other}")
    # The rejected candidates' FAIL records are the measurement; success means
    # a transport that delivers SID-addressed transit frames was selected.
    return 0 if selected else 1


if __name__ == "__main__":
    sys.exit(main())
