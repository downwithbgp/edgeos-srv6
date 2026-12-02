#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Contract tests for the reduced H4 physical staging budget.

The previous package duplicated a 15.8 MB runtime tar and a 15.4 MB
extracted runtime in tmpfs, which alone breached the 96 MB floor.  These
tests pin the minimal staging set and the headroom arithmetic so a later
change cannot silently reintroduce the duplicate or lower the margin.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Page-allocated (4096-byte) sizes measured from the qualified artifacts.
PACKAGE_ALLOCATED_BYTES = {
    "static_timeout_busybox": 2535424,
    "sr6inject": 696320,
    "srv6sniff": 696320,
    "udp6": 688128,
    "tcp6": 684032,
    "srv6_core.ko": 20480,
    "h4-legacy.sh": 32768,
    "h4-ping6": 4096,
    "capture-invariants.sh": 8192,
}


def load_physical():
    spec = importlib.util.spec_from_file_location(
        "h4physical", HERE / "run-physical.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h4physical"] = mod
    spec.loader.exec_module(mod)
    return mod


class StagingBudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = load_physical()

    def test_staging_estimate_covers_the_documented_package(self):
        total_kb = sum(PACKAGE_ALLOCATED_BYTES.values()) // 1024
        self.assertEqual(total_kb, 5240)
        self.assertGreaterEqual(self.p.STAGING_ESTIMATE_KB, total_kb)

    def test_required_start_arithmetic(self):
        self.assertEqual(self.p.required_start_kb(49152, 5376), 66880)
        self.assertEqual(self.p.required_start_kb(49152, 5240), 66744)

    def test_headroom_is_a_margin_not_a_floor_change(self):
        floor = 49152
        need = self.p.required_start_kb(floor, self.p.STAGING_ESTIMATE_KB)
        self.assertGreater(need, floor + self.p.STAGING_ESTIMATE_KB)
        self.assertEqual(need - floor - self.p.STAGING_ESTIMATE_KB,
                         self.p.EXPERIMENT_DELTA_KB + self.p.SAFETY_MARGIN_KB)

    def test_pre_insertion_requirement(self):
        need, phase_min, floor = self.p.headroom_requirement_kb(
            "pre-insertion", 0)
        self.assertEqual((need, phase_min, floor), (73728, 73728, 49152))

    def test_revised_policy_values_and_no_obsolete_floor(self):
        phases = self.p.mod.RESOURCE_POLICY["phases"]
        self.assertEqual(phases["starting"]["mem_available_kb_min"], 81920)
        self.assertEqual(phases["pre_mutation"]["mem_available_kb_min"], 73728)
        self.assertEqual(phases["runtime_warning"]["mem_available_kb_below"], 65536)
        self.assertEqual(phases["runtime_abort"]["mem_available_kb_min"], 49152)
        self.assertEqual(phases["post_teardown"]["mem_available_kb_min"], 49152)
        for name in ("starting", "pre_mutation", "runtime_abort",
                     "post_teardown"):
            self.assertNotEqual(phases[name]["mem_available_kb_min"], 98304)
        self.assertEqual(phases["starting"]["rootfs_free_kb_min"], 102400)
        self.assertEqual(phases["starting"]["tmp_free_kb_min"], 65536)
        self.assertEqual(phases["starting"]["load_max_exclusive"], 6)

    def test_firmware_utils_are_pinned(self):
        self.assertEqual(len(self.p.FIRMWARE_UTILS), 4)
        for path, sha in self.p.FIRMWARE_UTILS.items():
            self.assertTrue(path.startswith("/"))
            self.assertRegex(sha, r"^[0-9a-f]{64}$")

    def test_stage_guest_does_not_upload_a_runtime_archive(self):
        source = (HERE / "run-physical.py").read_text(encoding="utf-8")
        body = source.split("def stage_guest", 1)[1].split("\ndef ", 1)[0]
        self.assertNotIn("edgeos-runtime.tar", body)
        self.assertNotIn("RUNTIME_TAR", body)
        self.assertIn("verify_target_utilities", body)

    def test_parse_staging_kb_ignores_the_echoed_buffer(self):
        out = ("QZ123X57\r\n"
               "root@EdgeRouter:~# du -sk /tmp/h4\r\n"
               "5240\t/tmp/h4\r\n"
               "root@EdgeRouter:~# echo QZ123X57$?\r\n"
               "QZ123X570\r\n")
        self.assertEqual(self.p.parse_staging_kb(out), 5240)

    def test_parse_staging_kb_absent_is_minus_one(self):
        self.assertEqual(self.p.parse_staging_kb("no du output\n"), -1)

    def test_parse_staging_kb_refuses_an_unlabelled_awk_output(self):
        # The old command piped du through awk, leaving only "5240"; the
        # anchored parser must not mistake that for the allocation.
        out = ("QZ123X57\r\n"
               "root@EdgeRouter:~# du -sk /tmp/h4 | awk '{print $1}'\r\n"
               "5240\r\n"
               "root@EdgeRouter:~# echo QZ123X57$?\r\n"
               "QZ123X570\r\n")
        self.assertEqual(self.p.parse_staging_kb(out), -1)

    def test_parse_staging_kb_ignores_total_shmem(self):
        out = ("QZ123X57\r\n"
               "root@EdgeRouter:~# grep -E '^(Shmem|Slab):' /proc/meminfo\r\n"
               "Shmem: 10396 kB\r\n"
               "QZ123X570\r\n")
        self.assertEqual(self.p.parse_staging_kb(out), -1)

    def test_physical_harness_path_is_authoritative(self):
        self.assertEqual(self.p.REMOTE_HARNESS, "/tmp/h4/h4-legacy.sh")
        self.assertEqual(self.p.mod.HARNESS, self.p.REMOTE_HARNESS)
        source = (HERE / "run-physical.py").read_text(encoding="utf-8")
        self.assertNotIn("/test/h4-legacy.sh", source)
        rehearsal = (HERE / "run-rehearsal.py").read_text(encoding="utf-8")
        self.assertEqual(rehearsal.count("/test/h4-legacy.sh"), 1)
        self.assertIn('HARNESS = "/test/h4-legacy.sh"', rehearsal)

    def test_cleanup_commands_use_the_committed_harness_path(self):
        source = (HERE / "run-physical.py").read_text(encoding="utf-8")
        self.assertNotIn("/test/h4-legacy.sh", source)
        self.assertIn('harness_cmd("cleanup")', source)
        self.assertIn('harness_cmd("module-refs")', source)
        self.assertIn('harness_cmd(\'setup\')', source)
        self.assertIn('harness_cmd(\'check\')', source)

    def test_staged_footprint_budget_accepts_estimate_and_refuses_overflow(self):
        self.assertTrue(self.p.staging_budget_ok(self.p.STAGING_ESTIMATE_KB))
        self.assertTrue(self.p.staging_budget_ok(
            self.p.STAGING_ESTIMATE_KB + self.p.STAGING_TOLERANCE_KB))
        self.assertFalse(self.p.staging_budget_ok(
            self.p.STAGING_ESTIMATE_KB + self.p.STAGING_TOLERANCE_KB + 1))
        self.assertFalse(self.p.staging_budget_ok(-1))

    def test_headroom_gate_refuses_below_the_requirement(self):
        floor = self.p.mod.RESOURCE_POLICY["phases"]["runtime_abort"][
            "mem_available_kb_min"]
        need = self.p.headroom_requirement_kb(
            "pre-staging", self.p.STAGING_ESTIMATE_KB)[0]
        original = self.p.physical_resource_state
        try:
            self.p.physical_resource_state = lambda: {
                "mem_available_kb": need - 1, "rootfs_free_kb": 130000,
                "tmp_free_kb": 90000, "load": 0.1}
            with self.assertRaises(self.p.mod.CheckpointFailure):
                self.p.headroom_gate("pre-staging",
                                     self.p.STAGING_ESTIMATE_KB)
            self.p.physical_resource_state = lambda: {
                "mem_available_kb": need, "rootfs_free_kb": 130000,
                "tmp_free_kb": 90000, "load": 0.1}
            self.assertTrue(self.p.headroom_gate(
                "pre-staging", self.p.STAGING_ESTIMATE_KB))
        finally:
            self.p.physical_resource_state = original


class StagingSequenceTests(unittest.TestCase):
    """Off-device rehearsal of the reduced staging sequence."""

    def setUp(self):
        self.p = load_physical()
        self.scps = []
        self.commands = []
        self.original = (self.p._ssh, self.p._scp, self.p.guest,
                         self.p.physical_resource_state)
        self.p._ssh = lambda cmd, timeout=60: type(
            "R", (), {"returncode": 0, "stdout": ""})()
        self.p._scp = lambda local, remote: self.scps.append(
            (str(local), remote))

    def tearDown(self):
        (self.p._ssh, self.p._scp, self.p.guest,
         self.p.physical_resource_state) = self.original

    def scripted(self, *, du="5240", timeout_line="TIMEOUT_ABSENT"):
        hashes = "".join(f"{sha}  {path}\n"
                         for path, sha in self.p.FIRMWARE_UTILS.items())
        staged = "".join(f"{sha}  {path}\n" for sha, path in (
            (self.p.CANDIDATE_SHA, "/tmp/h4/srv6_core.ko"),
            (self.p.HARNESS_SHA, "/tmp/h4/h4-legacy.sh"),
            (self.p.WRAPPER_SHA, "/tmp/h4/bin/h4-ping6")))

        def guest(cmd: str, timeout: int = 120):
            self.commands.append(cmd)
            if "sha256sum /sbin/ip" in cmd:
                return 0, hashes
            if "command -v timeout" in cmd:
                return 0, timeout_line + "\n"
            if "ln -sf busybox" in cmd:
                return 0, ""
            if "timeout -t 1" in cmd:
                return 0, "TIMEOUT_BB\n"
            if "chmod +x" in cmd:
                return 0, "H4_STAGE_OK\n"
            if "sha256sum /tmp/h4" in cmd:
                return 0, staged
            if "test -x /tmp/h4/bin/sr6inject" in cmd:
                return 0, "TOOLS_OK\n"
            if cmd == "du -sk /tmp/h4":
                return 0, du + "\t/tmp/h4\n"
            if "-V" in cmd:
                return 0, "iproute2-4.20\nping utility\nip6tables v1.4.21\n"
            if "tainted" in cmd:
                return 0, "0\n"
            return 0, "OK\n"
        self.p.guest = guest

    def test_reduced_package_stages_without_a_runtime(self):
        self.scripted()
        staged_kb = self.p.stage_guest()
        self.assertEqual(staged_kb, 5240)
        remotes = [r for _, r in self.scps]
        self.assertFalse(any("runtime" in r or r.endswith(".tar")
                             for r in remotes), remotes)
        self.assertIn("/tmp/h4/bin/busybox", remotes)
        self.assertIn("/tmp/h4/bin/timeout", " ".join(
            c for c in self.commands if "ln -sf busybox" in c))
        self.assertIn("du -sk /tmp/h4", self.commands)
        self.assertFalse(any("awk" in c for c in self.commands
                             if "du -sk" in c))
        self.assertLessEqual(staged_kb,
                             self.p.STAGING_ESTIMATE_KB
                             + self.p.STAGING_TOLERANCE_KB)

    def test_staging_measurement_separates_allocation_from_shmem(self):
        self.scripted()
        states = iter((
            {"mem_available_kb": 115000, "rootfs_free_kb": 130000,
             "tmp_free_kb": 90000, "load": 0.1, "shmem_kb": 5036},
            {"mem_available_kb": 109000, "rootfs_free_kb": 130000,
             "tmp_free_kb": 90000, "load": 0.1, "shmem_kb": 10480},
        ))
        self.p.physical_resource_state = lambda: next(states)
        self.assertEqual(self.p.stage_guest(), 5240)
        measurement = self.p.STAGING_MEASUREMENT
        self.assertEqual(measurement["allocated_kb"], 5240)
        self.assertEqual(measurement["shmem_before_kb"], 5036)
        self.assertEqual(measurement["shmem_after_kb"], 10480)
        self.assertEqual(measurement["shmem_delta_kb"], 5444)

    def test_existing_target_timeout_is_reused(self):
        self.scripted(timeout_line="TIMEOUT_PRESENT")
        self.assertEqual(self.p.stage_guest(), 5240)
        remotes = [r for _, r in self.scps]
        self.assertNotIn("/tmp/h4/bin/busybox", remotes)

    def test_over_budget_staging_aborts_before_insertion(self):
        self.scripted(du=str(self.p.STAGING_ESTIMATE_KB
                             + self.p.STAGING_TOLERANCE_KB + 1))
        with self.assertRaises(RuntimeError):
            self.p.stage_guest()

    def test_firmware_mismatch_refuses_staging(self):
        hashes = "".join(f"{'0' * 64}  {path}\n"
                         for path in self.p.FIRMWARE_UTILS)
        self.p.guest = lambda cmd, timeout=120: (0, hashes)
        with self.assertRaises(RuntimeError):
            self.p.stage_guest()
        self.assertEqual(self.scps, [])


class AbortPathTests(unittest.TestCase):
    """The pre-staging abort must classify un-attempted work as not run."""

    def setUp(self):
        self.p = load_physical()
        self.records = []
        self.original = (self.p._guest, self.p.guest, self.p._remove_staging,
                         self.p.collect_evidence, self.p.capture_erx,
                         self.p.compare_erx, self.p.physical_resource_gate,
                         self.p.mod.record, self.p.mod.record_status,
                         self.p.PRE_CAPTURE_TAKEN)
        self.p._guest = object()
        self.p.mod.record = lambda name, ok, detail="": self.records.append(
            ("PASS" if ok else "FAIL", name, detail))
        self.p.mod.record_status = lambda name, status, detail="": self.records.append(
            (status, name, detail))

    def tearDown(self):
        (self.p._guest, self.p.guest, self.p._remove_staging,
         self.p.collect_evidence, self.p.capture_erx, self.p.compare_erx,
         self.p.physical_resource_gate, self.p.mod.record,
         self.p.mod.record_status, self.p.PRE_CAPTURE_TAKEN) = self.original

    def scripted(self, outputs):
        def guest(cmd: str, timeout: int = 120):
            for needle, out in outputs:
                if needle in cmd:
                    return 0, out
            return 0, ""
        self.p.guest = guest

    def test_nothing_staged_is_not_run_and_not_failure(self):
        self.scripted([
            ("echo HARNESS_PRESENT",
             "HARNESS_ABSENT\nMODULE_ABSENT\nNS_ABSENT\nROUTE_ABSENT\n"),
            ("test -e /tmp/h4/h4-legacy.sh",
             "STAGED=no\nMODULE=no\nNS=no\n"),
            ("test -e /tmp/h4 && echo STAGE_PRESENT",
             "STAGE_ABSENT\nMODULE_ABSENT\nNS_ABSENT\n"),
        ])
        self.assertTrue(self.p.cleanup_guest())
        statuses = {name: status for status, name, _ in self.records}
        self.assertEqual(statuses["teardown guest experimental state"], "NOT_RUN")
        self.assertEqual(statuses["teardown module removal"], "NOT_APPLICABLE")
        self.assertEqual(statuses["teardown evidence collection"],
                         "NOT_APPLICABLE")
        self.assertNotIn("FAIL", [s for s, _, _ in self.records])

    def test_staged_pre_mutation_abort_is_not_a_cleanup_failure(self):
        self.p.capture_erx = lambda label: True
        self.p.collect_evidence = lambda: Path("/tmp/evidence.tar")
        self.p.compare_erx = lambda evidence: self.fail(
            "compare must be NOT_APPLICABLE without a pre capture")
        self.p.PRE_CAPTURE_TAKEN = False
        self.scripted([
            ("echo HARNESS_PRESENT",
             "HARNESS_PRESENT\nMODULE_ABSENT\nNS_ABSENT\nROUTE_ABSENT\n"),
            ("test -e /tmp/h4/h4-legacy.sh",
             "STAGED=yes\nMODULE=no\nNS=no\n"),
            ("sh /tmp/h4/h4-legacy.sh cleanup",
             "H4_LEGACY_CLEANUP PASS\n"),
            ("grep -q '^srv6_core '", "ABSENT\n"),
        ])
        self.assertTrue(self.p.cleanup_guest())
        statuses = {name: status for status, name, _ in self.records}
        self.assertEqual(statuses["ER-X pre/post invariants"],
                         "NOT_APPLICABLE")
        self.assertNotIn("FAIL", [s for s, _, _ in self.records])

    def test_staged_without_module_marks_removal_not_applicable(self):
        self.p.capture_erx = lambda label: True
        self.p.collect_evidence = lambda: Path("/tmp/evidence.tar")
        self.p.compare_erx = lambda evidence: True
        self.p.physical_resource_gate = lambda phase, raise_on_fail=True: True
        self.scripted([
            ("echo HARNESS_PRESENT",
             "HARNESS_PRESENT\nMODULE_ABSENT\nNS_ABSENT\nROUTE_ABSENT\n"),
            ("test -e /tmp/h4 && echo STAGE_PRESENT",
             "STAGE_ABSENT\nMODULE_ABSENT\nNS_ABSENT\n"),
            ("test -e /tmp/h4/h4-legacy.sh",
             "STAGED=yes\nMODULE=no\nNS=no\n"),
            ("sh /tmp/h4/h4-legacy.sh cleanup",
             "H4_LEGACY_CLEANUP PASS\n"),
            ("grep -q '^srv6_core '", "ABSENT\n"),
        ])
        self.assertTrue(self.p.cleanup_guest())
        statuses = {name: status for status, name, _ in self.records}
        self.assertEqual(statuses["teardown module drain"], "NOT_APPLICABLE")
        self.assertEqual(statuses["teardown module removal"], "NOT_APPLICABLE")
        self.assertEqual(statuses["teardown guest residual state"], "PASS")
        self.assertNotIn("FAIL", [s for s, _, _ in self.records])


class ExistingStateGuardTests(unittest.TestCase):
    """A new execution must not stage over retained recovery state."""

    def setUp(self):
        self.p = load_physical()
        self.original = self.p.guest

    def tearDown(self):
        self.p.guest = self.original

    def scripted(self, output):
        self.p.guest = lambda cmd, timeout=120: (0, output)

    def test_absent_state_passes(self):
        self.scripted("STAGE_ABSENT\nMODULE_ABSENT\nNS_ABSENT\n")
        self.p.refuse_existing_state()

    def test_existing_staging_is_refused(self):
        self.scripted("STAGE_PRESENT\nMODULE_ABSENT\nNS_ABSENT\n")
        with self.assertRaises(RuntimeError) as ctx:
            self.p.refuse_existing_state()
        self.assertIn("staging /tmp/h4", str(ctx.exception))

    def test_loaded_module_is_refused(self):
        self.scripted("STAGE_ABSENT\nMODULE_PRESENT\nNS_ABSENT\n")
        with self.assertRaises(RuntimeError) as ctx:
            self.p.refuse_existing_state()
        self.assertIn("loaded srv6_core", str(ctx.exception))

    def test_experiment_namespace_is_refused(self):
        self.scripted("STAGE_ABSENT\nMODULE_ABSENT\nNS_PRESENT\n")
        with self.assertRaises(RuntimeError) as ctx:
            self.p.refuse_existing_state()
        self.assertIn("experiment namespace", str(ctx.exception))

    def test_missing_response_is_refused(self):
        # A timed-out or desynced read must not fail open.
        self.p.guest = lambda cmd, timeout=120: (None, "")
        with self.assertRaises(RuntimeError) as ctx:
            self.p.refuse_existing_state()
        self.assertIn("no guest response", str(ctx.exception))

    def test_unreadable_response_is_refused(self):
        self.scripted("")
        with self.assertRaises(RuntimeError) as ctx:
            self.p.refuse_existing_state()
        self.assertIn("unreadable existing-state response", str(ctx.exception))

    def test_execute_checks_the_guard_before_staging(self):
        source = (HERE / "run-physical.py").read_text(encoding="utf-8")
        body = source.split("def execute", 1)[1].split("\ndef main", 1)[0]
        self.assertLess(body.index("refuse_existing_state()"),
                        body.index("stage_guest()"))
        self.assertIn("if began:", body)
        self.assertIn("stop_guest()", body)


class LifecycleContractTests(unittest.TestCase):
    """The staging is recovery tooling; it may be removed only on success."""

    def setUp(self):
        self.p = load_physical()
        self.records = []
        self.order = []
        self.original = (
            self.p._guest, self.p.cleanup_guest, self.p.teardown_host,
            self.p._remove_staging, self.p._verify_absent,
            self.p.physical_resource_gate, self.p.stop_guest,
            self.p.mod.record, self.p.mod.record_status)
        self.p._guest = object()
        self.p.stop_guest = lambda: self.order.append("stop")
        self.p.mod.record = lambda name, ok, detail="": self.records.append(
            ("PASS" if ok else "FAIL", name, detail))
        self.p.mod.record_status = lambda name, status, detail="": (
            self.records.append((status, name, detail)))

    def tearDown(self):
        (self.p._guest, self.p.cleanup_guest, self.p.teardown_host,
         self.p._remove_staging, self.p._verify_absent,
         self.p.physical_resource_gate, self.p.stop_guest,
         self.p.mod.record, self.p.mod.record_status) = self.original

    def _successful_component(self, name):
        def run(*args, **kwargs):
            self.order.append(name)
            return True
        return run

    def test_success_removes_staging_after_host_teardown_and_verification(self):
        self.p.cleanup_guest = self._successful_component("guest")
        self.p.teardown_host = self._successful_component("host")
        self.p._remove_staging = self._successful_component("remove")
        self.p._verify_absent = self._successful_component("verify")
        self.p.physical_resource_gate = self._successful_component("gate")
        self.assertTrue(self.p.cleanup_all())
        self.assertEqual(self.order,
                         ["guest", "host", "remove", "verify", "gate", "stop"])
        self.assertIn("PASS", [s for s, n, _ in self.records
                               if n == "teardown"])

    def test_guest_failure_retains_staging(self):
        self.p.cleanup_guest = lambda: (self.order.append("guest"), False)[1]
        self.p.teardown_host = self._successful_component("host")
        self.p._remove_staging = self._successful_component("remove")
        self.p._verify_absent = self._successful_component("verify")
        self.p.physical_resource_gate = self._successful_component("gate")
        self.assertFalse(self.p.cleanup_all())
        self.assertNotIn("remove", self.order)
        self.assertTrue(any(status == "RETAINED"
                            and name == "teardown staging retained"
                            for status, name, _ in self.records))
        self.assertFalse(any(status == "PASS" and name == "teardown"
                             for status, name, _ in self.records))

    def test_host_failure_retains_staging(self):
        self.p.cleanup_guest = self._successful_component("guest")
        self.p.teardown_host = lambda: (self.order.append("host"), False)[1]
        self.p._remove_staging = self._successful_component("remove")
        self.p._verify_absent = self._successful_component("verify")
        self.p.physical_resource_gate = self._successful_component("gate")
        self.assertFalse(self.p.cleanup_all())
        self.assertNotIn("remove", self.order)
        self.assertTrue(any(status == "RETAINED"
                            and name == "teardown staging retained"
                            for status, name, _ in self.records))

    def test_staging_removal_failure_is_not_a_teardown_pass(self):
        self.p.cleanup_guest = self._successful_component("guest")
        self.p.teardown_host = self._successful_component("host")
        self.p._remove_staging = lambda: (self.order.append("remove"), False)[1]
        self.p._verify_absent = self._successful_component("verify")
        self.p.physical_resource_gate = self._successful_component("gate")
        self.assertFalse(self.p.cleanup_all())
        self.assertIn("remove", self.order)
        self.assertNotIn("verify", self.order)
        self.assertFalse(any(status == "PASS" and name == "teardown"
                             for status, name, _ in self.records))

    def test_cleanup_guest_never_removes_staging(self):
        source = (HERE / "run-physical.py").read_text(encoding="utf-8")
        body = source.split("def cleanup_guest", 1)[1].split(
            "\ndef cleanup_all", 1)[0]
        self.assertNotIn("_remove_staging", body)

    def test_evidence_collection_is_read_only(self):
        source = (HERE / "run-physical.py").read_text(encoding="utf-8")
        body = source.split("def collect_evidence", 1)[1].split(
            "\ndef ", 1)[0]
        self.assertNotIn("_remove_staging", body)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(
        sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("H4_STAGING_BUDGET PASS")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
