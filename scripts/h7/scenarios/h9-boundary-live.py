#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H9 live lab: FRR-domain protection boundary (authorized/unauthorized).

Disposable host network namespaces:
  h9rtr   router under test (underlay r0, VRF End.DT46 service SID)
  h9peer  authorized source 2001:db8:1::2
  h9rogue untrusted source 2001:db8:1::3 (different ingress r1)

Verifies: install/verify, authorized delivery, unauthorized containment,
aggregate limiter, withdraw fail-closed, conflict detection, ordered removal.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CONTROLLER = REPO / "scripts" / "h7" / "frr_boundary.py"
SID = "2001:db8:300::1"
SVC = "2001:db8:bb::10"
STATE = "/tmp/h9b-state.json"
RX = "/tmp/h9b-rx.log"
CFG = {
    "domain": "lab",
    "underlay": "r0",
    "locator": "2001:db8:300::/64",
    "sids": [SID],
    "trust_sources": ["2001:db8:1::2/128"],
    "trust_interfaces": [],
    "service_prefixes": ["2001:db8:bb::/64"],
    "rate_limit": {"pps": 20, "burst": 8},
}
RESULTS = []


def run(argv, check=True, stdin=None):
    r = subprocess.run(argv, input=stdin, text=True, capture_output=True)
    if check and r.returncode != 0:
        raise SystemExit(f"failed: {argv}\n{r.stdout}\n{r.stderr}")
    return r.returncode, r.stdout + r.stderr


def ns(netns, argv, **kw):
    return run(["sudo", "ip", "netns", "exec", netns, *argv], **kw)


def check(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(("PASS: " if ok else "FAIL: ") + name + (f" ({detail})" if detail else ""))


def setup():
    for n in ("h9rtr", "h9peer", "h9rogue"):
        run(["sudo", "ip", "netns", "del", n], check=False)
    for n in ("h9rtr", "h9peer", "h9rogue"):
        run(["sudo", "ip", "netns", "add", n])
    run(["sudo", "ip", "link", "add", "pr0", "type", "veth", "peer", "name", "r0"])
    run(["sudo", "ip", "link", "set", "r0", "netns", "h9rtr"])
    run(["sudo", "ip", "link", "set", "pr0", "netns", "h9peer"])
    run(["sudo", "ip", "link", "add", "rg0", "type", "veth", "peer", "name", "r1"])
    run(["sudo", "ip", "link", "set", "r1", "netns", "h9rtr"])
    run(["sudo", "ip", "link", "set", "rg0", "netns", "h9rogue"])
    ns("h9rtr", ["ip", "-6", "addr", "add", "2001:db8:1::1/64", "dev", "r0"])
    ns("h9rtr", ["ip", "-6", "addr", "add", "2001:db8:1::4/64", "dev", "r1"])
    ns("h9peer", ["ip", "-6", "addr", "add", "2001:db8:1::2/64", "dev", "pr0"])
    ns("h9rogue", ["ip", "-6", "addr", "add", "2001:db8:1::3/64", "dev", "rg0"])
    for n in ("h9rtr", "h9peer", "h9rogue"):
        ns(n, ["ip", "link", "set", "lo", "up"])
        ns(n, ["sysctl", "-w", "net.ipv6.conf.all.forwarding=1",
               "net.ipv6.conf.all.seg6_enabled=1"])
    ns("h9rtr", ["ip", "link", "set", "r0", "up"])
    ns("h9rtr", ["ip", "link", "set", "r1", "up"])
    ns("h9peer", ["ip", "link", "set", "pr0", "up"])
    ns("h9rogue", ["ip", "link", "set", "rg0", "up"])
    ns("h9rtr", ["sysctl", "-w", "net.vrf.strict_mode=1"])
    ns("h9rtr", ["ip", "link", "add", "vrf300", "type", "vrf", "table", "300"])
    ns("h9rtr", ["ip", "link", "set", "vrf300", "up"])
    ns("h9rtr", ["ip", "link", "add", "svc0", "type", "dummy"])
    ns("h9rtr", ["ip", "link", "set", "svc0", "up"])
    ns("h9rtr", ["ip", "link", "set", "svc0", "master", "vrf300"])
    ns("h9rtr", ["ip", "-6", "addr", "add", f"{SVC}/64", "dev", "svc0"])
    ns("h9rtr", ["ip", "-6", "route", "replace", f"{SID}/128", "encap",
                 "seg6local", "action", "End.DT46", "vrftable", "300",
                 "dev", "vrf300"])
    ns("h9rtr", ["ip", "-6", "route", "replace", "2001:db8:bb::/64",
                 "dev", "svc0", "table", "300"])
    Path(RX).write_text("")
    Path("/tmp/h9b-rx.py").write_text(
        "import socket,sys\n"
        "s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
        "s.setsockopt(socket.SOL_SOCKET,25,b'vrf300')\n"
        "s.bind(('2001:db8:bb::10',4789))\n"
        "while True:\n"
        " d,a=s.recvfrom(2048)\n"
        " print('RX %s'%d.decode(errors='replace'),flush=True)\n")
    Path("/tmp/h9b-rx.err").write_text("")
    subprocess.Popen(["sudo", "ip", "netns", "exec", "h9rtr",
                      "python3", "/tmp/h9b-rx.py"],
                     stdout=open(RX, "w"),
                     stderr=subprocess.STDOUT)


def send(src_ns, dev, count=1, marker="pkt"):
    Path("/tmp/h9b-send.py").write_text(
        "import socket\n"
        "s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
        f"for i in range({count}):\n"
        f" s.sendto(('{marker}-%d'%i).encode(),('{SVC}',4789))\n")
    ns(src_ns, ["ip", "-6", "route", "replace", "2001:db8:300::/64",
                "via", "2001:db8:1::1"])
    ns(src_ns, ["ip", "-6", "route", "replace", "2001:db8:bb::/64",
                "encap", "seg6", "mode", "encap", "segs", SID, "dev", dev])
    ns(src_ns, ["python3", "/tmp/h9b-send.py"], check=False)


def rx_count():
    try:
        return sum(1 for l in Path(RX).read_text().splitlines()
                   if l.startswith("RX"))
    except FileNotFoundError:
        return 0


def main() -> int:
    Path("/tmp/h9cfg.json").write_text(json.dumps(CFG))
    setup()
    env = dict(os.environ, H7_FRR_STATE=STATE)
    ctl = [sys.executable, str(CONTROLLER)]
    inst = subprocess.run(ctl + ["install", "--config", "/tmp/h9cfg.json",
                                 "--netns", "h9rtr", "--json"],
                          text=True, capture_output=True, env=env)
    print("INSTALL_RAW:", inst.stdout, inst.stderr)
    check("boundary installs and verifies", '"ok": true' in inst.stdout)
    print("CHAINS:", ns("h9rtr", ["ip6tables", "-t", "mangle", "-S"],
                         check=False)[1])
    print("FW:", ns("h9rtr", ["ip6tables", "-S", "FORWARD"],
                    check=False)[1])
    ver = subprocess.run(ctl + ["verify", "--config", "/tmp/h9cfg.json",
                                "--netns", "h9rtr", "--json"],
                         text=True, capture_output=True, env=env)
    check("boundary jump is first", "not first" not in ver.stdout)
    send("h9peer", "pr0", marker="peer")
    time.sleep(1.5)
    r1 = rx_count()
    check("authorized source is accepted", r1 >= 1, f"rx={r1}")
    send("h9rogue", "rg0", marker="rogue")
    time.sleep(1.5)
    r2 = rx_count()
    check("untrusted source is contained", r2 == r1, f"rx={r2}")
    send("h9peer", "pr0", count=40, marker="burst")
    time.sleep(2)
    r3 = rx_count()
    check("aggregate limiter drops excess", r3 - r2 < 40, f"rx_delta={r3 - r2}")
    wd = subprocess.run(ctl + ["withdraw", "--config", "/tmp/h9cfg.json",
                               "--netns", "h9rtr", "--json"],
                        text=True, capture_output=True, env=env)
    print("WD_RAW:", wd.stdout, wd.stderr)
    check("withdraw refuses while SID installed", '"ok": false' in wd.stdout)
    ns("h9rtr", ["ip", "-6", "route", "replace", "2001:db8:300::9/128",
                 "encap", "seg6local", "action", "End.DT46",
                 "vrftable", "300", "dev", "vrf300"])
    scan = subprocess.run(ctl + ["scan", "--config", "/tmp/h9cfg.json",
                                 "--netns", "h9rtr", "--json"],
                          text=True, capture_output=True, env=env)
    print("SCAN_RAW:", scan.stdout, scan.stderr)
    check("conflict scan reports unregistered state",
          "unregistered-frr-state" in scan.stdout)
    ns("h9rtr", ["ip", "-6", "route", "del", "2001:db8:300::9/128"])
    ns("h9rtr", ["ip", "-6", "route", "del", f"{SID}/128"])
    wd2 = subprocess.run(ctl + ["withdraw", "--config", "/tmp/h9cfg.json",
                                "--netns", "h9rtr", "--json"],
                         text=True, capture_output=True, env=env)
    print("WD2_RAW:", wd2.stdout, wd2.stderr)
    check("withdraw succeeds after forwarding is gone",
          '"ok": true' in wd2.stdout)
    _, chains = ns("h9rtr", ["ip6tables", "-t", "mangle", "-S"], check=False)
    left = sum(1 for l in chains.splitlines() if "H7-FRR" in l)
    check("owned chains removed", left == 0, f"left={left}")
    for n in ("h9rtr", "h9peer", "h9rogue"):
        run(["sudo", "ip", "netns", "del", n], check=False)
    Path(STATE).unlink(missing_ok=True)
    bad = [n for n, ok, _ in RESULTS if not ok]
    print(f"H9B_RESULT pass={len(RESULTS) - len(bad)} fail={len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
