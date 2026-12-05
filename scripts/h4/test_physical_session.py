#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Regression tests for the physical H4 session parser.

The echoed-token and CRLF defects caused two pre-mutation false aborts in the
physical H4 execution.  These tests pin the corrected behaviour without a
router or SSH.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "physical_session", HERE / "physical_session.py")
assert spec and spec.loader
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)


class TokenTests(unittest.TestCase):
    def test_echoed_token_is_not_a_result(self):
        text = ("root@router:~# ip netns list | grep -q '^h4' && "
                "echo H4_NS_PRESENT || echo H4_NS_ABSENT\r\n"
                "H4_NS_ABSENT\r\n"
                "root@router:~# echo QZ1X1$?\r\nQZ1X10\r\n")
        self.assertFalse(ps.line_token("H4_NS_PRESENT", text))
        self.assertTrue(ps.line_token("H4_NS_ABSENT", text))

    def test_crlf_token_is_a_result(self):
        text = ("root@router:~# export PATH=/tmp/h4/bin:$PATH; "
                "echo H4_ENV_READY\r\nH4_ENV_READY\r\n")
        self.assertTrue(ps.line_token("H4_ENV_READY", text))

    def test_token_must_be_a_whole_line(self):
        self.assertFalse(ps.line_token("OK", "prefix OK suffix\r\n"))
        self.assertTrue(ps.line_token("OK", "prefix\r\nOK\r\n"))


class MarkerTests(unittest.TestCase):
    def test_marker_ignores_echoed_command(self):
        text = "root@router:~# echo QZ1X1$?\r\nQZ1X10\r\n"
        rc, stop = ps.find_marker(text, "QZ1X1")
        self.assertEqual(rc, 0)
        self.assertIn("QZ1X10", text[:stop])

    def test_marker_missing_returns_none(self):
        rc, stop = ps.find_marker("no marker here", "QZ1X9")
        self.assertIsNone(rc)
        self.assertEqual(stop, 0)

    def test_marker_with_nonzero_exit(self):
        rc, _ = ps.find_marker("QZ2X7$?\r\nQZ2X71\r\n", "QZ2X7")
        self.assertEqual(rc, 1)


class RewriteTests(unittest.TestCase):
    def test_physical_harness_is_the_single_remote_path(self):
        self.assertEqual(ps.PHYSICAL_HARNESS, "/tmp/h4/h4-legacy.sh")
        self.assertEqual(ps.rewrite_physical("sh /test/h4-legacy.sh cleanup"),
                         f"sh {ps.PHYSICAL_HARNESS} cleanup")

    def test_harness_path(self):
        self.assertEqual(ps.rewrite_physical("sh /test/h4-legacy.sh check"),
                         "sh /tmp/h4/h4-legacy.sh check")

    def test_extra_h4_segment_is_not_the_harness(self):
        # The failed physical run addressed this path by mistake; it must
        # remain distinguishable from the staged harness.
        self.assertEqual(
            ps.rewrite_physical("sh /test/h4/h4-legacy.sh cleanup"),
            "sh /tmp/h4/bin/h4/h4-legacy.sh cleanup")

    def test_explicit_harness_override(self):
        self.assertEqual(
            ps.rewrite_physical("sh /test/h4-legacy.sh cleanup",
                                harness="/opt/recovery/h4-legacy.sh"),
            "sh /opt/recovery/h4-legacy.sh cleanup")

    def test_ping_wrapper_path(self):
        self.assertEqual(
            ps.rewrite_physical("sh /test/h4-ping6 eth0 2001:db8::2 3 10"),
            "sh /tmp/h4/bin/h4-ping6 eth0 2001:db8::2 3 10")

    def test_tool_path(self):
        self.assertEqual(ps.rewrite_physical("test -x /test/sr6inject"),
                         "test -x /tmp/h4/bin/sr6inject")

    def test_underlay_prefix_rewrite(self):
        cmd = ("ip -6 route add 2001:db8:9000::/64 dev vxlan900 "
               "table 100 proto 99")
        rewritten = ps.rewrite_physical(
            cmd, underlay_prefix="2001:db8:9000:1::/64")
        self.assertIn("2001:db8:9000:1::/64", rewritten)

    def test_unrelated_command_unchanged(self):
        self.assertEqual(ps.rewrite_physical("ip link show vxlan900"),
                         "ip link show vxlan900")


class ResourceTests(unittest.TestCase):
    def test_parse_resource(self):
        text = ("root# sh /test/h4-legacy.sh resource\r\n"
                "H4_RESOURCE mem_available_kb=117364 rootfs_free_kb=127220 "
                "tmp_free_kb=94636 load=1.48\r\n")
        values = ps.parse_resource(text)
        self.assertEqual(values["mem_available_kb"], 117364)
        self.assertEqual(values["rootfs_free_kb"], 127220)
        self.assertEqual(values["tmp_free_kb"], 94636)
        self.assertEqual(values["load"], 1.48)

    def test_missing_resource_is_none(self):
        self.assertIsNone(ps.parse_resource("no resource line\r\n"))

    def test_unavailable_guest_storage_is_classified(self):
        text = ("H4_RESOURCE mem_available_kb=204848 "
                "rootfs_free_kb=unavailable tmp_free_kb=unavailable "
                "load=0.00\r\n")
        values = ps.parse_resource(text)
        self.assertEqual(values["mem_available_kb"], 204848)
        self.assertIsNone(values["rootfs_free_kb"])
        self.assertIsNone(values["tmp_free_kb"])
        self.assertEqual(values["load"], 0.0)

    def test_parse_erx_resource_fixture(self):
        text = ("              total        used        free      shared "
                "     buff/cache   available\r\n"
                "Mem:         253192      128840       46996        5012 "
                "      77356      110116\r\n"
                "Filesystem           1K-blocks      Used Available Use% "
                "Mounted on\r\n"
                "overlay                 220080     88020    127224  41% /\r\n"
                "tmpfs                   126596       188    126408   0% /tmp\r\n"
                "1.48 1.60 1.48 2/123 18144\r\n")
        values = ps.parse_erx_resource(text)
        self.assertEqual(values["mem_available_kb"], 110116)
        self.assertEqual(values["rootfs_free_kb"], 127224)
        self.assertEqual(values["tmp_free_kb"], 126408)
        self.assertEqual(values["load"], 1.48)

    def test_parse_erx_resource_without_storage_is_none(self):
        text = ("Mem:         253192      128840       46996        5012 "
                "      77356      110116\r\n"
                "1.48 1.60 1.48 2/123 18144\r\n")
        self.assertIsNone(ps.parse_erx_resource(text))


class HealthTests(unittest.TestCase):
    def test_parse_health(self):
        text = ("H4_RESOURCE mem_available_kb=120000 rootfs_free_kb=1 "
                "tmp_free_kb=2 load=0.1\r\n"
                "H4_HEALTH shmem_kb=1200 slab_kb=3400 sunreclaim_kb=900 "
                "oom_kill=0 allocstall=3 pgscan_direct=10 pgsteal_direct=4 "
                "sock_tcp=5 sock_udp=2 dmesg_fail=0\r\n")
        health = ps.parse_health(text)
        self.assertEqual(health["oom_kill"], 0)
        self.assertEqual(health["allocstall"], 3)
        self.assertEqual(health["shmem_kb"], 1200)
        self.assertEqual(health["dmesg_fail"], 0)

    def test_parse_health_unavailable_is_none_value(self):
        health = ps.parse_health("H4_HEALTH shmem_kb=unavailable oom_kill=1\r\n")
        self.assertIsNone(health["shmem_kb"])
        self.assertEqual(health["oom_kill"], 1)

    def test_parse_health_absent_is_none(self):
        self.assertIsNone(ps.parse_health("H4_RESOURCE mem_available_kb=1\r\n"))

    def test_health_oom_increment_is_failure(self):
        failures, warnings = ps.health_findings(
            {"oom_kill": 0, "allocstall": 5}, {"oom_kill": 1, "allocstall": 5})
        self.assertTrue(failures)
        self.assertFalse(warnings)

    def test_health_dmesg_increment_is_failure(self):
        failures, _ = ps.health_findings({"dmesg_fail": 0}, {"dmesg_fail": 1})
        self.assertTrue(failures)

    def test_health_reclaim_increment_is_warning(self):
        failures, warnings = ps.health_findings(
            {"oom_kill": 0, "allocstall": 5}, {"oom_kill": 0, "allocstall": 8})
        self.assertFalse(failures)
        self.assertTrue(warnings)

    def test_health_steady_is_clean(self):
        failures, warnings = ps.health_findings(
            {"oom_kill": 1, "allocstall": 5, "dmesg_fail": 0},
            {"oom_kill": 1, "allocstall": 5, "dmesg_fail": 0})
        self.assertEqual((failures, warnings), ([], []))

    def test_parse_erx_health(self):
        text = ("Mem: 253192 1 2 3 4 110116\n"
                "Shmem: 1200 kB\nSlab: 3400 kB\nSUnreclaim: 900 kB\n"
                "oom_kill 0\nallocstall_dma 2\nallocstall_dma32 1\n"
                "pgscan_direct 10\npgsteal_direct 4\n"
                "TCP: inuse 5 orphan 0 tw 0 alloc 0 mem 0\n"
                "UDP: inuse 2 mem 0\nH4_DMESG_FAIL 0\n")
        health = ps.parse_erx_health(text)
        self.assertEqual(health["oom_kill"], 0)
        self.assertEqual(health["allocstall"], 3)
        self.assertEqual(health["pgscan_direct"], 10)
        self.assertEqual(health["sock_tcp"], 5)
        self.assertEqual(health["sock_udp"], 2)
        self.assertEqual(health["dmesg_fail"], 0)

    def test_parse_erx_health_absent_is_none(self):
        self.assertIsNone(ps.parse_erx_health("Mem: 1 2 3 4 5 6\n"))


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("H4_PHYSICAL_SESSION_SELFTEST PASS")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
