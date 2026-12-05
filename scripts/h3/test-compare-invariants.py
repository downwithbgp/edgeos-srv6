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
             firewall: str = ":INPUT ACCEPT [1:2]\n[1:2] -A INPUT -s 2001:db8::/32 -j ACCEPT",
             bgp: str = "2001:db8::1 4 65000 10 20 0 0 00:01:00 Established",
             vxlan: str = "20: vxlan900: <BROADCAST,MULTICAST,UP> mtu 1430\n"
                          "    vxlan id 10 promiscuity 1 dstport 4789 ageing 300 "
                          "numtxqueues 1 numrxqueues 1 gso_max_size 65536 gso_max_segs 65535\n") -> None:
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
        "vxlan": vxlan,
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
                 firewall=":INPUT ACCEPT [9:8]\n[9:8] -A INPUT -s 2001:db8::/32 -j ACCEPT",
                 bgp="2001:db8::1 4 65000 50 60 0 0 00:10:00 Established",
                 vxlan="20: vxlan900: <BROADCAST,MULTICAST,UP> mtu 1430\n"
                       "    vxlan id 99 promiscuity 2 dstport 9999 ageing 600 "
                       "numtxqueues 2 numrxqueues 2 gso_max_size 65535 gso_max_segs 65534\n")
        result = compare_mod.compare(baseline, candidate)
        check("dynamic fields normalize to PASS", not any(result.values()))

        populate(baseline,
                 bgp="2001:db8::2 4 65000 0 0 0 0 0 never Connect")
        populate(candidate,
                 bgp="2001:db8::2 4 65000 0 0 0 0 0 never Active")
        result = compare_mod.compare(baseline, candidate)
        check("down BGP state churn normalizes", not any(result.values()))

        populate(baseline)
        populate(candidate)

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
