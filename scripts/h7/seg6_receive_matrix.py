#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 minimal SRv6 receive-enablement matrix on the ER-X.

Measures which SRv6 receive paths need `net.ipv6.conf.all.seg6_enabled` and
the ingress interface's `seg6_enabled`.  The exact vendor kernel computes:

    accept = min(all.seg6_enabled, ingress.seg6_enabled)

for an SRH packet addressed to a local SID.  Route-driven LWT encapsulation
and ordinary transit do not use that gate.

The experiment uses the exact qualified module, one End.DT6 SID, the already
qualified FRR-domain protection boundary installed before receive processing
is enabled, one trusted UDP packet per case, and exact restoration.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import physical_boundary as pb

REPO = Path(__file__).resolve().parents[2]
CONTROLLER = pb.CONTROLLER
HOST, USER = pb.HOST, pb.USER
UL = pb.E["H4_ERX_UL"]
UL_ADDR = pb.E["H4_ERX_UL_ADDR"]
HOST_UL = pb.E["H4_JAYNE_UL"]
TRUSTED = pb.TRUSTED
WDIR = "/tmp/h7recv"
KO = f"{WDIR}/srv6_core.ko"
UDP = f"{WDIR}/udp6"
RXLOG = f"{WDIR}/rx.log"
CFG = "/tmp/h7recv-boundary.json"
STATE = "/tmp/h7recv-state.json"
SVC_PORT = 5600
LOC = "2001:db8:9001:600::/64"
SID = "2001:db8:9001:600::1"
SVC = "2001:db8:5002::/64"
SVC_ADDR = "2001:db8:5002::10"
PRIOR = "/tmp/h7recv-prior.json"
EVIDENCE = Path("manifests/h7/evidence/h9-seg6-receive-matrix.log")
LOG: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    pb.check(name, ok, detail)
    return ok


def boundary_config() -> dict:
    return {
        "domain": "h7-receive-matrix",
        "underlay": UL,
        "locator": LOC,
        "sids": [SID],
        "trust_sources": [f"{TRUSTED}/128"],
        "trust_interfaces": [],
        "service_prefixes": [SVC],
        "rate_limit": {"pps": 20, "burst": 8},
    }


def ctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CONTROLLER), *args,
                           "--config", CFG, "--ssh", HOST,
                           "--ssh-user", USER, "--json"],
                          text=True, capture_output=True,
                          env=dict(os.environ, H7_FRR_STATE=STATE))


def capture_prior() -> dict:
    paths = {
        "all": "/proc/sys/net/ipv6/conf/all/seg6_enabled",
        "default": "/proc/sys/net/ipv6/conf/default/seg6_enabled",
        "ingress": f"/proc/sys/net/ipv6/conf/{UL}/seg6_enabled",
    }
    prior = {}
    for name, path in paths.items():
        _, out = pb.ssh(f"cat {path}")
        prior[name] = out.strip()
    _, out = pb.ssh(
        "for f in /proc/sys/net/ipv6/conf/*/seg6_enabled; do "
        "case \"$f\" in */all/*|*/default/*) continue ;; esac; "
        "[ \"$(cat $f)\" = 1 ] && echo \"$f\"; done; true")
    prior["enabled_interfaces"] = [l.strip() for l in out.splitlines()
                                   if l.strip()]
    Path(PRIOR).write_text(json.dumps(prior, indent=2) + "\n")
    return prior


def set_seg6(all_value: int, ingress_value: int) -> None:
    pb.ssh(f"echo {all_value} > /proc/sys/net/ipv6/conf/all/seg6_enabled; "
           f"echo {ingress_value} > "
           f"/proc/sys/net/ipv6/conf/{UL}/seg6_enabled")


def enabled_interfaces() -> list[str]:
    _, out = pb.ssh(
        "for f in /proc/sys/net/ipv6/conf/*/seg6_enabled; do "
        "case \"$f\" in */all/*|*/default/*) continue ;; esac; "
        "[ \"$(cat $f)\" = 1 ] && echo \"$f\"; done; true")
    return [l.strip() for l in out.splitlines() if l.strip()]


def setup_service() -> None:
    pb.ssh("ip link del h7svc0 2>/dev/null; "
           "ip link add h7svc0 type veth peer name h7svc1; "
           "ip link set h7svc0 up; ip link set h7svc1 up; "
           f"ip -6 addr replace {SVC_ADDR}/128 dev h7svc1; "
           f"ip -6 route replace {SID}/128 encap seg6local action End.DT6 "
           "table 300 dev h7svc0; "
           f"ip -6 route replace {SVC} dev h7svc0 table 300")
    _, line = pb.ssh(f"ip -6 route show {SID}/128")
    check("SID installed as End.DT6 table 300",
          "End.DT6" in line and "table 300" in line, line.strip())
    pb.ssh(f"pkill -x udp6 2>/dev/null; nohup {UDP} recv {SVC_PORT} 300 "
           f">{RXLOG} 2>&1 &")
    time.sleep(1)


def clear_rx() -> None:
    pb.ssh(f"rm -f {RXLOG}; pkill -x udp6 2>/dev/null; "
           f"nohup {UDP} recv {SVC_PORT} 300 >{RXLOG} 2>&1 &")
    time.sleep(1)


def send_once() -> int:
    before = pb.rxcount()
    pb.send(TRUSTED, count=1, marker="rx")
    time.sleep(2)
    return pb.rxcount() - before


def test_case(label: str, all_value: int, ingress_value: int,
              expected: bool) -> None:
    emit(f"=== case {label}: all={all_value} ingress={ingress_value} "
         f"expect={'delivery' if expected else 'no delivery'} ===")
    set_seg6(all_value, ingress_value)
    enabled = enabled_interfaces()
    emit(f"enabled interfaces: {enabled}")
    clear_rx()
    delta = send_once()
    delivered = delta >= 1
    check(f"{label}: receive processing {'works' if expected else 'is blocked'}",
          delivered == expected, f"rx_delta={delta}")
    expected_enabled = ([f"/proc/sys/net/ipv6/conf/{UL}/seg6_enabled"]
                        if ingress_value == 1 else [])
    check(f"{label}: only the intended interface is explicitly enabled",
          enabled == expected_enabled, str(enabled))


def cleanup(prior: dict) -> None:
    # Forwarding state first, then protection, then the global settings.
    pb.host(f"ip -6 route del {LOC} 2>/dev/null; "
            f"ip -6 route del {SVC} 2>/dev/null", check=False)
    pb.ssh(f"ip -6 route del {SID}/128 2>/dev/null; "
           f"ip -6 route del {SVC} table 300 2>/dev/null; "
           f"ip link del h7svc0 2>/dev/null; "
           f"pkill -x udp6 2>/dev/null", check=False)
    ctl("withdraw")
    pb.ssh("ip6tables -t mangle -D PREROUTING -m comment --comment "
           "h7-frr-owned -j H7-FRR-BOUNDARY 2>/dev/null; "
           "ip6tables -D FORWARD -m comment --comment h7-frr-owned "
           "-j H7-FRR-INNER 2>/dev/null; "
           "ip6tables -t mangle -F H7-FRR-BOUNDARY 2>/dev/null; "
           "ip6tables -t mangle -X H7-FRR-BOUNDARY 2>/dev/null; "
           "ip6tables -t mangle -F H7-FRR-LIMIT 2>/dev/null; "
           "ip6tables -t mangle -X H7-FRR-LIMIT 2>/dev/null; "
           "ip6tables -F H7-FRR-INNER 2>/dev/null; "
           "ip6tables -X H7-FRR-INNER 2>/dev/null", check=False)
    # Exact restoration of the captured values.
    pb.ssh(f"echo {prior['all']} > "
           "/proc/sys/net/ipv6/conf/all/seg6_enabled; "
           f"echo {prior['default']} > "
           "/proc/sys/net/ipv6/conf/default/seg6_enabled; "
           f"echo {prior['ingress']} > "
           f"/proc/sys/net/ipv6/conf/{UL}/seg6_enabled")
    pb.ssh(f"rmmod srv6_core 2>/dev/null; rm -rf {WDIR}", check=False)
    Path(STATE).unlink(missing_ok=True)
    Path(CFG).unlink(missing_ok=True)
    Path(PRIOR).unlink(missing_ok=True)
    # Verify restoration.
    _, cfg = pb.ssh("sha256sum /config/config.boot", check=False)
    check("production configuration hash unchanged",
          pb.BASELINE_CONFIG in cfg, cfg.strip())
    _, state = pb.ssh("grep -c '^srv6_core' /proc/modules || true; "
                      "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
                      "ip6tables -t mangle -S 2>/dev/null | grep -c H7-FRR || true; "
                      "ip6tables -S 2>/dev/null | grep -c H7-FRR || true",
                      check=False)
    check("no experiment forwarding, module or chains remain",
          pb.numeric(state) == ["0"] * 4, str(pb.numeric(state)))
    _, now = pb.ssh(
        "cat /proc/sys/net/ipv6/conf/all/seg6_enabled; "
        "cat /proc/sys/net/ipv6/conf/default/seg6_enabled; "
        f"cat /proc/sys/net/ipv6/conf/{UL}/seg6_enabled")
    values = now.split()
    check("seg6_enabled values restored exactly",
          values == [prior["all"], prior["default"], prior["ingress"]],
          str(values))


def main() -> int:
    pb.LOC, pb.SID, pb.SVC = LOC, SID, SVC
    pb.SVC_PORT = SVC_PORT
    pb.CFG, pb.STATE = CFG, STATE
    pb.WDIR, pb.KO, pb.UDP, pb.RXLOG = WDIR, KO, UDP, RXLOG
    pb.RESULTS.clear()
    prior = capture_prior()
    emit("H7 minimal SRv6 receive matrix")
    emit(f"host_kernel={os.uname().release}")
    emit(f"prior={json.dumps(prior)}")
    Path(CFG).write_text(json.dumps(boundary_config(), indent=2) + "\n")
    try:
        pb.preflight()
        # Stage module and packet tool.
        pb.ssh(f"mkdir -p {WDIR}; chmod 700 {WDIR}")
        for local, name in ((pb.MODULE, "srv6_core.ko"),
                            (pb.UDP_TOOL, "udp6")):
            subprocess.run(["scp", "-q", str(local),
                            f"{USER}@{HOST}:{WDIR}/{name}"], check=True)
        pb.ssh(f"chmod +x {UDP}; sha256sum {KO}")
        # Protection first.  The SID does not exist yet, so this is a pure
        # boundary install.
        inst = ctl("install")
        emit("BOUNDARY_INSTALL " + (inst.stdout + inst.stderr).strip())
        check("protection installs before receive processing is enabled",
              '"ok": true' in inst.stdout)
        pb.ssh(f"grep -q '^srv6_core ' /proc/modules || insmod {KO}; "
               f"grep -c '^srv6_core' /proc/modules")
        setup_service()
        pb.host(f"ip -6 route replace {LOC} via {UL_ADDR} "
                f"src {TRUSTED} dev {HOST_UL}")
        pb.host(f"ip -6 route replace {SVC} encap seg6 mode encap "
                f"segs {SID} src {TRUSTED} dev {HOST_UL}")
        cases = (
            ("A-global0-ingress0", 0, 0, False),
            ("B-global0-ingress1", 0, 1, False),
            ("C-global1-ingress0", 1, 0, False),
            ("D-global1-ingress1", 1, 1, True),
            ("E-restored-0-0", 0, 0, False),
        )
        for label, all_value, ingress_value, expected in cases:
            test_case(label, all_value, ingress_value, expected)
    finally:
        cleanup(prior)
    bad = [n for n, ok in pb.RESULTS if not ok]
    emit(f"H7RECV_RESULT pass={len(pb.RESULTS) - len(bad)} fail={len(bad)}")
    ev = Path(EVIDENCE)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(LOG) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
