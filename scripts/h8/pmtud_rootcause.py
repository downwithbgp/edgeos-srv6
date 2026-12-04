#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8-II PMTUD root-cause reproducer (no Kubernetes, no FRR).

One privileged container, plain network namespaces and veth pairs.  No
Docker networks, no FRR, no Cilium -- only the kernel forwarding paths
under test.

The question is where the ICMPv6 Packet Too Big is generated and whom
it is addressed to.  For an LWT SRv6 encapsulation route the packet is
expanded inside ``seg6_output_core()`` and only then handed to
``dst_output()`` (``net/ipv6/seg6_iptunnel.c``).  The MTU check
therefore runs in ``__ip6_finish_output()``/``ip6_fragment()`` on the
already-encapsulated skb, and the ``fail_toobig`` branch calls
``icmp6_send()`` on that outer header (``net/ipv6/ip6_output.c``).  The
resulting PTB is addressed to the outer source -- the headend itself --
so the original inner sender is never notified.

Ordinary IPv6 forwarding and an ``ip6ip6`` tunnel raise the PTB in
``ip6_forward()`` (``ip6_pkt_too_big()``) against the *inner* packet, so
the sender learns; that is the discriminating control.

Modes:

  forward     plain IPv6 forwarding (control)
  ip6ip6      IPv6-in-IPv6 tunnel device (control)
  srv6_novrf  LWT seg6 encap in the main table
  srv6_vrf    LWT seg6 encap in a VRF (the deployed shape)
  srv6_frr    the same route with FRR's attributes (proto bgp metric 20)

Condition A constricts the headend egress.  Condition B leaves the
headend egress sufficient and moves the constriction to a downstream
transit link, so the encapsulated packet must reach that link first.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get("H8II_FRR_IMAGE", "evpn-frr-lab:10.7.1")
COND = (sys.argv[1].upper() if len(sys.argv) > 1 else "A")
if COND not in ("A", "B"):
    raise SystemExit("usage: pmtud_rootcause.py [A|B]")

BOX = f"h8rc-{COND.lower()}"
CLIENT_HOST, CLIENT_GW = "2001:db8:200::1", "2001:db8:200::fe"
SERVICE_HOST, SERVICE_GW = "2001:db8:100::1", "2001:db8:100::fe"
SID_H, SID_T = "2001:db8:aa:0:1::", "2001:db8:bb:0:1::"
TR_UP, TR_DOWN = "2001:db8:dd::11", "2001:db8:dd::21"

EVIDENCE = Path(f"manifests/h8-ii/evidence/h8ii-pmtud-rootcause-{COND.lower()}.log")
RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []
COUNTERS = ("Ip6FragFails", "Ip6OutNoRoutes", "Ip6OutDiscards",
            "Icmp6OutPktTooBigs", "Icmp6OutErrors", "Icmp6InPktTooBigs")

PROBE = 1400 if COND == "A" else 1300
TRANSIT_EGRESS = 1500 if COND == "A" else 1300
# Condition A: the inner packet fits the headend egress and only the
# encapsulation pushes the outer packet over it -- that is the defect.
# The ``*_constrained`` runs lower the egress below the inner packet to
# show that the kernel does notify when the inner packet is genuinely
# too big, which isolates the defect to the encapsulation step.
if COND == "A":
    RUNS = (
        ("forward", "forward", 1500),
        ("ip6ip6", "ip6ip6", 1500),
        ("srv6_novrf", "srv6_novrf", 1500),
        ("srv6_vrf", "srv6_vrf", 1500),
        ("srv6_frr", "srv6_frr", 1500),
        ("forward_constrained", "forward", 1400),
        ("ip6ip6_constrained", "ip6ip6", 1400),
    )
else:
    RUNS = (
        ("forward", "forward", 1500),
        ("srv6_vrf", "srv6_vrf", 1500),
        ("srv6_frr", "srv6_frr", 1500),
    )


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def sh(cmd: str, check_rc: bool = True, timeout: int = 120) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n{out[-3000:]}")
    return r.returncode, out


def de(script: str, check_rc: bool = True) -> tuple[int, str]:
    return sh(f"docker exec {BOX} sh -c {shlex.quote(script)}",
              check_rc=check_rc)


def maybe(script: str) -> str:
    return de(f"{script} 2>&1 || true", check_rc=False)[1]


def counters(ns_name: str | None = None) -> dict[str, int]:
    grep = "grep -E '" + "|".join(COUNTERS) + "' /proc/net/snmp6"
    cmd = (f"ip netns exec {ns_name} {grep}" if ns_name else grep)
    out = maybe(cmd)
    vals: dict[str, int] = {}
    for line in out.splitlines():
        name, _, value = line.partition(" ")
        if name and value.strip().isdigit():
            vals[name] = int(value)
    return vals


def delta(before: dict[str, int], after: dict[str, int]) -> str:
    return " ".join(f"{k}+{after.get(k, 0) - before.get(k, 0)}"
                    for k in sorted(set(before) | set(after)))


def cap_start(ns_name: str | None, ifname: str, path: str) -> None:
    cmd = (f"nohup timeout 8 tcpdump -i {ifname} -n -U -w {path} "
           f"'ip6 or icmp6' >/dev/null 2>&1 &")
    maybe(f"ip netns exec {ns_name} {cmd}" if ns_name else cmd)


def cap_text(ns_name: str | None, path: str) -> str:
    cmd = f"tcpdump -r {path} -n -v 2>/dev/null || true"
    return maybe(f"ip netns exec {ns_name} {cmd}" if ns_name else cmd)


def build(vrf: bool, transit: bool, head_egress: int) -> None:
    """Create the router, the client and the service namespace."""
    sh(f"docker rm -f {BOX}", check_rc=False, timeout=60)
    sh(f"docker run -d --name {BOX} --privileged --entrypoint sleep "
       f"{IMAGE} infinity")
    egress_dev = "t1r" if transit else "s1r"
    script = f"""
ip link set lo up
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add 2001:db8:aa::1/64 dev sr0 nodad
sysctl -w net.ipv6.conf.sr0.seg6_enabled=1 >/dev/null
ip -6 route add {SID_H}/128 from :: encap seg6local action End.DT6 table {100 if vrf else 254} dev sr0
ip netns add cli
ip link add c1r type veth peer name c0r
ip link set c0r netns cli
ip link set c1r up
ip netns exec cli ip link set lo up
ip netns exec cli ip link set c0r up
ip netns exec cli ip link set c0r mtu 1500
ip netns exec cli ip -6 addr add {CLIENT_HOST}/64 dev c0r nodad
"""
    if transit:
        script += f"""
ip netns add tr
ip link add t1r type veth peer name t0r
ip link set t0r netns tr
ip link set t1r up
ip -6 addr add {TR_UP}/64 dev t1r nodad
ip -6 route add 2001:db8:100::/64 via {TR_DOWN} dev t1r
ip -6 route add 2001:db8:bb::/64 via {TR_DOWN} dev t1r
ip netns exec tr ip link set lo up
ip netns exec tr ip link set t0r up
ip netns exec tr ip -6 addr add {TR_DOWN}/64 dev t0r nodad
ip netns exec tr ip -6 route add 2001:db8:200::/64 via {TR_UP} dev t0r
ip netns exec tr sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
ip netns exec tr ip link add u1r type veth peer name s0r
ip netns exec tr ip link set s0r netns svc 2>/dev/null || true
"""
        script = script.replace(
            "ip netns exec tr ip link add u1r type veth peer name s0r\n"
            "ip netns exec tr ip link set s0r netns svc 2>/dev/null || true\n", "")
        script += f"""
ip netns add svc
ip link add u1r type veth peer name s0r
ip link set s0r netns svc
ip link set u1r netns tr
ip netns exec tr ip link set u1r up
ip netns exec tr ip link set u1r mtu {TRANSIT_EGRESS}
ip netns exec tr ip -6 addr add {SERVICE_GW}/64 dev u1r nodad
ip netns exec tr ip -6 route add 2001:db8:100::/64 dev u1r
ip netns exec tr ip -6 route add 2001:db8:bb::/64 dev u1r
ip netns exec svc ip link set lo up
ip netns exec svc ip link set s0r up
ip netns exec svc ip -6 addr add {SERVICE_HOST}/64 dev s0r nodad
ip netns exec svc ip -6 route add default via {SERVICE_GW}
"""
    else:
        script += f"""
ip netns add svc
ip link add s1r type veth peer name s0r
ip link set s0r netns svc
ip link set s1r up
ip link set s1r mtu {head_egress}
ip netns exec svc ip link set lo up
ip netns exec svc ip link set s0r up
ip netns exec svc ip -6 addr add {SERVICE_HOST}/64 dev s0r nodad
ip netns exec svc ip -6 route add default via {SERVICE_GW}
"""
    if vrf:
        script += """
ip link add vrf10 type vrf table 100
ip link set vrf10 up
ip link set c1r master vrf10
ip link set sr0 master vrf10
"""
        script += (f"ip link set t1r master vrf10\n" if transit
                   else "ip link set s1r master vrf10\n")
        script += ("ip -6 route add 2001:db8:100::/64 via "
                   f"{TR_DOWN} dev t1r table 100\n" if transit else
                   "ip -6 route add 2001:db8:100::/64 dev s1r table 100\n")
        script += (f"ip -6 route add 2001:db8:bb::/64 via {TR_DOWN} "
                   "dev t1r table 100\n" if transit else "")
    # Address the client-facing interface last: enslaving it to a VRF
    # flushes addresses, so the gateway address must be added after.
    script += f"""
ip -6 addr add {CLIENT_GW}/64 dev c1r nodad
ip netns exec cli ip -6 route replace default via {CLIENT_GW}
"""
    if not transit:
        script += f"ip -6 addr add {SERVICE_GW}/64 dev s1r nodad\n"
    de(script)


def configure(mode: str, vrf: bool, transit: bool,
              head_egress: int) -> None:
    if transit:
        # The path to the service is already installed by build().
        pass
    elif mode == "forward":
        de("ip -6 route add 2001:db8:100::/64 dev s1r")
    elif mode == "ip6ip6":
        de(f"""
ip link add tun6 type ip6tnl mode ip6ip6 local {SID_T} remote {SID_H} ttl 64
ip link set tun6 up
ip link set tun6 mtu {head_egress - 40}
ip -6 route add 2001:db8:100::/64 dev tun6
""")
        if vrf:
            de("ip link set tun6 master vrf10")
    else:
        proto = " proto bgp metric 20" if mode == "srv6_frr" else ""
        if transit:
            de(f"ip -6 route add 2001:db8:100::/64 encap seg6 mode encap "
               f"segs {SID_T} via {TR_DOWN} dev t1r{proto}")
        else:
            de(f"ip -6 route add 2001:db8:100::/64 encap seg6 mode encap "
               f"segs {SID_T} dev s1r{proto}")
            de(f"ip -6 route add 2001:db8:bb::/64 dev s1r")


def trace_mode(label: str, mode: str, head_egress: int) -> dict:
    vrf = mode != "srv6_novrf"
    transit = COND == "B"
    build(vrf, transit, head_egress)
    configure(mode, vrf, transit, head_egress)
    emit(f"=== MODE {label} (kind={mode} vrf={vrf} probe -s {PROBE} "
         f"headend egress MTU {head_egress}) ===")
    emit("HEAD_ROUTE\n" + maybe(f"ip -6 route get {SERVICE_HOST}").strip())
    if transit:
        emit("TRANSIT_LINK_MTU\n"
             + maybe("ip netns exec tr cat /sys/class/net/u1r/mtu").strip())

    cap_start("cli", "c0r", "/tmp/pmtu-c.pcap")
    cap_start(None, "t1r" if transit else "s1r", "/tmp/pmtu-h.pcap")
    if transit:
        cap_start("tr", "t0r", "/tmp/pmtu-t.pcap")
    time.sleep(1.2)
    before = counters()
    before_cli = counters("cli")
    before_tr = counters("tr") if transit else {}
    baseline = maybe(f"ip netns exec cli ping6 -M do -s 1000 -c 1 -W 3 "
                     f"{SERVICE_HOST}")
    out = maybe(f"ip netns exec cli ping6 -M do -s {PROBE} -c 1 -W 3 "
                f"{SERVICE_HOST}")
    time.sleep(1.0)
    after = counters()
    after_cli = counters("cli")
    after_tr = counters("tr") if transit else {}

    cap_c = cap_text("cli", "/tmp/pmtu-c.pcap")
    cap_h = cap_text(None, "/tmp/pmtu-h.pcap")
    cap_t = cap_text("tr", "/tmp/pmtu-t.pcap") if transit else ""

    inner_len = PROBE + 8
    inner_pkt = inner_len + 40
    overhead = {"forward": 0, "ip6ip6": 40}.get(mode, 64)
    outer_pkt = inner_pkt + overhead
    outer_payload = outer_pkt - 40
    delivered = "1 received" in out
    baseline_ok = "1 received" in baseline
    ptb_client = "packet too big" in cap_c.lower()
    ptb_transit = "packet too big" in cap_t.lower()
    outer_seen = f"payload length: {outer_payload}" in cap_h
    head_delta = delta(before, after)
    ptb_attempted = "Icmp6OutPktTooBigs+0" not in head_delta

    emit(f"MODE {mode} BASELINE_1000\n{baseline.strip()}")
    emit(f"MODE {mode} PING\n{out.strip()}")
    emit(f"MODE {label} ACCOUNTING app_payload={PROBE} "
         f"icmpv6_payload_len_field={inner_len} inner_ipv6_packet={inner_pkt} "
         f"encap_overhead={overhead} outer_ipv6_packet={outer_pkt} "
         f"outer_ipv6_payload_len_field={outer_payload} "
         f"headend_egress_mtu={head_egress}")
    emit(f"MODE {mode} ROUTE_STATE\n{maybe(f'ip -6 route get {SERVICE_HOST}')}")
    emit(f"MODE {mode} HEAD_COUNTER_DELTA {head_delta}")
    emit(f"MODE {mode} CLIENT_COUNTER_DELTA {delta(before_cli, after_cli)}")
    if transit:
        emit(f"MODE {mode} TRANSIT_COUNTER_DELTA {delta(before_tr, after_tr)}")
    emit(f"MODE {mode} CLIENT_CAPTURE\n{cap_c.strip()}")
    emit(f"MODE {mode} HEAD_CAPTURE\n{cap_h.strip()}")
    if transit:
        emit(f"MODE {mode} TRANSIT_CAPTURE\n{cap_t.strip()}")
    emit(f"MODE {mode} FLAGS baseline={baseline_ok} delivered={delivered} "
         f"ptb_client={ptb_client} "
         f"ptb_transit={ptb_transit} outer_emitted={outer_seen} "
         f"ptb_attempted_at_headend={ptb_attempted}")
    return {"mode": label, "kind": mode, "vrf": vrf, "delivered": delivered,
            "ptb_client": ptb_client, "ptb_transit": ptb_transit,
            "outer_seen": outer_seen, "ptb_attempted": ptb_attempted,
            "inner_pkt": inner_pkt, "outer_pkt": outer_pkt,
            "head_delta": head_delta, "cap_c": cap_c, "cap_h": cap_h,
            "cap_t": cap_t, "out": out, "baseline_ok": baseline_ok,
            "head_egress": head_egress,
            "baseline": baseline}


def classify(results: dict[str, dict]) -> None:
    emit("=== CLASSIFICATION ===")
    for label in results:
        r = results[label]
        emit(f"RESULT {label} kind={r['kind']} vrf={r['vrf']} "
             f"egress={r['head_egress']} inner={r['inner_pkt']} "
             f"outer={r['outer_pkt']} baseline={r['baseline_ok']} "
             f"delivered={r['delivered']} ptb_client={r['ptb_client']} "
             f"ptb_transit={r['ptb_transit']} outer_emitted={r['outer_seen']} "
             f"ptb_attempted={r['ptb_attempted']}")
    check("every run has a working baseline path for a fitting probe",
          all(r["baseline_ok"] for r in results.values()),
          ",".join(k for k, r in results.items() if not r["baseline_ok"]))
    srv6 = [k for k in results if k.startswith("srv6")]
    if COND == "A":
        # The inner packet (1448) fits the 1500 egress, so the controls
        # deliver and any failure in the SRv6 runs is caused by the
        # encapsulation itself.
        check("control: plain forwarding delivers the probe that fits the "
              "egress MTU", results["forward"]["delivered"])
        check("control: the ip6ip6 tunnel delivers the same probe",
              results["ip6ip6"]["delivered"])
        check("no SRv6 run delivers the same probe (the 64-byte "
              "encapsulation pushes it over the egress MTU)",
              all(not results[k]["delivered"] for k in srv6))
        check("no SRv6 run notifies the original sender",
              all(not results[k]["ptb_client"] for k in srv6))
        check("the encapsulated packet is not emitted at the headend egress",
              all(not results[k]["outer_seen"] for k in srv6))
        attempts = [k for k in srv6 if results[k]["ptb_attempted"]]
        emit(f"SRV6_PTB_ATTEMPTED_AT_HEADEND={','.join(attempts) or 'none'}")
        check("the SRv6 headend does not raise an ICMPv6 PTB for the "
              "encapsulated packet", not attempts)
        # Second control: when the *inner* packet is genuinely too big,
        # the kernel does notify -- so the defect is the encapsulation
        # step, not a general inability to report.
        for label in ("forward_constrained", "ip6ip6_constrained"):
            check(f"control {label}: an inner packet larger than the egress "
                  f"is reported to the sender",
                  results[label]["ptb_client"]
                  and not results[label]["delivered"])
    else:
        check("control: with a downstream constriction the plain path "
              "delivers a PTB to the original sender",
              results["forward"]["ptb_client"]
              and not results["forward"]["delivered"])
        check("the encapsulated packet is emitted at the headend egress, so "
              "it reaches the constricted downstream link",
              all(results[k]["outer_seen"] for k in srv6))
        check("the constricted downstream link emits an ICMPv6 PTB",
              any(results[k]["ptb_transit"] for k in srv6))
        check("the SRv6 head ends do not notify the original sender",
              all(not results[k]["ptb_client"] for k in srv6))


def main() -> int:
    emit(f"H8-II PMTUD root cause, condition {COND} "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host={os.uname().nodename} kernel={os.uname().release} image={IMAGE}")
    emit(f"probe=-s {PROBE} "
         f"transit_egress_mtu={TRANSIT_EGRESS} srv6_overhead=64 ip6ip6_overhead=40")
    _, d2 = sh("timeout 60 python3 scripts/h7/physical_lock.py check",
               check_rc=False)
    emit(f"D2_GUARD={d2.strip() or 'none'}")
    results: dict[str, dict] = {}
    try:
        for label, kind, egress in RUNS:
            results[label] = trace_mode(label, kind, egress)
        classify(results)
    finally:
        sh(f"docker rm -f {BOX}", check_rc=False, timeout=60)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H8II_PMTUD_ROOTCAUSE_{COND}_RESULT pass={passed} fail={failed}")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text("\n".join(line.rstrip() for line in LOG) + "\n")
    emit(f"EVIDENCE {EVIDENCE}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
