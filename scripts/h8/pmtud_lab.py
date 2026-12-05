#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8-II PMTUD root-cause lab (independent of Cilium).

Condition A: the SRv6 headend encapsulates an inner packet whose outer
size exceeds its own egress MTU.

Condition B: the headend's egress MTU is sufficient, but a downstream
transit link is smaller; the transit must send ICMPv6 PTB to the
headend, and the headend must notify the original sender.

The lab uses static SRv6 SIDs and routes so the kernel/LWT behavior is
isolated from Cilium and FRR.  Each condition runs in disposable
containers and records packet captures, route/MTU state and the ping
outcome.

Evidence output is never written to the committed historical evidence
directory.  A default run creates a unique directory under the system
temporary directory; ``--out DIR`` selects an explicit directory and
``--run-id ID`` names a unique run below the temporary run root.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get("H8II_FRR_IMAGE", "evpn-frr-lab:10.7.1")
HISTORICAL_EVIDENCE_DIR = REPO / "manifests/h8-ii/evidence"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="H8 PMTUD root-cause lab (disposable, namespace-only).")
    parser.add_argument("condition", nargs="?", default="A", type=str.upper,
                        choices=("A", "B"),
                        help="condition to exercise (default: A)")
    parser.add_argument("--out", type=Path, default=None,
                        help="explicit output directory for the evidence log")
    parser.add_argument("--run-id", default=None,
                        help="unique run identity; creates a run subdirectory")
    parser.add_argument("--dry-run", action="store_true",
                        help="write the evidence log without starting the "
                             "disposable topology")
    return parser.parse_args(argv)


ARGS = parse_args()
COND = ARGS.condition
GWA = f"h8pmtud-{COND.lower()}-gwa"
GWB = f"h8pmtud-{COND.lower()}-gwb"
TRANSIT = f"h8pmtud-{COND.lower()}-transit"
NET_A = f"h8pmtud-{COND.lower()}-ff"
NET_B = f"h8pmtud-{COND.lower()}-fe"
GWA_UL = "2001:db8:dd::11"
GWB_A_UL = "2001:db8:dd::12"
TRANSIT_FF = "2001:db8:dd::21"
TRANSIT_FE = "2001:db8:de::21"
GWB_B_UL = "2001:db8:de::2"
LOC_A, LOC_B = "2001:db8:a1::/64", "2001:db8:b1::/64"
LOC_A_ADDR, LOC_B_ADDR = "2001:db8:a1::1", "2001:db8:b1::1"
SID_A, SID_B = "2001:db8:a1:0:1::", "2001:db8:b1:0:1::"
SERVICE, SERVICE_GW, SERVICE_HOST = ("2001:db8:100::/64",
                                     "2001:db8:100::fe", "2001:db8:100::1")
CLIENT, CLIENT_GW, CLIENT_HOST = ("2001:db8:200::/64",
                                  "2001:db8:200::fe", "2001:db8:200::1")
RESULTS: list[tuple[str, bool, str]] = []
PINGS: dict[int, str] = {}
LOG: list[str] = []


def evidence_path() -> Path:
    """Resolve a writable evidence path, never the committed history."""
    if ARGS.out is not None:
        root = ARGS.out
    elif ARGS.run_id:
        root = Path(tempfile.gettempdir()) / "h8-pmtud-runs"
    else:
        root = Path(tempfile.mkdtemp(prefix=f"h8-pmtud-{COND.lower()}-"))
    if ARGS.run_id:
        root = root / ARGS.run_id
    path = (root / f"h8ii-pmtud-{COND.lower()}.log").resolve()
    historical = HISTORICAL_EVIDENCE_DIR.resolve()
    if path == historical or historical in path.parents:
        raise SystemExit(
            f"refusing to write {path}: committed historical evidence is "
            "immutable; use --out with a new directory or --run-id")
    return path


def write_evidence(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(x.rstrip() for x in LOG) + "\n")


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


def de(name: str, script: str, check_rc: bool = True, timeout: int = 120) -> tuple[int, str]:
    return sh(f"docker exec {name} sh -c {shlex.quote(script)}",
              check_rc=check_rc, timeout=timeout)


def ns(name: str, ns_name: str, script: str, check_rc: bool = True) -> tuple[int, str]:
    return de(name, f"ip netns exec {ns_name} sh -c {shlex.quote(script)}",
              check_rc=check_rc)


def dpid(name: str) -> int:
    _, out = sh(f"docker inspect -f '{{{{.State.Pid}}}}' {name}", check_rc=True)
    return int(out.strip())


def cleanup() -> None:
    for name in (GWA, GWB, TRANSIT):
        sh(f"docker rm -f {name}", check_rc=False, timeout=60)
    for net in (NET_A, NET_B):
        sh(f"docker network rm {net}", check_rc=False, timeout=60)
    for ifname in ("h8pmtud-a", "h8pmtud-b"):
        sh(f"sudo -n ip link del {ifname} 2>/dev/null || true", check_rc=False)


def create_networks() -> None:
    for net in (NET_A, NET_B):
        sh(f"docker network rm {net}", check_rc=False, timeout=30)
    sh(f"docker network create --ipv6 --subnet 2001:db8:dd::/64 {NET_A}")
    if COND == "B":
        sh(f"docker network create --ipv6 --subnet 2001:db8:de::/64 {NET_B}")


def create_containers() -> None:
    sh(f"docker run -d --name {GWA} --privileged --network {NET_A} "
       f"--ip6 {GWA_UL} --entrypoint sleep {IMAGE} infinity")
    sh(f"docker run -d --name {GWB} --privileged --network "
       f"{NET_A if COND == 'A' else NET_B} --ip6 "
       f"{GWB_A_UL if COND == 'A' else GWB_B_UL} --entrypoint sleep "
       f"{IMAGE} infinity")
    if COND == "B":
        sh(f"docker run -d --name {TRANSIT} --privileged --network {NET_A} "
           f"--ip6 {TRANSIT_FF} --entrypoint sleep {IMAGE} infinity")
        sh(f"docker network connect --ip6 {TRANSIT_FE} {NET_B} {TRANSIT}")


def base(name: str, underlay: str) -> None:
    de(name, f"""
ip link set lo up
sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true
ip link add vrf10 type vrf table 100
ip link set vrf10 up
ip link set eth0 up
ip -6 addr add {underlay}/64 dev eth0 nodad
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {LOC_A_ADDR if name == GWA else LOC_B_ADDR}/64 dev sr0 nodad
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.eth0.seg6_enabled=1 >/dev/null
""")


def setup_gwa(peer: str) -> None:
    base(GWA, GWA_UL)
    de(GWA, f"""
ip netns add svc
ip link add svc0 type veth peer name sc0
ip link set sc0 netns svc
ip link set svc0 master vrf10
ip link set svc0 up
ip -6 addr add {SERVICE_GW}/64 dev svc0 nodad
ip netns exec svc ip link set lo up
ip netns exec svc ip link set sc0 up
ip netns exec svc ip -6 addr add {SERVICE_HOST}/64 dev sc0 nodad
ip netns exec svc ip -6 route add default via {SERVICE_GW}
ip -6 route add {SID_A}/128 encap seg6local action End.DT6 table 100 dev sr0
ip -6 route add {SID_B}/128 via {peer} dev eth0
ip -6 route add {CLIENT} encap seg6 mode encap segs {SID_B} via {peer} dev eth0 table 100
""")


def setup_gwb(peer: str) -> None:
    base(GWB, GWB_A_UL if COND == "A" else GWB_B_UL)
    de(GWB, f"""
ip netns add cli
ip link add c1r type veth peer name c0r
ip link set c0r netns cli
ip link set c1r master vrf10
ip link set c1r up
ip -6 addr add {CLIENT_GW}/64 dev c1r nodad
ip netns exec cli ip link set lo up
ip netns exec cli ip link set c0r up
ip netns exec cli ip -6 addr add {CLIENT_HOST}/64 dev c0r nodad
ip netns exec cli ip -6 route add default via {CLIENT_GW}
ip -6 route add {SID_B}/128 encap seg6local action End.DT6 table 100 dev sr0
ip -6 route add {SID_A}/128 via {peer} dev eth0
ip -6 route add {SERVICE} encap seg6 mode encap segs {SID_A} via {peer} dev eth0 table 100
""")


def setup_transit() -> None:
    de(TRANSIT, f"""
ip link set lo up
ip link set eth0 up
ip link set eth1 up
ip -6 addr add {TRANSIT_FF}/64 dev eth0 nodad
ip -6 addr add {TRANSIT_FE}/64 dev eth1 nodad
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
ip link set dev eth0 mtu 1500
ip link set dev eth1 mtu 1400
ip -6 route add {SID_A}/128 via {GWA_UL} dev eth0
ip -6 route add {SID_B}/128 via {GWB_B_UL} dev eth1
""")


def capture_start(name: str, ns_name: str | None, ifname: str, out: str) -> None:
    if ns_name:
        ns(name, ns_name, f"nohup timeout 20 tcpdump -i {ifname} -n -U -w {out} "
                          "'ip6 or icmp6' 2>/dev/null &", check_rc=False)
    else:
        de(name, f"nohup timeout 20 tcpdump -i {ifname} -n -U -w {out} "
                  "'ip6 or icmp6' 2>/dev/null &", check_rc=False)


def capture_stop(name: str, ns_name: str | None = None) -> None:
    if ns_name:
        ns(name, ns_name, "pkill -TERM -x tcpdump 2>/dev/null || true",
           check_rc=False)
    else:
        de(name, "pkill -TERM -x tcpdump 2>/dev/null || true", check_rc=False)


def capture_text(name: str, ns_name: str | None, path: str) -> str:
    cmd = f"tcpdump -r {path} -n -v 2>/dev/null || true"
    if ns_name:
        return ns(name, ns_name, cmd, check_rc=False)[1]
    return de(name, cmd, check_rc=False)[1]


def setup_condition() -> None:
    if COND == "A":
        setup_gwa(GWB_A_UL)
        setup_gwb(GWA_UL)
    else:
        setup_gwa(TRANSIT_FF)
        setup_gwb(TRANSIT_FE)
        setup_transit()


def route_state() -> None:
    emit("=== ROUTE/MTU STATE ===")
    for label, name, ns_name, cmd in (
            ("GWA_SID", GWA, None, f"ip -6 route get {SID_A}"),
            ("GWA_SERVICE", GWA, None, f"ip -6 route get {SERVICE_HOST}"),
            ("GWB_SID", GWB, None, f"ip -6 route get {SID_A}"),
            ("CLIENT_SERVICE", GWB, "cli", f"ip -6 route get {SERVICE_HOST}"),
            ("CLIENT_MTU", GWB, "cli", f"ip -6 route show cache {SERVICE_HOST}"),
            ("GWB_ENCAP", GWB, None, f"ip -6 route show table 100 {SERVICE}"),
            ("GWA_ENCAP", GWA, None, f"ip -6 route show table 100 {CLIENT}")):
        _, out = (ns(name, ns_name, cmd, check_rc=False) if ns_name
                  else de(name, cmd, check_rc=False))
        emit(f"{label}\n{out.strip()}")
    for label, name, ifname in (("GWA", GWA, "eth0"),
                                ("GWB", GWB, "eth0"),
                                ("TRANSIT_FF", TRANSIT, "eth0"),
                                ("TRANSIT_FE", TRANSIT, "eth1")):
        if name == TRANSIT and COND == "A":
            continue
        _, out = de(name, f"ip -d link show dev {ifname} "
                          f"| grep -E 'mtu|gso|gro|tso' || true",
                    check_rc=False)
        emit(f"LINK_{label}\n{out.strip()}")


def run_sizes() -> None:
    emit("=== SIZES AND CAPTURES ===")
    # Start captures on the client, headend, transit and decap PE.
    capture_start(GWB, "cli", "c0r", "/tmp/pmtud-client.pcap")
    capture_start(GWB, None, "eth0", "/tmp/pmtud-gwb.pcap")
    capture_start(GWA, None, "eth0", "/tmp/pmtud-gwa.pcap")
    if COND == "B":
        capture_start(TRANSIT, None, "eth1", "/tmp/pmtud-transit-fe.pcap")
        capture_start(TRANSIT, None, "eth0", "/tmp/pmtud-transit-ff.pcap")
    time.sleep(2)
    for size in (1200, 1400):
        _, out = ns(GWB, "cli", f"ping6 -M do -s {size} -c 1 -W 3 "
                                f"{SERVICE_HOST}", check_rc=False)
        PINGS[size] = out
        emit(f"PING_{size}\n{out.strip()}")
    time.sleep(1)
    for name, ns_name, path, label in (
            (GWB, "cli", "/tmp/pmtud-client.pcap", "CLIENT"),
            (GWB, None, "/tmp/pmtud-gwb.pcap", "GWB"),
            (GWA, None, "/tmp/pmtud-gwa.pcap", "GWA")):
        capture_stop(name, ns_name)
        emit(f"CAPTURE_{label}\n" + capture_text(name, ns_name, path).strip())
    if COND == "B":
        for ifname, label in (("eth1", "TRANSIT_FE"), ("eth0", "TRANSIT_FF")):
            capture_stop(TRANSIT)
            emit(f"CAPTURE_{label}\n" +
                 capture_text(TRANSIT, None,
                              f"/tmp/pmtud-transit-{'fe' if ifname == 'eth1' else 'ff'}.pcap").strip())


def classify() -> None:
    cap_client = capture_text(GWB, "cli", "/tmp/pmtud-client.pcap")
    cap_gwb = capture_text(GWB, None, "/tmp/pmtud-gwb.pcap")
    cap_gwa = capture_text(GWA, None, "/tmp/pmtud-gwa.pcap")
    ptb_client = "packet too big" in cap_client.lower()
    ptb_gwb = "packet too big" in cap_gwb.lower()
    # The 1400-byte probe has a 1408-byte inner ICMPv6 payload; with the
    # 64-byte SRv6 overhead the outer payload length is 1472 (1512 total).
    outer_1400 = "payload length: 1472" in (cap_gwb + cap_gwa)
    ping_1200 = PINGS.get(1200, "")
    ping_1400 = PINGS.get(1400, "")
    fitting_ok = ("1 received" in ping_1200 or "0% packet loss" in ping_1200)
    oversized_dropped = ("0 received" in ping_1400 or
                         "100% packet loss" in ping_1400)
    emit("=== CLASSIFICATION ===")
    emit(f"CLIENT_PTB={ptb_client} GWB_PTB={ptb_gwb} "
         f"OUTER_1400={outer_1400}")
    check("the fitting 1200-byte DF probe delivers", fitting_ok)
    check("the oversized 1400-byte DF probe does not deliver",
          oversized_dropped)
    if COND == "B":
        check("condition B is not independently evaluable: the headend "
              "drops before the transit", not outer_1400)
    else:
        check("the oversized outer packet is not emitted (headend drop)",
              not outer_1400)
    check("an ICMPv6 PTB is observed at the client", ptb_client)


def main() -> int:
    out = evidence_path()
    emit(f"H8-II PMTUD condition {COND} "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host={os.uname().nodename} kernel={os.uname().release} image={IMAGE}")
    emit(f"EVIDENCE_TARGET {out}")
    if ARGS.dry_run:
        emit("DRY_RUN=1 (disposable topology not started)")
        write_evidence(out)
        emit(f"EVIDENCE {out}")
        return 0
    _, d2 = sh("timeout 60 python3 scripts/h7/physical_lock.py check",
               check_rc=False)
    emit(f"D2_GUARD={d2.strip() or 'none'}")
    cleanup()
    create_networks()
    create_containers()
    try:
        setup_condition()
        route_state()
        run_sizes()
        classify()
    finally:
        cleanup()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H8II_PMTUD_{COND}_RESULT pass={passed} fail={failed}")
    write_evidence(out)
    emit(f"EVIDENCE {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
