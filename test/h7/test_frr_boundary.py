#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Unit tests for the H7 FRR-domain protection/ownership boundary."""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "frr_boundary", REPO / "scripts" / "h7" / "frr_boundary.py")
fb = importlib.util.module_from_spec(spec)
sys.modules["frr_boundary"] = fb
spec.loader.exec_module(fb)

CFG = {
    "domain": "lab",
    "underlay": "eth0",
    "locator": "2001:db8:300::/64",
    "sids": ["2001:db8:300::1", "2001:db8:300::2"],
    "trust_sources": ["2001:db8:1::2/128"],
    "trust_interfaces": ["eth1"],
    "service_prefixes": ["2001:db8:bb::/64"],
    "service_devices": {"2001:db8:bb::/64": "svc0"},
    "rate_limit": {"pps": 20, "burst": 8},
}


class PlanTests(unittest.TestCase):
    def test_boundary_accepts_registered_sids_from_each_ingress_peer(self):
        p = fb.plan(CFG)
        accepts = [r for r in p["boundary"]
                   if r[-1] == "ACCEPT" and
                   "2001:db8:300::1/128" in " ".join(r)]
        # two ingress interfaces (underlay + eth1) x one peer
        self.assertEqual(len(accepts), 2)

    def test_locator_default_drop_covers_untrusted_and_non_underlay(self):
        p = fb.plan(CFG)
        drops = [r for r in p["boundary"]
                 if r[-1] == "DROP" and "2001:db8:300::/64" in r]
        texts = [" ".join(r) for r in drops]
        self.assertTrue(any("-i eth0" in t for t in texts))
        self.assertTrue(any("! -i eth0" in t for t in texts))

    def test_limiter_is_one_aggregate_chain(self):
        p = fb.plan(CFG)
        returns = [r for r in p["limit"] if r[-1] == "RETURN"]
        self.assertEqual(len(returns), 1)
        self.assertIn("20/sec", " ".join(returns[0]))

    def test_inner_chain_accepts_registered_service_only(self):
        p = fb.plan(CFG)
        accepts = [r for r in p["inner"] if r[-1] == "ACCEPT"]
        self.assertEqual(len(accepts), 2)  # underlay + trust interface
        self.assertTrue(all("2001:db8:bb::/64" in " ".join(a)
                            for a in accepts))
        drops = [r for r in p["inner"] if r[-1] == "DROP"]
        self.assertEqual(len(drops), 2)
        self.assertTrue(any("-i eth0" in " ".join(d) for d in drops))
        self.assertTrue(any("-i eth1" in " ".join(d) for d in drops))

    def test_every_rule_carries_the_ownership_marker(self):
        p = fb.plan(CFG)
        for group in ("limit", "boundary", "inner", "jumps"):
            for spec in p[group]:
                self.assertIn(fb.MARK, spec)

    def test_jumps_are_inserted_first(self):
        p = fb.plan(CFG)
        self.assertEqual(p["jumps"][0][3], "PREROUTING")
        self.assertEqual(p["jumps"][0][4], "1")
        self.assertEqual(p["jumps"][1][1], "FORWARD")
        self.assertEqual(p["jumps"][1][2], "1")


class ValidateTests(unittest.TestCase):
    def test_accepts_valid_config(self):
        fb.validate(CFG)

    def test_rejects_overlapping_native_locator(self):
        with self.assertRaises(SystemExit):
            fb.validate(CFG, {"locators": ["2001:db8:300::/48"], "sids": []})

    def test_rejects_colliding_native_sid(self):
        with self.assertRaises(SystemExit):
            fb.validate(CFG, {"locators": [], "sids": ["2001:db8:300::1"]})

    def test_rejects_sid_outside_locator(self):
        bad = dict(CFG, sids=["2001:db8:400::1"])
        with self.assertRaises(SystemExit):
            fb.validate(bad)

    def test_rejects_missing_trust_source(self):
        bad = dict(CFG, trust_sources=[])
        with self.assertRaises(SystemExit):
            fb.validate(bad)

    def test_rejects_overlapping_service_prefix(self):
        with self.assertRaises(SystemExit):
            fb.validate(CFG, {"locators": [], "sids": [],
                              "service_prefixes": ["2001:db8:bb::/80"]})

    def test_rejects_native_sid_inside_the_frr_locator(self):
        with self.assertRaises(SystemExit):
            fb.validate(CFG, {"locators": [], "sids": ["2001:db8:300::9"]})


class WithdrawTests(unittest.TestCase):
    class Fake:
        def __init__(self, installed: bool):
            self.installed = installed
            self.deleted = []

        def run(self, argv, stdin=None):
            if argv[:3] == ["ip", "-6", "route"]:
                return (0, "2001:db8:300::1 dev x\n") if self.installed \
                    else (0, "")
            if "-S" in argv:
                return 0, ""
            self.deleted.append(argv)
            return 0, ""

    def test_refuses_while_a_sid_is_installed(self):
        fake = self.Fake(installed=True)
        res = fb.withdraw(fake, CFG)
        self.assertFalse(res["ok"])
        self.assertEqual(res["sids"], ["2001:db8:300::1", "2001:db8:300::2"])

    def test_withdraws_after_sids_are_gone(self):
        fake = self.Fake(installed=False)
        res = fb.withdraw(fake, CFG)
        self.assertTrue(res["ok"])

    def test_scan_reports_unregistered_state_in_the_frr_locator(self):
        class Scan(WithdrawTests.Fake):
            def run(self, argv, stdin=None):
                if argv[:2] == ["ip", "-6"]:
                    return 0, ("2001:db8:300::9 encap seg6local "
                               "action End.DT6 table 300 dev lo\n")
                return 0, ""
        res = fb.scan_conflicts(Scan(installed=False), CFG, None)
        self.assertFalse(res["ok"])
        self.assertEqual(res["findings"][0]["kind"],
                         "unregistered-frr-state")

    def test_install_refuses_a_different_configuration(self):
        import tempfile
        fake = WithdrawTests.Fake(installed=False)
        with tempfile.TemporaryDirectory() as tmp:
            old = fb.STATE
            fb.STATE = Path(tmp) / "state.json"
            try:
                fb.STATE.write_text(json.dumps({"key": {"domain": "other"}}))
                res = fb.install(fake, CFG)
            finally:
                fb.STATE = old
        self.assertFalse(res["ok"])
        self.assertIn("different configuration", res["error"])
        self.assertEqual(fake.deleted, [])

    def test_scan_handles_a_typed_unreachable_route_line(self):
        class Scan(WithdrawTests.Fake):
            def run(self, argv, stdin=None):
                if argv[:2] == ["ip", "-6"]:
                    return 0, ("unreachable 2001:db8:300::9 "
                               "encap seg6local action End.DT6 "
                               "table 300 dev lo error -128\n")
                return 0, ""
        res = fb.scan_conflicts(Scan(installed=False), CFG, None)
        self.assertFalse(res["ok"])
        self.assertEqual(res["findings"][0]["prefix"], "2001:db8:300::9/128")


class RefreshTests(unittest.TestCase):
    def test_refresh_requires_owned_state(self):
        import tempfile
        fake = WithdrawTests.Fake(installed=False)
        with tempfile.TemporaryDirectory() as tmp:
            old = fb.STATE
            fb.STATE = Path(tmp) / "state.json"
            try:
                res = fb.refresh(fake, CFG)
            finally:
                fb.STATE = old
        self.assertFalse(res["ok"])
        self.assertIn("no owned boundary state", res["error"])

    def test_refresh_rejects_a_domain_change(self):
        import tempfile
        fake = WithdrawTests.Fake(installed=False)
        with tempfile.TemporaryDirectory() as tmp:
            old = fb.STATE
            fb.STATE = Path(tmp) / "state.json"
            try:
                fb.STATE.write_text(json.dumps({"key": {"domain": "other"}}))
                res = fb.refresh(fake, CFG)
            finally:
                fb.STATE = old
        self.assertFalse(res["ok"])
        self.assertIn("change the boundary domain", res["error"])

    def test_refresh_refuses_to_unregister_an_installed_sid(self):
        import tempfile
        fake = WithdrawTests.Fake(installed=True)
        prior = dict(fb.state_key(CFG))
        prior["sids"] = ["2001:db8:300::9"]
        new_cfg = dict(CFG, sids=["2001:db8:300::1"])
        with tempfile.TemporaryDirectory() as tmp:
            old = fb.STATE
            fb.STATE = Path(tmp) / "state.json"
            try:
                fb.STATE.write_text(json.dumps({"key": prior}))
                res = fb.refresh(fake, new_cfg)
            finally:
                fb.STATE = old
        self.assertFalse(res["ok"])
        self.assertIn("cannot unregister installed SIDs", res["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
