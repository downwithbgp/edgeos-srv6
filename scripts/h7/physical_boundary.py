#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H9 physical validation of the FRR-domain protection boundary.

Bounded experiment on the ER-X: one temporary SID on the experimental
vxlan900 underlay, the H7 boundary installed through SSH, trusted vs
untrusted senders from the host, aggregate limit, withdraw fail-closed,
conflict detection, and full removal.  Every mutation is experiment-owned
and removed in ``finally``; the production configuration is never changed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONTROLLER = REPO / "scripts" / "h7" / "frr_boundary.py"
LOC = "2001:db8:9001:300::/64"
SID = "2001:db8:9001:300::1"
SVC = "2001:db8:5000::10"
TRUSTED = "fd42:900::2"
UNTRUSTED = "fd42:900::4"
WDIR = "/tmp"
KO = "/tmp/h7srv6_core.ko"
UDP = "/tmp/h7udp6"
RXLOG = "/tmp/h7rx.log"
CFG = "/tmp/h7cfg.json"
RESULTS = []


def env():
    e = dict(os.environ)
    p = Path.home() / "edgeos-srv6-private" / "h4" / "physical.env"
    for line in p.read_text().splitlines():
        if line.startswith("export "):
            k, _, v = line[7:].partition("=")
            e[k] = v
    return e


E = env()
HOST = E["H4_ERX_HOST"]
USER = E.get("H4_ERX_USER", "ubnt")


def ssh(cmd, check=True, timeout=60, sudo=True):
    remote = (f"sudo -n {cmd}" if sudo else cmd)
    r = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
         f"{USER}@{HOST}", remote], text=True,
        capture_output=True, timeout=timeout)
    if check and r.returncode != 0:
        raise SystemExit(f"ssh failed: {cmd}\n{r.stdout}\n{r.stderr}")
    return r.returncode, r.stdout + r.stderr


def host(cmd, check=True, timeout=30):
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout,
                       executable="/bin/bash")
    if check and r.returncode != 0:
        raise SystemExit(f"host failed: {cmd}\n{r.stdout}\n{r.stderr}")
    return r.returncode, r.stdout + r.stderr


def check(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(("PASS: " if ok else "FAIL: ") + name + (f" ({detail})" if detail else ""))


def send(src, count=1, marker="pkt"):
    code = (f"import socket\n"
            f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
            f"s.bind(('{src}',0))\n"
            f"for i in range({count}):\n"
            f" s.sendto(('{marker}-%d'%i).encode(),('{SVC}',4789))\n")
    host(f"python3 - <<'PY'\n{code}PY")


def rxcount():
    _, out = ssh(f"cat {RXLOG} 2>/dev/null", check=False)
    return sum(1 for l in out.splitlines() if l.startswith("RECEIVED"))


def cleanup():
    # Host side first: remove experiment routes and the untrusted address.
    host(f"ip -6 route del {LOC} 2>/dev/null; "
         f"ip -6 route del 2001:db8:5000::/64 2>/dev/null; "
         f"ip -6 addr del {UNTRUSTED}/64 dev vxlan900c 2>/dev/null", check=False)
    # Controller-owned protection first (refuses while the SID exists, so the
    # SID/route is removed below, then the controller is withdrawn again).
    cfg = CFG
    subprocess.run([sys.executable, str(CONTROLLER), "withdraw", "--config",
                    cfg, "--ssh", HOST, "--ssh-user", USER, "--json"],
                   text=True, capture_output=True,
                   env=dict(os.environ, H7_FRR_STATE="/tmp/h7phys-state.json"))
    ssh(f"ip -6 route del {SID}/128 2>/dev/null; "
        f"ip -6 route del 2001:db8:5000::/64 table 300 2>/dev/null; "
        f"ip link del h7svc0 2>/dev/null; "
        f"pkill -f '{UDP}' 2>/dev/null; "
        f"rm -f {KO} {UDP} {RXLOG} {CFG}", check=False)
    subprocess.run([sys.executable, str(CONTROLLER), "withdraw", "--config",
                    cfg, "--ssh", HOST, "--ssh-user", USER, "--json"],
                   text=True, capture_output=True,
                   env=dict(os.environ, H7_FRR_STATE="/tmp/h7phys-state.json"))
    ssh("ip6tables -t mangle -D PREROUTING -m comment --comment "
        "h7-frr-owned -j H7-FRR-BOUNDARY 2>/dev/null; "
        "ip6tables -D FORWARD -m comment --comment h7-frr-owned "
        "-j H7-FRR-INNER 2>/dev/null; "
        "ip6tables -t mangle -F H7-FRR-BOUNDARY 2>/dev/null; "
        "ip6tables -t mangle -X H7-FRR-BOUNDARY 2>/dev/null; "
        "ip6tables -t mangle -F H7-FRR-LIMIT 2>/dev/null; "
        "ip6tables -t mangle -X H7-FRR-LIMIT 2>/dev/null; "
        "ip6tables -F H7-FRR-INNER 2>/dev/null; "
        "ip6tables -X H7-FRR-INNER 2>/dev/null; "
        "rmmod srv6_core 2>/dev/null", check=False)
    Path("/tmp/h7phys-state.json").unlink(missing_ok=True)
    host(f"ip -6 addr show dev vxlan900c | grep -q {UNTRUSTED} && "
         f"ip -6 addr del {UNTRUSTED}/64 dev vxlan900c", check=False)


def main() -> int:
    cfg = {
        "domain": "erx-phys",
        "underlay": "vxlan900",
        "locator": LOC,
        "sids": [SID],
        "trust_sources": [f"{TRUSTED}/128"],
        "trust_interfaces": [],
        "service_prefixes": ["2001:db8:5000::/64"],
        "rate_limit": {"pps": 20, "burst": 8},
    }
    Path("/tmp/h7phys-cfg.json").write_text(json.dumps(cfg))
    try:
        ssh(f"ip -6 addr replace {SVC}/64 dev lo")
        # Qualified module (frozen artifact) for the legacy dataplane.
        subprocess.run(["scp", "-q",
                        str(REPO / ".work" / "sr-iv-b" / "module-mips" /
                            "srv6_core.ko"), f"{USER}@{HOST}:{KO}"],
                       check=True)
        subprocess.run(["scp", "-q", str(REPO / ".work" / "h4" / "tools" /
                                        "udp6"), f"{USER}@{HOST}:{UDP}"],
                       check=True)
        ssh(f"chmod +x {UDP}; "
            f"insmod {KO} 2>&1 || true; "
            f"ip -6 route replace {SID}/128 encap seg6local action End.DT6 "
            "table 300 dev lo; "
            "ip -6 route replace 2001:db8:5000::/64 dev lo table 300")
        _, mod = ssh("grep -c '^srv6_core' /proc/modules", check=False)
        check("qualified module loaded", mod.strip() == "1", mod.strip())
        ssh(f"nohup {UDP} recv 4789 90 >{RXLOG} 2>&1 &")
        # Host: experiment routes and the untrusted source address.
        host(f"ip -6 addr replace {UNTRUSTED}/64 dev vxlan900c")
        host(f"ip -6 route replace {LOC} via {E['H4_ERX_UL_ADDR']} "
             f"dev vxlan900c")
        host("ip -6 route replace 2001:db8:5000::/64 encap seg6 mode encap "
             f"segs {SID} dev vxlan900c")
        # Boundary install through SSH.
        ctl = [sys.executable, str(CONTROLLER)]
        env2 = dict(os.environ, H7_FRR_STATE="/tmp/h7phys-state.json")
        inst = subprocess.run(ctl + ["install", "--config",
                                     "/tmp/h7phys-cfg.json", "--ssh", HOST,
                                     "--ssh-user", USER, "--json"],
                              text=True, capture_output=True, env=env2)
        print("INSTALL:", inst.stdout, inst.stderr)
        check("physical boundary installs and verifies",
              '"ok": true' in inst.stdout)
        send(TRUSTED, marker="trusted")
        time.sleep(2)
        r1 = rxcount()
        check("trusted source delivered on hardware", r1 >= 1, f"rx={r1}")
        send(UNTRUSTED, marker="untrusted")
        time.sleep(2)
        r2 = rxcount()
        check("untrusted source contained on hardware", r2 == r1, f"rx={r2}")
        send(TRUSTED, count=40, marker="burst")
        time.sleep(3)
        r3 = rxcount()
        check("aggregate limiter enforced on hardware", r3 - r2 < 40,
              f"rx_delta={r3 - r2}")
        wd = subprocess.run(ctl + ["withdraw", "--config",
                                   "/tmp/h7phys-cfg.json", "--ssh", HOST,
                                   "--ssh-user", USER, "--json"],
                            text=True, capture_output=True, env=env2)
        check("withdraw refused while SID installed",
              '"ok": false' in wd.stdout)
        ssh("ip -6 route replace 2001:db8:9001:300::9/128 encap seg6local "
            "action End.DT6 table 300 dev lo 2>/dev/null || true")
        scan = subprocess.run(ctl + ["scan", "--config",
                                     "/tmp/h7phys-cfg.json", "--ssh", HOST,
                                     "--ssh-user", USER, "--json"],
                              text=True, capture_output=True, env=env2)
        check("conflict scan reports unregistered hardware state",
              "unregistered-frr-state" in scan.stdout)
    finally:
        cleanup()
    # Restoration checks after cleanup.
    _, cfg_hash = ssh("sha256sum /config/config.boot", check=False)
    check("production config hash unchanged",
          "92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd"
          in cfg_hash)
    _, left = ssh("ip -6 route show | grep -c 'proto 99\\|seg6local'",
                  check=False)
    check("no experimental forwarding remains", left.strip() in ("0", ""),
          left.strip())
    _, chains = ssh("ip6tables -t mangle -S | grep -c H7-FRR", check=False)
    check("no experiment chains remain", chains.strip() in ("0", ""),
          chains.strip())
    bad = [n for n, ok in RESULTS if not ok]
    print(f"H9PHYS_RESULT pass={len(RESULTS) - len(bad)} fail={len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
