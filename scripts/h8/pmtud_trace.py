#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8-III: trace the exact H8-II PMTUD failing path.

Reuses ``pmtud_lab.py``'s condition-A topology (the recorded failing
path) unmodified, keeps the containers alive, and observes the headend
while a single oversized DF probe is in flight.

Records, for the 1400-byte probe and for a fitting 1200-byte control:
  * the headend egress capture, unfiltered by size, decoded to show
    whether the encapsulated packet is emitted, fragmented, or absent;
  * the decapsulating PE's capture;
  * per-namespace IPv6/ICMPv6 counters;
  * kernel function execution, via bpftrace kprobes on the host.

The point is to replace the earlier source-level hypothesis with
recorded execution facts.
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

sys.argv = [sys.argv[0]]           # make pmtud_lab default to condition A
import pmtud_lab as L  # noqa: E402  (module body only defines the topology)

EVIDENCE = Path("manifests/h8-iii/evidence/h8ii-pmtud-trace.log")
RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []
TRACE = Path("/tmp/h8iii/trace.txt")
COUNTERS = ("Ip6FragFails", "Ip6FragCreates", "Ip6ReasmReqds", "Ip6ReasmOKs",
            "Ip6OutNoRoutes", "Icmp6OutPktTooBigs", "Icmp6InPktTooBigs",
            "Icmp6OutErrors")

BPFTRACE = r"""
BEGIN { printf("bpftrace start\n"); }
kprobe:ip6_forward {
  printf("H ip6_forward len=%d ifindex=%d ignore_df=%d\n",
         ((struct sk_buff *)arg0)->len,
         ((struct sk_buff *)arg0)->dev->ifindex,
         ((struct sk_buff *)arg0)->ignore_df);
}
kprobe:seg6_do_srh_encap {
  printf("H seg6_encap_in len=%d\n", ((struct sk_buff *)arg0)->len);
}
kretprobe:seg6_do_srh_encap { printf("H seg6_encap_ret=%d\n", retval); }
kprobe:ip6_fragment {
  printf("H ip6_fragment_in len=%d ifindex=%d ignore_df=%d\n",
         ((struct sk_buff *)arg2)->len,
         ((struct sk_buff *)arg2)->dev->ifindex,
         ((struct sk_buff *)arg2)->ignore_df);
}
kretprobe:ip6_fragment { printf("H ip6_fragment_ret=%d\n", retval); }
kprobe:icmp6_send {
  printf("H icmp6_send type=%d code=%d skb_len=%d\n",
         arg1, arg2, ((struct sk_buff *)arg0)->len);
}
kprobe:ip6_finish_output2 {
  printf("H finish_output2 len=%d ifindex=%d\n",
         ((struct sk_buff *)arg2)->len,
         ((struct sk_buff *)arg2)->dev->ifindex);
}
"""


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


def decode(name: str, ns_name: str | None, path: str) -> str:
    cmd = (f"tcpdump -r {path} -n -v 2>/dev/null | "
           f"grep -E 'IP6|frag|too big|ICMP6' | head -40 || true")
    return (L.ns(name, ns_name, cmd, check_rc=False)[1] if ns_name
            else L.de(name, cmd, check_rc=False)[1])


def start_trace() -> None:
    TRACE.write_text("")
    L.sh(f"sudo -n nohup timeout 40 bpftrace -e "
         f"{L.shlex.quote(BPFTRACE)} > {TRACE} 2>&1 < /dev/null &",
         check_rc=False)
    time.sleep(3)


def probe(size: int, label: str) -> dict:
    emit(f"=== PROBE {label} (-s {size}) ===")
    for name, ns_name, ifname, path in (
            (L.GWB, "cli", "c0r", "/tmp/p-c.pcap"),
            (L.GWB, None, "eth0", "/tmp/p-gwb.pcap"),
            (L.GWA, None, "eth0", "/tmp/p-gwa.pcap")):
        L.capture_start(name, ns_name, ifname, path)
    time.sleep(1.5)
    b_gwb, b_gwa = counters(L.GWB), counters(L.GWA)
    out = L.ns(L.GWB, "cli", f"ping6 -M do -s {size} -c 1 -W 3 "
                             f"{L.SERVICE_HOST}", check_rc=False)[1]
    time.sleep(1.0)
    a_gwb, a_gwa = counters(L.GWB), counters(L.GWA)
    for name, ns_name in ((L.GWB, "cli"), (L.GWB, None), (L.GWA, None)):
        L.capture_stop(name, ns_name)
    caps = {
        "client": decode(L.GWB, "cli", "/tmp/p-c.pcap"),
        "gwb": decode(L.GWB, None, "/tmp/p-gwb.pcap"),
        "gwa": decode(L.GWA, None, "/tmp/p-gwa.pcap"),
    }
    emit(f"PING {label}\n{out.strip()}")
    emit(f"GWB_COUNTER_DELTA {delta(b_gwb, a_gwb)}")
    emit(f"GWA_COUNTER_DELTA {delta(b_gwa, a_gwa)}")
    for k, v in caps.items():
        emit(f"CAPTURE_{label}_{k.upper()}\n{v.strip()}")
    delivered = "1 received" in out
    ptb = "packet too big" in caps["client"].lower()
    frag_egress = bool(re.search(r"frag", caps["gwb"], re.I))
    any_egress = bool(re.search(r"IP6", caps["gwb"]))
    reasm_ok = int(re.search(r"Ip6ReasmOKs\+(\d+)",
                             delta(b_gwa, a_gwa)).group(1)) if re.search(
        r"Ip6ReasmOKs\+(\d+)", delta(b_gwa, a_gwa)) else 0
    emit(f"FLAGS {label} delivered={delivered} ptb_client={ptb} "
         f"egress_any={any_egress} egress_frag={frag_egress} "
         f"gwa_reasm_ok_delta={reasm_ok}")
    return {"label": label, "delivered": delivered, "ptb": ptb,
            "egress_any": any_egress, "egress_frag": frag_egress,
            "reasm": reasm_ok, "caps": caps,
            "gwb_delta": delta(b_gwb, a_gwb), "gwa_delta": delta(b_gwa, a_gwa)}


def main() -> int:
    emit(f"H8-III PMTUD failing-path trace "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host={os.uname().nodename} kernel={os.uname().release}")
    _, d2 = L.sh("timeout 60 python3 scripts/h7/physical_lock.py check",
                 check_rc=False)
    emit(f"D2_GUARD={d2.strip() or 'none'}")
    try:
        L.cleanup()
        L.create_networks()
        L.create_containers()
        L.setup_condition()
        L.route_state()
        start_trace()
        fit = probe(1200, "FIT")
        over = probe(1400, "OVERSIZE")
        time.sleep(1)
        trace = TRACE.read_text()
        emit("BPFTRACE\n" + trace.strip())
    finally:
        L.cleanup()
    emit("=== CLASSIFICATION ===")
    check("the fitting 1200-byte probe delivers", fit["delivered"])
    check("the fitting probe is emitted on the headend egress",
          fit["egress_any"])
    check("the oversized probe does not deliver", not over["delivered"])
    check("the oversized probe produces no ICMPv6 PTB at the sender",
          not over["ptb"])
    check("the headend emits the encapsulated packet for the oversized probe "
          "in some form (whole or fragmented)",
          over["egress_any"], over["gwb_delta"])
    emit(f"OVERSIZE_EGRESS_FRAGMENTED={over['egress_frag']}")
    emit(f"OVERSIZE_GWA_REASSEMBLED={over['reasm']}")
    emit(f"CONTROL_EGRESS_FRAGMENTED={fit['egress_frag']}")
    for line in (f"OVERSIZE_GWB_DELTA {over['gwb_delta']}",
                 f"OVERSIZE_GWA_DELTA {over['gwa_delta']}"):
        emit(line)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H8III_PMTUD_TRACE_RESULT pass={passed} fail={failed}")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text("\n".join(x.rstrip() for x in LOG) + "\n")
    emit(f"EVIDENCE {EVIDENCE}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
