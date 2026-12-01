#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Reproduce the old H4-F negative-receiver missing-output signature.

This is a root-cause reproduction, not a qualification run.  It starts the
legacy-style background receiver with a deliberate startup delay, drives the
PTB and unreachable cases, and shows that the old 14-second collector can see
an empty file while the receiver later records TIMEOUT and the independent
ICMPv6 controls pass.

The H4 Malta initramfs must already be built; this driver does not rebuild it.
"""
from __future__ import annotations

import argparse
import importlib.util
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "h4_rehearsal", REPO / "scripts" / "h4" / "run-rehearsal.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


def delayed_recv(delay: int, ns: str, port: int, tmo: int, tag: str) -> None:
    cmd = (f"sh -c 'sleep {delay}; exec sh /test/h4-legacy.sh recv "
           f"{ns} {port} {tmo}'")
    r.guest_bg(cmd, f"/tmp/h4/{tag}.out")


def late_read(tag: str, seconds: int = 12) -> tuple[float | None, str]:
    start = time.time()
    while time.time() - start < seconds:
        _, out = r.guest(f"cat /tmp/h4/{tag}.out 2>/dev/null", timeout=60)
        if "TIMEOUT" in out or "RECEIVED" in out:
            return time.time() - start, out
        time.sleep(1)
    return None, ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=int, default=12,
                        help="receiver startup delay in seconds (default 12)")
    args = parser.parse_args()
    delay = max(1, args.delay)
    r.WORK.mkdir(parents=True, exist_ok=True)
    r.LOG_FILE = open(r.WORK / "recv-delay-repro.log", "wb")
    print(f"RECV_DELAY_REPRO delay={delay}", flush=True)
    observed: list[bool] = []
    try:
        r.setup_host()
        r.start_guest()
        r.setup_guest()

        # PTB with a delayed receiver start.
        tag = f"delay-ptb-{delay}"
        r.guest("ip link set h4e1i mtu 1280")
        delayed_recv(delay, "h4e1", 5920, 5, tag)
        sniff = r.host_sniff("h4j1", "h4j1s", f"h4-{tag}", 8, 2)
        time.sleep(1)
        sent = r.host_send("h4j1", r.SVC1, 5920, f"h4-{tag}",
                           size=1300, mtu=1400)
        t0 = time.time()
        out = r.guest_recv_out(tag)
        poll_s = time.time() - t0
        cap = r.host_stop(sniff)
        missing = "TIMEOUT" not in out
        print(f"DELAY_PTB send={sent.strip()!r} poll_s={poll_s:.1f} "
              f"timeout_in_poll={'TIMEOUT' in out} "
              f"type2={'ICMPV6 type=2' in cap}", flush=True)
        late_dt, late = late_read(tag)
        print(f"DELAY_PTB late_timeout_after_s={late_dt} "
              f"late={late.strip()[-80:]!r}", flush=True)
        observed.append(missing and late_dt is not None)
        r.guest("ip link set h4e1i mtu 1500")

        # Unreachable with a delayed receiver start.
        tag = f"delay-unr-{delay}"
        r.guest("sh /test/h4-legacy.sh unreach-on", timeout=30)
        r.host_ok(f"ip netns exec h4j0 ip -6 route replace {r.SVC1}/128 "
                  f"encap seg6 mode encap segs {r.SID4} dev h4j0u proto 99")
        delayed_recv(delay, "h4e1", 5921, 5, tag)
        sniff = r.host_sniff("h4j1", "h4j1s", f"h4-{tag}", 8, 2)
        time.sleep(1)
        sent = r.host_send("h4j1", r.SVC1, 5921, f"h4-{tag}")
        t0 = time.time()
        out = r.guest_recv_out(tag)
        poll_s = time.time() - t0
        cap = r.host_stop(sniff)
        missing = "TIMEOUT" not in out
        print(f"DELAY_UNR send={sent.strip()!r} poll_s={poll_s:.1f} "
              f"timeout_in_poll={'TIMEOUT' in out} "
              f"type1={'ICMPV6 type=1' in cap}", flush=True)
        late_dt, late = late_read(tag)
        print(f"DELAY_UNR late_timeout_after_s={late_dt} "
              f"late={late.strip()[-80:]!r}", flush=True)
        observed.append(missing and late_dt is not None)
        r.host_ok(f"ip netns exec h4j0 ip -6 route replace {r.SVC1}/128 "
                  f"encap seg6 mode encap segs {r.SID1} dev h4j0u proto 99")
        r.guest("sh /test/h4-legacy.sh unreach-off", timeout=30)
    finally:
        try:
            r.cleanup()
        finally:
            r.LOG_FILE.close()
    print(f"H4F_DELAY_REPRO reproduced={all(observed)}", flush=True)
    return 0 if all(observed) else 1


if __name__ == "__main__":
    raise SystemExit(main())
