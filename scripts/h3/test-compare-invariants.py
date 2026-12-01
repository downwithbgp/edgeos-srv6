#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Self-test for the H3 invariant comparator.

Builds synthetic capture directories, verifies that dynamic fields normalize
away, and verifies that a changed route, a missing required file, an
unavailable required source and an empty capture set all fail closed.
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("h3_compare", HERE / "compare-invariants.py")
assert spec and spec.loader
compare_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare_mod)


def populate(directory: Path, *, route: str = "2001:db8:100::/64 via 2001:db8:13::2 dev eth1 expires 100sec",
             firewall: str = "[1:2] -A INPUT -s 2001:db8::/32 -j ACCEPT",
             bgp: str = "2001:db8::1 4 65000 10 20 0 0 00:01:00 Established") -> None:
    values = {
        "identity": "Linux edgeos 4.14.54-UBNT\nEdgeOS v3.0.1\n",
        "config_hash": "abc  /config/config.boot\n",
        "routes4": "default via 192.0.2.1 dev eth0\n",
        "routes6": route + "\n",
        "rules4": "0: from all lookup local\n",
        "rules6": "0: from all lookup local\n",
        "links": "1: lo: <LOOPBACK,UP> mtu 65536\n2: eth0: <BROADCAST,UP> mtu 1500\n",
        "addrs4": "inet 192.0.2.1/24 brd 192.0.2.255 scope global eth0\n",
        "addrs6": "inet6 2001:db8::1/64 scope global valid_lft 100sec preferred_lft 50sec\n",
        "netns": "",
        "tunsrc": "tunsrc :: \n",
        "sysctls": "net.ipv6.conf.all.forwarding = 1\nnet.ipv6.conf.all.seg6_enabled = 0\n",
        "modules": "ipv6\nveth\nvxlan\n",
        "frr_processes": "123 /usr/lib/frr/zebra\n124 /usr/lib/frr/bgpd\n",
        "firewall4": firewall + "\n",
        "firewall6": firewall + "\n",
        "bgp": "Neighbor V AS MsgRcv MsgSent TblVer InQ OutQ Up/Down State/PfxRcd\n" + bgp + "\n",
        "vxlan": "vxlan0: <BROADCAST,MULTICAST,UP> mtu 1450\n",
    }
    for name, text in values.items():
        (directory / name).write_text(text)


def check(name: str, ok: bool) -> None:
    print(("PASS: " if ok else "FAIL: ") + name)
    if not ok:
        raise SystemExit(1)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        baseline = root / "baseline"
        candidate = root / "candidate"
        baseline.mkdir()
        candidate.mkdir()
        populate(baseline)
        populate(candidate,
                 route="2001:db8:100::/64 via 2001:db8:13::2 dev eth1 expires 50sec",
                 firewall="[9:8] -A INPUT -s 2001:db8::/32 -j ACCEPT",
                 bgp="2001:db8::1 4 65000 50 60 0 0 00:10:00 Established")
        result = compare_mod.compare(baseline, candidate)
        check("dynamic fields normalize to PASS", not any(result.values()))

        populate(candidate,
                 route="2001:db8:200::/64 via 2001:db8:13::2 dev eth1 expires 50sec")
        result = compare_mod.compare(baseline, candidate)
        check("changed route is detected", result["changed"] == ["routes6"])

        populate(candidate)
        (candidate / "firewall6").unlink()
        result = compare_mod.compare(baseline, candidate)
        check("missing required file is detected", "firewall6" in result["missing"])

        empty = root / "empty"
        empty.mkdir()
        result = compare_mod.compare(baseline, empty)
        check("empty candidate set fails closed", bool(result["missing"]))

        populate(candidate, firewall="UNAVAILABLE iptables-save")
        result = compare_mod.compare(baseline, candidate)
        check("unavailable required source fails closed", "firewall4" in result["unavailable"])

    print("H3_COMPARE_SELFTEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
