#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H5 contract tests: campaign limits, parsers, lock, analyzer helpers."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
H5_HARNESS = REPO / "test" / "h5" / "h5-harness.sh"
CAMPAIGN = REPO / "manifests" / "h5" / "campaign.json"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class CampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rc = load("h5_controller", HERE / "run-campaign.py")
        cls.an = load("h5_analyze", HERE / "analyze.py")

    def test_case_matrix_is_bounded_and_complete(self):
        cases = self.rc.build_cases()
        self.assertEqual(len(cases), 99)
        paths = {c.path for c in cases}
        for required in (
                "ipv6-vxlan", "srv6-end-dt6-sid1", "srv6-end-x-multiseg",
                "srv6-end-dt6-sid3", "srv6-erx-encap", "srv6-end"):
            self.assertIn(required, paths)
        for case in cases:
            self.assertLessEqual(case.rate_mbps, self.rc.H5_MAX_MBPS)
            self.assertLessEqual(case.size, 1280)
            self.assertGreaterEqual(case.duration, 0)
        self.assertTrue(all(
            c.optional for c in cases if c.path in ("srv6-erx-encap",
                                                    "srv6-end")))

    def test_client_source_mapping(self):
        self.assertEqual(
            self.rc.H5Campaign.client_source(
                self.rc.Case("x", "p", "udp", "h5e1", "a",
                             self.rc.H5_CLIENT_NS, "d")),
            self.rc.H5_CLIENT_ADDR)
        self.assertEqual(
            self.rc.H5Campaign.client_source(
                self.rc.Case("x", "p", "udp", "h4e1", "a", "h4j1", "d")),
            "2001:db8:4000::21")
        self.assertEqual(
            self.rc.H5Campaign.client_source(
                self.rc.Case("x", "p", "udp", "h4e1", "a", "h4j2", "d")),
            "2001:db8:4000::22")
        self.assertEqual(
            self.rc.H5Campaign.client_source(
                self.rc.Case("x", "p", "udp", "h4j1", "a", "h4e2", "d")),
            "2001:db8:4e02::2")

    def test_reduced_safety_matrix(self):
        Case = self.rc.Case

        def case(size, rate, proto="udp"):
            return Case("x", "p", proto, "n", "a", "h5j1", "d",
                        size=size, rate_mbps=rate)

        self.assertTrue(self.rc.case_safe(case(64, 10)))
        self.assertFalse(self.rc.case_safe(case(64, 50)))
        self.assertTrue(self.rc.case_safe(case(512, 50)))
        self.assertFalse(self.rc.case_safe(case(512, 100)))
        self.assertTrue(self.rc.case_safe(case(1280, 100)))
        self.assertFalse(self.rc.case_safe(case(1280, 200)))
        self.assertAlmostEqual(self.rc.case_pps(case(64, 10)), 19531.25)
        self.assertIsNone(self.rc.case_pps(case(0, 0, "tcp")))
        tcp = [c for c in self.rc.build_cases() if c.proto == "tcp"]
        self.assertTrue(tcp)
        self.assertEqual({c.rate_mbps for c in tcp},
                         {self.rc.H5_TCP_RATE_MBPS})

    def test_deadline_reserves_restoration_time(self):
        d = self.rc.CampaignDeadline(100, 20)
        self.assertTrue(d.can_start(30))
        self.assertFalse(d.can_start(90))
        self.assertFalse(d.expired())
        self.assertFalse(d.restoration_due())

    def test_lock_is_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "campaign.lock"
            first = self.rc.CampaignLock(path)
            second = self.rc.CampaignLock(path)
            first.acquire()
            with self.assertRaises(self.rc.CampaignError):
                second.acquire()
            first.release()
            second.acquire()
            second.release()

    def test_iperf_udp_summary(self):
        payload = {"end": {
            "sum_sent": {"bits_per_second": 80_000_000, "packets": 1000,
                         "seconds": 10, "bytes": 100_000_000},
            "sum_received": {"bits_per_second": 75_000_000, "packets": 900,
                             "lost_packets": 100, "lost_percent": 10.0,
                             "jitter_ms": 0.5, "seconds": 10},
        }}
        summary = self.rc.iperf_summary(payload)
        self.assertEqual(summary["sent_mbps"], 80_000_000)
        self.assertEqual(summary["received_mbps"], 75_000_000)
        self.assertEqual(summary["lost_packets"], 100)
        self.assertEqual(summary["lost_pct"], 10.0)
        self.assertEqual(summary["jitter_ms"], 0.5)

    def test_iperf_udp_server_zero_sum_reconciliation(self):
        # Real attempt-6 shape: the iperf3 3.6 server reports zero bytes/bps
        # in its final UDP sum but keeps the expected/lost packet counters;
        # the 3.16 client has the delivered bytes but bogus loss.
        client = self.rc.iperf_summary({"end": {
            "sum_sent": {"bits_per_second": 9_999_299.8,
                         "packets": 195304, "bytes": 12499456,
                         "seconds": 10.000265},
            "sum_received": {"bits_per_second": 727530.08,
                             "packets": 188349, "bytes": 912576,
                             "lost_packets": 228030,
                             "lost_percent": 116.756,
                             "seconds": 10.034785},
        }})
        server = self.rc.iperf_summary({"end": {"sum": {
            "bits_per_second": 0, "bytes": 0, "packets": 196654,
            "lost_packets": 182395, "lost_percent": 92.749,
            "seconds": 10.034785,
        }}})
        self.assertEqual(server["received_packets"], 14259)
        client, server = self.rc.reconcile_udp(client, server)
        self.assertAlmostEqual(server["received_mbps"], 727530.08, places=2)
        self.assertEqual(server["received_bytes"], 912576)
        self.assertAlmostEqual(server["lost_pct"], 92.749, places=3)
        self.assertAlmostEqual(client["lost_pct"], 92.749, places=3)
        received = server["received_mbps"] or 0
        received_bytes = server["received_bytes"] or 0
        self.assertFalse(received <= 0 and received_bytes <= 0)

    def test_stats_parser_and_cpu_delta(self):
        text = (
            "H5STAT_BEGIN\n"
            "H5STAT_SECTION proc_stat\n"
            "cpu  100 0 50 850 0 0 0 0 0 0\n"
            "cpu0 100 0 50 850 0 0 0 0 0 0\n"
            "cpu1 100 0 50 850 0 0 0 0 0 0\n"
            "H5STAT_SECTION softirqs\n"
            "NET_RX: 10 20 30 40\nNET_TX: 1 2 3 4\n"
            "H5STAT_SECTION interrupts\n"
            "18: 100 200 300 400 MIPS GIC 10 1e100000.ethernet\n"
            "H5STAT_SECTION netdev\n"
            "vxlan900: 1000 10 0 0 0 0 0 0 2000 20 0 0 0 0 0 0\n"
            "H5STAT_SECTION meminfo\n"
            "MemAvailable: 115000 kB\nShmem: 5080 kB\n"
            "H5STAT_SECTION vmstat\n"
            "oom_kill 0\nallocstall_dma 2\npgscan_direct 10\n"
            "H5STAT_SECTION modules\n"
            "srv6_core 11387 0 - Live 0x0 (O)\n"
            "H5STAT_SECTION vxlan\n"
            "rx_packets 10\ntx_packets 20\n"
            "H5STAT_SECTION thermal\n"
            "H5STAT_SECTION dmesg_fail\n"
            "H5_DMESG_FAIL 0\n"
            "H5STAT_END\n")
        stats = self.rc.parse_h5_stats(text)
        self.assertEqual(stats["proc_stat"]["cpu0"]["total"], 1000)
        self.assertEqual(stats["softirqs"]["NET_RX"], [10, 20, 30, 40])
        self.assertEqual(stats["interrupts"]["ethernet"], [100, 200, 300, 400])
        self.assertEqual(stats["netdev"]["vxlan900"]["rx_packets"], 10)
        self.assertEqual(stats["meminfo"]["memavailable_kb"], 115000)
        self.assertEqual(stats["vmstat"]["allocstall"], 2)
        self.assertEqual(stats["module_refs"], 0)
        self.assertEqual(stats["vxlan"]["rx_packets"], 10)
        before = self.rc.parse_proc_stat(
            "cpu  0 0 0 100 0 0 0 0 0 0\n"
            "cpu0 0 0 0 100 0 0 0 0 0 0\n")
        after = self.rc.parse_proc_stat(
            "cpu  500 0 0 600 0 0 0 0 0 0\n"
            "cpu0 500 0 0 600 0 0 0 0 0 0\n")
        delta = self.rc.cpu_delta(before, after)
        self.assertEqual(delta["cpu0"]["util_pct"], 50.0)

    def test_analyzer_aggregation_and_sid_cost(self):
        cases = [
            {"id": "a", "path": "ipv6-vxlan", "proto": "udp", "size": 512,
             "rate_mbps": 10, "rep": 1, "direction": "forward",
             "valid": True, "client": {"sent_mbps": 10_000_000,
                                       "sent_packets": 1000,
                                       "sent_seconds": 10},
             "server": {"received_mbps": 9_800_000,
                        "received_packets": 980, "seconds": 10,
                        "lost_pct": 0.2, "lost_packets": 2,
                        "jitter_ms": 0.1},
             "stats": {"cpu": {"cpu0": {"util_pct": 20.0},
                               "all": {"util_pct": 20.0}},
                       "module_refs": 0, "thermal": "unavailable"},
             "resource": {"after": {"mem_available_kb": 110000,
                                    "shmem_kb": 5000},
                          "oom_kill_delta": 0, "dmesg_fail_delta": 0}},
            {"id": "b", "path": "srv6-end-dt6-sid1", "proto": "udp",
             "size": 512, "rate_mbps": 10, "rep": 1,
             "direction": "forward", "valid": True,
             "client": {"sent_mbps": 10_000_000, "sent_packets": 1000,
                        "sent_seconds": 10},
             "server": {"received_mbps": 9_500_000,
                        "received_packets": 950, "seconds": 10,
                        "lost_pct": 0.5, "lost_packets": 5,
                        "jitter_ms": 0.2},
             "stats": {"cpu": {"cpu0": {"util_pct": 25.0},
                               "all": {"util_pct": 25.0}},
                       "module_refs": 0, "thermal": "unavailable"},
             "resource": {"after": {"mem_available_kb": 109000,
                                    "shmem_kb": 5000},
                          "oom_kill_delta": 0, "dmesg_fail_delta": 0}},
            {"id": "c", "path": "srv6-end-x-multiseg", "proto": "udp",
             "size": 512, "rate_mbps": 10, "rep": 1,
             "direction": "forward", "valid": True,
             "client": {"sent_mbps": 10_000_000, "sent_packets": 1000,
                        "sent_seconds": 10},
             "server": {"received_mbps": 9_300_000,
                        "received_packets": 930, "seconds": 10,
                        "lost_pct": 0.7, "lost_packets": 7,
                        "jitter_ms": 0.3},
             "stats": {"cpu": {"cpu0": {"util_pct": 30.0},
                               "all": {"util_pct": 30.0}},
                       "module_refs": 0, "thermal": "unavailable"},
             "resource": {"after": {"mem_available_kb": 108000,
                                    "shmem_kb": 5000},
                          "oom_kill_delta": 0, "dmesg_fail_delta": 0}},
        ]
        rows = [self.an.case_row(c) for c in cases]
        self.assertEqual(rows[0]["received_mbps"], 9_800_000)
        self.assertEqual(rows[0]["received_pps"], 98.0)
        # Packet-size and throughput model: 512 B payload is a 560 B IPv6
        # packet; the legacy received_mbps field is raw bit/s.
        self.assertEqual(rows[0]["payload_bytes"], 512)
        self.assertEqual(rows[0]["ip_packet_bytes"], 560)
        self.assertEqual(rows[0]["offered_pps"], 100.0)
        self.assertEqual(rows[0]["delivered_pps"], 98.0)
        self.assertEqual(rows[0]["sent_goodput_mbps"], 10.0)
        self.assertEqual(rows[0]["received_goodput_mbps"], 9.8)
        self.assertGreater(rows[0]["ip_throughput_mbps"], 10.0)
        self.assertEqual(rows[0]["outer_encap_bytes"], 0)
        self.assertEqual(rows[1]["outer_encap_bytes"], 64)
        self.assertEqual(rows[2]["outer_encap_bytes"], 80)
        self.assertGreater(rows[1]["estimated_encap_throughput_mbps"],
                           rows[1]["ip_throughput_mbps"])
        # CPU per packet: receive-normalized is loss-biased; offered-normalized
        # is the comparison field for SID cost.
        self.assertGreater(rows[0]["cpu_us_per_received_packet"],
                           rows[0]["cpu_us_per_offered_packet"])
        self.assertNotEqual(rows[0]["cpu_us_per_received_packet"],
                            rows[0]["cpu_us_per_offered_packet"])
        agg = self.an.aggregate(rows)
        self.assertTrue(agg["points"])
        self.assertTrue(agg["max_sustainable_mbps"])
        self.assertFalse(agg["production_guarantee"])
        point = agg["points"][0]
        self.assertIsNotNone(point["ip_throughput_mbps_median"])
        self.assertIsNotNone(point["cpu_us_per_offered_packet_median"])
        self.assertIsNotNone(point["cpu_us_per_received_packet_median"])
        cost = self.an.sid_cost(rows)
        self.assertEqual(len(cost), 1)
        self.assertIsNotNone(cost[0]["incremental_cpu_us_per_packet"])
        self.assertIsNotNone(
            cost[0]["one_sid_cpu_us_per_offered_packet"])
        self.assertIsNotNone(
            cost[0]["one_sid_cpu_us_per_received_packet"])
        self.assertGreater(
            cost[0]["one_sid_cpu_us_per_received_packet"],
            cost[0]["one_sid_cpu_us_per_offered_packet"])

    def test_case_row_lossy_packet_model(self):
        case = {
            "id": "lossy64", "path": "srv6-end-dt6-sid1", "proto": "udp",
            "size": 64, "rate_mbps": 10, "rep": 1, "warmup": 3,
            "direction": "forward", "valid": True,
            "client": {"sent_mbps": 1_037_112, "sent_packets": 195309,
                       "sent_seconds": 10.0},
            "server": {"received_mbps": 1_037_112,
                       "received_packets": 20748, "seconds": 10.0,
                       "lost_pct": 89.85, "lost_packets": 175000},
            "stats": {"cpu": {"cpu0": {"util_pct": 90.0},
                              "all": {"util_pct": 90.0}},
                      "module_refs": 0, "thermal": "unavailable"},
            "resource": {"after": {"mem_available_kb": 100000,
                                   "shmem_kb": 5000},
                         "oom_kill_delta": 0, "dmesg_fail_delta": 0},
        }
        row = self.an.case_row(case)
        self.assertEqual(row["payload_bytes"], 64)
        self.assertEqual(row["ip_packet_bytes"], 112)
        self.assertEqual(row["outer_encap_bytes"], 64)
        self.assertEqual(row["cpu_window_s"], 13)
        self.assertAlmostEqual(row["ip_throughput_mbps"],
                               1.037112 * 112 / 64, places=3)
        self.assertGreater(row["cpu_us_per_received_packet"],
                           row["cpu_us_per_offered_packet"])
        self.assertGreater(
            row["cpu_us_per_received_packet"]
            / row["cpu_us_per_offered_packet"], 5.0)

    def test_public_files_have_no_private_indicators(self):
        for path in (H5_HARNESS, HERE / "run-campaign.py",
                     HERE / "analyze.py", CAMPAIGN):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"fd42:")
            self.assertNotRegex(text, r"\b10\.\d+\.\d+\.\d+\b")
            self.assertNotRegex(text, r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")

    def test_plan_is_bounded(self):
        r = subprocess.run(
            [sys.executable, str(HERE / "run-campaign.py"), "--plan"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=60)
        self.assertEqual(r.returncode, 0)
        plan = json.loads(r.stdout)
        self.assertEqual(plan["case_count"], 99)
        self.assertLessEqual(plan["max_offered_mbps"], 400)
        self.assertTrue(plan["time_bounded"])
        self.assertIn("maintenance_deadline", plan)
        self.assertGreaterEqual(plan["baseline_case_count"], 1)
        self.assertGreaterEqual(plan["srv6_case_count"], 1)
        self.assertNotIn("max_attempts", plan)


class RefusalTests(unittest.TestCase):
    def test_execute_requires_authorization(self):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("H5_")}
        env.pop("H5_PHYSICAL_AUTHORIZED", None)
        r = subprocess.run(
            [sys.executable, str(HERE / "run-campaign.py"), "--execute"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertIn("H5_REFUSED", r.stdout)

    def test_execute_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "campaign.json"
            manifest.write_text(json.dumps({
                "campaign": {"duration_minutes": 120},
                "confirmation": {"confirmed": False},
                "attempts": [],
            }), encoding="utf-8")
            env = dict(os.environ)
            env["H5_PHYSICAL_AUTHORIZED"] = "1"
            env["H5_CAMPAIGN_MANIFEST"] = str(manifest)
            env["H5_LOCK"] = str(Path(tmp) / "campaign.lock")
            r = subprocess.run(
                [sys.executable, str(HERE / "run-campaign.py"), "--execute"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=env, timeout=60)
            self.assertEqual(r.returncode, 2)
            self.assertIn("campaign confirmation is not recorded", r.stdout)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(
        sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("H5_CONTRACT PASS")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
