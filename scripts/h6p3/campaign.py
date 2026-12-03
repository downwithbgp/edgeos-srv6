#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H6-P3 targeted native-product closure campaign.

Runs only the remaining H6 gaps on the exact 0.1.8 package: direct
multi-segment forwarding, bidirectional TCP, decoy non-delivery,
service-table isolation, aggregate limiter interaction with multi-segment
traffic, and operational status through configuration and withdrawal.

The H6-P2 harness provides the exclusive topology, watchdog, install/apply,
recovery and teardown. This campaign adds only the targeted checks.
"""
from __future__ import annotations

import importlib.util
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "h6p2_campaign", REPO / "scripts" / "h6p2" / "campaign.py")
camp = importlib.util.module_from_spec(_spec)
sys.modules["h6p2_campaign"] = camp
_spec.loader.exec_module(camp)

SVC1X = "2001:db8:4000::13"
DECOY = "2001:db8:4000::99"
TABLE101_PREFIX = "2001:db8:4e02::/64"
TABLE101_NEXT = "2001:db8:4e02::2"
HOST_TOOLS = REPO / ".work" / "h4" / "host-tools"

H4 = None


def lim():
    return camp.limit_counters(H4)


def jumps():
    return sum(camp.boundary_jump_counts(H4))


def host_udp(ns: str, dest: str, port: int, marker: str,
             size: int = 64):
    return camp.host(
        H4, f"ip netns exec {ns} {HOST_TOOLS}/udp6 send "
            f"{dest} {port} {marker} {size}", timeout=30)


def guest_bg(ns: str, cmd: str, tag: str):
    H4.guest_bg(f"ip netns exec {ns} {cmd}", f"/tmp/h4/{tag}.out")


def guest_out(tag: str) -> str:
    return camp.guest(
        H4, f"cat /tmp/h4/{tag}.out 2>/dev/null", timeout=30)[1]


def config_hash() -> str:
    rc, out = camp.guest(H4, "sha256sum /config/config.boot")
    m = re.search(r"\b[0-9a-f]{64}\b", out)
    return m.group(0) if m else ""


def status_line(label: str) -> dict:
    st = camp.status_json(H4)
    camp.log(
        f"H6P3_STATUS_{label} health={st.get('health')} "
        f"source={st.get('configuration', {}).get('source')} "
        f"disabled={st.get('disabled')} "
        f"sids={st.get('owned_sids')} "
        f"routes={st.get('observed', {}).get('routes_present')}")
    return st


def main() -> int:
    global H4
    H4 = camp.load_h4()
    H4.WORK.mkdir(parents=True, exist_ok=True)
    before = ""
    tcp_failed = False
    try:
        H4.open_session()
        H4.stage_guest()
        stale = camp.WORK / "watchdog.pid"
        if stale.exists():
            pid = stale.read_text().strip()
            if pid:
                camp.guest(H4, f"kill {pid} 2>/dev/null || true")
        camp.arm_watchdog(H4)
        H4.mod.HOST_INVARIANTS.update(H4.initial_ns_snapshot())
        H4.setup_host()
        camp.require(
            H4, f"{H4.guest_env()}{H4.harness_cmd('h6p-prep')}",
            "H6P_TOPOLOGY_PASS", timeout=180)
        before = config_hash()
        camp.log("H6P3_CONFIG_BEFORE " + before)
        camp.install(H4, "0.1.8")
        camp.native_apply(H4, rate=True)
        camp.log("H6P3_APPLY_OK")

        st = status_line("INITIAL")
        if st.get("health") != "ok":
            raise RuntimeError("initial health is not ok")
        if st.get("configuration", {}).get("source") != "active":
            raise RuntimeError("default status source is not active")
        for name in ("status", "routes", "sids", "segment-lists",
                     "firewall", "config"):
            rc, out = camp.guest(
                H4, f"PAGER=cat VYATTA_PAGER=cat {camp.OP_WRAPPER} "
                    f"show srv6 {name} | cat", timeout=120)
            if rc != 0:
                raise RuntimeError(f"show srv6 {name} failed: {out[-500:]}")
            camp.log("H6P3_SHOW_OK " + name)

        # Direct multi-segment forwarding through the H4 host encap route.
        rc, _ = camp.host(
            H4, f"ip -n h4j0 -6 route replace {SVC1X}/128 encap seg6 "
                f"mode encap segs {camp.SIDX},{camp.SID1} dev h4j0u "
                "proto 99", timeout=30)
        if rc != 0:
            raise RuntimeError("cannot install multi-segment host route")
        H4.guest_recv_bg("h4e1", 5601, 10, "h6p3-ms")
        time.sleep(1)
        rc, out = host_udp("h4j1", SVC1X, 5601, "h6p3-ms")
        recv = H4.guest_recv_out("h6p3-ms")
        camp.log(f"H6P3_MULTISEGMENT sent={'SENT' in out} "
                 f"received={'RECEIVED' in recv}")
        if "RECEIVED" not in recv:
            raise RuntimeError("multi-segment datagram not delivered")

        # Bidirectional TCP: client payload plus the server's OK reply.
        # The H4 service-return path needs a test-topology route to the host
        # service address and an accept for the return in the H4 host
        # boundary; the H6 native package boundary remains the policy under
        # test on the router.
        tcp_failed = True
        rc, _ = camp.host(
            H4, f"ip -n h4j0 -6 route replace {camp.SVC1}/128 encap seg6 "
                f"mode encap segs {camp.SID1} dev h4j0u proto 99",
            timeout=30)
        if rc == 0:
            rc, _ = camp.guest(
                H4, f"/sbin/ip -6 route replace 2001:db8:4000::21/128 "
                    f"via {camp.PEER} dev {camp.ERX_UL} proto 197",
                timeout=30)
        if rc == 0:
            rc, _ = camp.host(
                H4, "ip -n h4j0 -6 route replace 2001:db8:4000::21/128 "
                    "dev h4j1i proto 197", timeout=30)
        if rc == 0:
            for cmd in (
                    "ip netns exec h4j0 ip6tables -t mangle -I "
                    "H4_BOUNDARY 1 -i h4j0u -d 2001:db8:4000::21/128 "
                    "-j ACCEPT",
                    "ip netns exec h4j0 ip6tables -I H4_INNER 1 "
                    "-i h4j0u -d 2001:db8:4000::21/128 -j ACCEPT"):
                camp.host(H4, cmd + " 2>/dev/null || true", timeout=30)
            guest_bg("h4e1", "/tmp/h4/bin/tcp6 server 5700 15",
                     "h6p3-tcp")
            time.sleep(1)
            rc, out = camp.host(
                H4, f"ip netns exec h4j1 {HOST_TOOLS}/tcp6 client "
                    f"{camp.SVC1} 5700 h6p3-tcp", timeout=30)
            srv = guest_out("h6p3-tcp")
            tcp_failed = ("TCP_REPLY OK" not in out
                          or "RECEIVED" not in srv)
            camp.log(f"H6P3_TCP client_reply={'TCP_REPLY OK' in out} "
                     f"server_rx={'RECEIVED' in srv} failed={tcp_failed}")
            camp.log("H6P3_TCP_CLIENT " + out.strip()[-300:])
            camp.log("H6P3_TCP_SERVER " + srv.strip()[-300:])
        else:
            camp.log("H6P3_TCP_RETURN_ROUTE_FAIL")

        # Decoy service non-delivery.
        H4.guest_recv_bg("h4decoy", 5701, 6, "h6p3-decoy")
        time.sleep(1)
        camp.inject(H4, camp.SID1, [camp.SID1], inner=DECOY,
                    port=5701, marker="H6P3DECOY")
        decoy = H4.guest_recv_out("h6p3-decoy")
        camp.log("H6P3_DECOY timeout=" + str("TIMEOUT" in decoy))
        if "TIMEOUT" not in decoy:
            raise RuntimeError("decoy namespace received service traffic")

        # Service-table isolation: table 101 reaches h4e2; table 100 does not.
        camp.config_apply(H4, [
            f"set service srv6 service-table 101 route {TABLE101_PREFIX} "
            "device h4e2i",
            f"set service srv6 service-table 101 route {TABLE101_PREFIX} "
            f"via {TABLE101_NEXT}",
            f"set service srv6 local-sid {camp.SID9} behavior end-dt6",
            f"set service srv6 local-sid {camp.SID9} table 101",
            f"set service srv6 local-sid {camp.SID9} device h4a0",
        ], "h6p3-table101")
        st = status_line("TABLE101")
        if st.get("health") != "ok":
            raise RuntimeError("health is not ok after table-101 change")
        H4.guest_recv_bg("h4e2", 5702, 8, "h6p3-table101-ok")
        time.sleep(1)
        camp.inject(H4, camp.SID9, [camp.SID9], inner=TABLE101_NEXT,
                    port=5702, marker="H6P3T101OK")
        ok = H4.guest_recv_out("h6p3-table101-ok")
        camp.log("H6P3_TABLE101_FORWARD received=" +
                 str("RECEIVED" in ok))
        if "RECEIVED" not in ok:
            raise RuntimeError("table-101 SID did not forward")
        H4.guest_recv_bg("h4e2", 5703, 6, "h6p3-table101-bad")
        time.sleep(1)
        camp.inject(H4, camp.SID1, [camp.SID1], inner=TABLE101_NEXT,
                    port=5703, marker="H6P3T101BAD")
        bad = H4.guest_recv_out("h6p3-table101-bad")
        camp.log("H6P3_TABLE101_ISOLATION timeout=" +
                 str("TIMEOUT" in bad))
        if "TIMEOUT" not in bad:
            raise RuntimeError("table 100 leaked table-101 traffic")

        # Aggregate limiter with multi-segment traffic.
        camp.wait_refill()
        a0, d0 = lim()
        j0 = jumps()
        ok, elapsed = camp.offer(
            H4, 60, 0.02, camp.SIDX, [camp.SIDX, camp.SID1], "H6P3MS")
        a1, d1 = lim()
        j1 = jumps()
        camp.log(f"H6P3_LIMIT_MS offered={ok} elapsed={elapsed:.2f} "
                 f"allow={a1-a0} drop={d1-d0} jump={j1-j0}")
        if d1 - d0 <= 0:
            raise RuntimeError("multi-segment limiter did not drop")
        if a1 - a0 + d1 - d0 < ok - 2:
            raise RuntimeError("multi-segment limiter lost accounting")

        # Operational status through withdrawal.
        st = status_line("AFTER_CHANGES")
        camp.config_apply(H4, ["set service srv6 disabled"], "h6p3-disable")
        camp.require(H4, "ip -6 route show table all proto 99 | wc -l", "0")
        st = status_line("DISABLED")
        if st.get("disabled") != 1:
            raise RuntimeError("status did not report disabled")
        camp.config_apply(H4, ["delete service srv6 disabled"], "h6p3-enable")
        st = status_line("REENABLED")
        camp.config_apply(H4, ["delete service srv6"], "h6p3-delete")
        camp.require(H4, "ip -6 route show table all proto 99 | wc -l", "0")
        camp.require(
            H4, f"{camp.IPT} -t mangle -S | grep -q EDGEOS-SRV6 && "
                "echo PRESENT || echo H6_ABSENT", "H6_ABSENT")
        camp.log("H6P3_WITHDRAWAL_OK")

        after = config_hash()
        camp.log(f"H6P3_CONFIG_AFTER {after} match={after == before}")
        if before and after != before:
            raise RuntimeError("config.boot changed during the campaign")
        if tcp_failed:
            camp.log("H6P3_CORE_PARTIAL tcp=failed")
        else:
            camp.log("H6P3_CORE_PASS")
    finally:
        try:
            camp.guest(
                H4, "/sbin/ip -6 route del 2001:db8:4000::21/128 "
                    "proto 197 2>/dev/null || true")
            camp.host(
                H4, "ip -n h4j0 -6 route del 2001:db8:4000::21/128 "
                    "proto 197 2>/dev/null || true")
            camp.host(
                H4, "ip netns exec h4j0 ip6tables -t mangle -D "
                    "H4_BOUNDARY -i h4j0u -d 2001:db8:4000::21/128 "
                    "-j ACCEPT 2>/dev/null || true")
            camp.host(
                H4, "ip netns exec h4j0 ip6tables -D H4_INNER "
                    "-i h4j0u -d 2001:db8:4000::21/128 -j ACCEPT "
                    "2>/dev/null || true")
        except Exception:  # noqa: BLE001
            pass
        try:
            camp.run_recovery(H4)
        except Exception as exc:  # noqa: BLE001
            camp.log("H6P3_RECOVERY_FAILED " + repr(exc))
        try:
            camp.disarm_watchdog(H4)
        except Exception:  # noqa: BLE001
            pass
        try:
            H4.cleanup_all()
        except Exception:  # noqa: BLE001
            pass
        try:
            H4.stop_guest()
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
