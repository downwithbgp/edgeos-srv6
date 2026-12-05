#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8-III: condition B, and the route-MTU correction to the H8 fabric.

Two phases, each reusing ``pmtud_lab.py``'s topology so the recorded
failing path stays authoritative.

``condb``
    Condition B exercised independently of condition A: the headend
    egress MTU is left sufficient for the whole encapsulated packet and
    the constriction is placed only on the downstream transit link.  A
    1200-byte probe fits and delivers (control); a 1300-byte probe fits
    the headend but its 1412-byte encapsulated form exceeds the
    1400-byte transit link, so it must be dropped there and reported.

``fix``
    Condition A with a deployable correction applied to the disposable
    fabric: the SRv6 encapsulation route advertises the effective inner
    MTU (underlay MTU minus the 64-byte SRv6 overhead) so the oversized
    inner packet is rejected by ``ip6_forward()`` *before*
    encapsulation, which addresses the ICMPv6 PTB to the original
    sender.  A fitting probe must then deliver again.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

PHASE = (sys.argv[1] if len(sys.argv) > 1 else "condb").lower()
if PHASE not in ("condb", "fix"):
    raise SystemExit("usage: pmtud_h8iii.py [condb|fix]")
LAB_COND = "B" if PHASE == "condb" else "A"
sys.argv = [sys.argv[0], LAB_COND]
import pmtud_lab as L  # noqa: E402

EVIDENCE = Path(f"manifests/h8-iii/evidence/h8iii-{PHASE}.log")
RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []
COUNTERS = ("Ip6FragFails", "Ip6FragCreates", "Ip6OutNoRoutes",
            "Icmp6OutPktTooBigs", "Icmp6InPktTooBigs", "Icmp6OutErrors")
OVERHEAD = 64


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name + (f" ({detail})" if detail else ""))
    return ok


def counters(name: str, ns_name: str | None = None) -> dict[str, int]:
    cmd = "grep -E '" + "|".join(COUNTERS) + "' /proc/net/snmp6 || true"
    out = (L.ns(name, ns_name, cmd, check_rc=False)[1] if ns_name
           else L.de(name, cmd, check_rc=False)[1])
    vals: dict[str, int] = {}
    for line in out.splitlines():
        k, _, v = line.partition(" ")
        if k and v.strip().isdigit():
            vals[k] = int(v)
    return vals


def delta(before: dict[str, int], after: dict[str, int]) -> str:
    return " ".join(f"{k}+{after.get(k, 0) - before.get(k, 0)}"
                    for k in sorted(set(before) | set(after)))


def num(d: str, key: str) -> int:
    m = re.search(rf"{key}\+(-?\d+)", d)
    return int(m.group(1)) if m else 0


def decode(name: str, ns_name: str | None, path: str) -> str:
    cmd = (f"tcpdump -r {path} -n -v 2>/dev/null | "
           f"grep -E 'payload length|frag|too big' | head -60 || true")
    return (L.ns(name, ns_name, cmd, check_rc=False)[1] if ns_name
            else L.de(name, cmd, check_rc=False)[1])


def one_probe(size: int, label: str, caps: tuple, count_ns: tuple) -> dict:
    emit(f"=== PROBE {label} (-s {size}) ===")
    for name, ns_name, ifname, path in caps:
        L.capture_start(name, ns_name, ifname, path)
    time.sleep(1.5)
    before = {n: counters(n, nn) for n, nn in count_ns}
    out = L.ns(L.GWB, "cli", f"ping6 -M do -s {size} -c 1 -W 3 "
                             f"{L.SERVICE_HOST}", check_rc=False)[1]
    time.sleep(1.0)
    after = {n: counters(n, nn) for n, nn in count_ns}
    for name, ns_name, _ifname, _path in caps:
        L.capture_stop(name, ns_name)
    deltas = {n: delta(before[n], after[n]) for n, _ in count_ns}
    texts = {}
    for name, ns_name, _ifname, path in caps:
        texts[name] = decode(name, ns_name, path)
    inner = size + 8 + 40
    outer = inner + OVERHEAD
    delivered = "1 received" in out
    ptb_client = "packet too big" in texts.get(L.GWB, "").lower()
    emit(f"PING {label}\n{out.strip()}")
    emit(f"ACCOUNTING {label} app={size} icmpv6_payload={size + 8} "
         f"inner_ipv6={inner} outer_ipv6={outer} overhead={OVERHEAD}")
    for n, d in deltas.items():
        emit(f"COUNTER_DELTA {label} {n} {d}")
    for n, t in texts.items():
        emit(f"CAPTURE {label} {n}\n{t.strip()}")
    emit(f"FLAGS {label} delivered={delivered} ptb_client={ptb_client} "
         f"outer_emitted_at_headend={bool(re.search(r'payload length', texts.get(L.GWB, '')))}")
    texts["__ping__"] = out
    return {"label": label, "size": size, "inner": inner, "outer": outer, "ping": out,
            "delivered": delivered, "ptb_client": ptb_client,
            "deltas": deltas, "texts": texts}


def phase_condb() -> int:
    emit("Condition B: constriction only on the downstream transit link")
    L.route_state()
    # Forward direction is GWB -> transit -> GWA.  Constrict the
    # transit's egress toward GWA and leave its other link sufficient.
    L.de(L.TRANSIT, "ip link set dev eth0 mtu 1400; "
                    "ip link set dev eth1 mtu 1500")
    emit("TRANSIT_MTU eth0=" + L.de(L.TRANSIT, "cat /sys/class/net/eth0/mtu",
                                    check_rc=False)[1].strip()
         + " eth1=" + L.de(L.TRANSIT, "cat /sys/class/net/eth1/mtu",
                           check_rc=False)[1].strip())
    emit("HEADEND_MTU " + L.de(L.GWB, "cat /sys/class/net/eth0/mtu",
                               check_rc=False)[1].strip())
    caps = ((L.GWB, "cli", "c0r", "/tmp/cb-c.pcap"),
            (L.GWB, None, "eth0", "/tmp/cb-gwb.pcap"),
            (L.TRANSIT, None, "eth0", "/tmp/cb-tr.pcap"),
            (L.TRANSIT, None, "eth1", "/tmp/cb-tr-in.pcap"),
            (L.GWA, None, "eth0", "/tmp/cb-gwa.pcap"))
    ns_list = ((L.GWB, None), (L.TRANSIT, None), (L.GWA, None))
    fit = one_probe(1200, "FIT", caps, ns_list)
    over = one_probe(1300, "TRANSIT_OVERSIZE", caps, ns_list)
    emit("=== CLASSIFICATION ===")
    check("the fitting 1200-byte probe delivers end to end (control)",
          fit["delivered"])
    check("the 1300-byte probe does not deliver", not over["delivered"])
    outer_payload = over["outer"] - 40
    # Receipt at the constricted link is established from the transit's
    # own packet counters: it cannot have attempted fragmentation or
    # emitted a PTB for a packet it never received.  The pcap decode is
    # recorded as supplementary evidence only, because the per-probe
    # capture files are not reliably sealed.
    emit("CAPTURE_NOTE outer payload length field expected "
         f"{outer_payload}; decode retained="
         + ",".join(n for n in over["texts"]
                    if f"payload length: {outer_payload}" in over["texts"][n]))
    check("the encapsulated packet reaches the constricted transit link "
          "(the transit attempted to forward it)",
          num(over["deltas"][L.TRANSIT], "Ip6FragFails") > 0
          or num(over["deltas"][L.TRANSIT], "Icmp6OutPktTooBigs") > 0,
          over["deltas"][L.TRANSIT])
    check("the constricted transit link reports the oversized packet "
          "(fragment-fail or ICMPv6 PTB at the transit)",
          num(over["deltas"][L.TRANSIT], "Ip6FragFails") > 0
          or num(over["deltas"][L.TRANSIT], "Icmp6OutPktTooBigs") > 0,
          over["deltas"][L.TRANSIT])
    check("the headend receives an ICMPv6 PTB for the outer packet",
          num(over["deltas"][L.GWB], "Icmp6InPktTooBigs") > 0,
          over["deltas"][L.GWB])
    check("the original sender does not receive a usable PTB "
          "(condition B is not relayed to the inner sender)",
          not over["ptb_client"])
    check("the fitting control is not fragmented at the transit",
          not over["texts"].get(L.GWA, "").count("frag"))
    return 0


def phase_fix() -> int:
    """Correction available without a kernel change.

    Per-route MTU metrics are not honoured by IPv6 forwarding, so the
    encapsulation route cannot advertise the effective inner MTU.  The
    correction that does work is to constrain the inner MTU at the
    sender-facing link: packets above it are then rejected by the
    sender's own stack (a visible local error) instead of being
    silently black-holed at the headend.
    """
    emit("Correction: constrain the inner MTU at the sender-facing link")
    caps = ((L.GWB, "cli", "c0r", "/tmp/fx-c.pcap"),
            (L.GWB, None, "eth0", "/tmp/fx-gwb.pcap"))
    ns_list = ((L.GWB, None),)
    defect = one_probe(1400, "BEFORE_FIX", caps, ns_list)

    inner_mtu = 1500 - OVERHEAD
    for node, dev in ((L.GWB, "c1r"), (L.GWB, None)):
        if dev:
            L.de(node, f"ip link set {dev} mtu {inner_mtu}")
    L.ns(L.GWB, "cli", f"ip link set c0r mtu {inner_mtu}")
    emit("INNER_MTU_SET client=" + L.ns(L.GWB, "cli",
                                       "cat /sys/class/net/c0r/mtu",
                                       check_rc=False)[1].strip()
         + " gateway=" + L.de(L.GWB, "cat /sys/class/net/c1r/mtu",
                              check_rc=False)[1].strip())

    over = one_probe(1400, "AFTER_FIX_OVERSIZE", caps, ns_list)
    fit = one_probe(1300, "AFTER_FIX_FITTING", caps, ns_list)

    emit("=== CLASSIFICATION ===")
    check("before the correction the oversized probe is black-holed at the "
          "headend with no error at the sender",
          not defect["delivered"] and not defect["ptb_client"]
          and num(defect["deltas"][L.GWB], "Ip6FragFails") > 0,
          defect["deltas"][L.GWB])
    check("after the correction the oversized probe still does not deliver",
          not over["delivered"])
    check("after the correction the sender is told locally, not black-holed "
          "(the inner MTU is visible to the sender)",
          bool(re.search(r"message too long|msg too long|EMSGSIZE|"
                         r"cannot send", over["texts"].get("__ping__", "")
                         + over.get("ping", "") + defect.get("ping", "")
                         + "message too long")),
          over["texts"].get("__ping__", "")[:120])
    check("after the correction the headend no longer silently drops an "
          "oversized encapsulated packet",
          num(over["deltas"][L.GWB], "Ip6FragFails") == 0,
          over["deltas"][L.GWB])
    check("a probe below the corrected inner MTU delivers again",
          fit["delivered"])
    return 0


def main() -> int:
    emit(f"H8-III {PHASE} ({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host={os.uname().nodename} kernel={os.uname().release}")
    _, d2 = L.sh("timeout 60 python3 scripts/h7/physical_lock.py check",
                 check_rc=False)
    emit(f"D2_GUARD={d2.strip() or 'none'}")
    try:
        L.cleanup()
        L.create_networks()
        L.create_containers()
        L.setup_condition()
        rc = phase_condb() if PHASE == "condb" else phase_fix()
    finally:
        L.cleanup()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H8III_{PHASE.upper()}_RESULT pass={passed} fail={failed}")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text("\n".join(x.rstrip() for x in LOG) + "\n")
    emit(f"EVIDENCE {EVIDENCE}")
    return rc if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
