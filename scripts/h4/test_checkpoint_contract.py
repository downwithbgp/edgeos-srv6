#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Contract tests for the H4 checkpoint and resource enforcement.

These pin the corrected orchestration without a guest or a router: a failed
mandatory assertion must abort the run, a resource gate violation must prevent
the next checkpoint, a collector failure is never success, and a classified
observation is not a mandatory failure.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RESOURCE_OK = ("H4_RESOURCE mem_available_kb=200000 rootfs_free_kb=130000 "
               "tmp_free_kb=90000 load=0.10\r\n")


def load_driver():
    spec = importlib.util.spec_from_file_location(
        "h4driver", HERE / "run-rehearsal.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h4driver"] = mod
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        self.mod = load_driver()
        self.mod.RESULTS.clear()
        self.mod.CHECKPOINT = ""

    def fake_guest(self, output=None, resource=RESOURCE_OK):
        def guest(cmd: str, timeout: int = 120):
            if "h4-legacy.sh resource" in cmd:
                if "H4_RESOURCE_FAIL=" in cmd:
                    return 1, "H4_RESOURCE_INJECTED A\r\n"
                return 0, resource
            if output is not None:
                return 0, output
            return 0, "OK\r\n"
        self.mod.guest = guest

    def run_sequence(self, checkpoints, body):
        """Mimic main(): abort must stop the loop at the failing checkpoint."""
        started = []
        aborted = False
        for name in checkpoints:
            try:
                self.mod.checkpoint_run(name, lambda n=name: body(n))
            except Exception:  # noqa: BLE001
                aborted = True
                break
            started.append(name)
        return started, aborted


class CheckpointTests(Base):
    def test_mandatory_failure_aborts_before_the_next_checkpoint(self):
        self.fake_guest()

        def body(name):
            self.mod.expect(name != "A", f"{name}: underlay", "detail")

        started, aborted = self.run_sequence("ABCDEFG", body)
        self.assertTrue(aborted)
        self.assertEqual(started, [])
        self.assertFalse(any("H4-B" in str(r) for r in self.mod.RESULTS))

    def test_later_checkpoints_never_run_after_mid_run_failure(self):
        self.fake_guest()

        def body(name):
            self.mod.expect(name != "C", f"{name}: assertion", "detail")

        started, aborted = self.run_sequence("ABCDEFG", body)
        self.assertTrue(aborted)
        self.assertEqual(started, ["A", "B"])

    def test_classified_observation_does_not_abort(self):
        self.fake_guest()

        def body(name):
            self.mod.record_status(f"{name}: observation", "NOT_QUALIFIED", "")

        started, aborted = self.run_sequence("AB", body)
        self.assertFalse(aborted)
        self.assertEqual(started, ["A", "B"])

    def test_injected_mandatory_failure_aborts(self):
        self.fake_guest()
        with self.assertRaises(self.mod.CheckpointFailure):
            self.mod.checkpoint_run("A", lambda: None, inject_mandatory="A")


class ResourceGateTests(Base):
    def test_violated_gate_raises(self):
        self.fake_guest()
        with self.assertRaises(self.mod.CheckpointFailure):
            self.mod.resource_gate("runtime", inject="A")

    def test_collector_failure_is_not_success(self):
        self.fake_guest(resource="no resource data\r\n")
        with self.assertRaises(self.mod.CheckpointFailure):
            self.mod.resource_gate("starting")

    def test_threshold_breach_raises(self):
        self.fake_guest(
            resource=("H4_RESOURCE mem_available_kb=1000 rootfs_free_kb=1 "
                      "tmp_free_kb=1 load=9.9\r\n"))
        with self.assertRaises(self.mod.CheckpointFailure):
            self.mod.resource_gate("starting")

    def test_within_policy_passes(self):
        self.fake_guest()
        self.assertTrue(self.mod.resource_gate("starting"))

    def test_violation_prevents_the_next_checkpoint(self):
        self.fake_guest()
        started, aborted = self.run_sequence("AB", lambda name: None)
        self.assertFalse(aborted)
        self.assertEqual(started, ["A", "B"])
        self.mod.RESOURCE_INJECT = "B"
        started, aborted = self.run_sequence("AB", lambda name: None)
        self.assertTrue(aborted)
        self.assertEqual(started, ["A"])


class OwnerGuardTests(unittest.TestCase):
    def test_physical_controller_refuses_without_authorization(self):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("H4_")}
        env.pop("H4_PHYSICAL_AUTHORIZED", None)
        r = subprocess.run(
            [sys.executable, str(HERE / "run-physical.py")],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertIn("H4_PHYSICAL_REFUSED", r.stdout)

    def test_preserve_is_refused_on_the_production_path(self):
        env = dict(os.environ)
        r = subprocess.run(
            [sys.executable, str(HERE / "run-physical.py"), "--preserve"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, timeout=60)
        self.assertEqual(r.returncode, 2)
        self.assertIn("H4_PHYSICAL_REFUSED", r.stdout)


class ResourceBoundaryTests(Base):
    """Boundary values of the owner-approved revised resource policy."""

    def gate(self, phase, mem, root=130000, tmp=90000, load=0.1):
        self.fake_guest(resource=(
            f"H4_RESOURCE mem_available_kb={mem} rootfs_free_kb={root} "
            f"tmp_free_kb={tmp} load={load}\r\n"))
        return self.mod.resource_gate(phase, raise_on_fail=False)

    def test_starting_boundary(self):
        self.assertFalse(self.gate("starting", 81919))
        self.assertTrue(self.gate("starting", 81920))

    def test_pre_mutation_boundary(self):
        self.assertFalse(self.gate("pre-mutation", 73727))
        self.assertTrue(self.gate("pre-mutation", 73728))

    def test_runtime_warning_boundary(self):
        self.assertTrue(self.gate("runtime", 65535))
        self.assertTrue(any(r["status"] == "WARN" and "65535" in r["detail"]
                            for r in self.mod.RESULTS))
        self.mod.RESULTS.clear()
        self.assertTrue(self.gate("runtime", 65536))
        self.assertFalse(any(r["status"] == "WARN"
                             for r in self.mod.RESULTS))

    def test_runtime_hard_abort_boundary(self):
        self.assertFalse(self.gate("runtime", 49151))
        self.assertTrue(self.gate("runtime", 49152))

    def test_post_teardown_boundary(self):
        self.assertFalse(self.gate("post-teardown", 49151))
        self.assertTrue(self.gate("post-teardown", 49152))

    def test_storage_and_load_preserved(self):
        self.assertFalse(self.gate("runtime", 200000, root=102399))
        self.assertTrue(self.gate("runtime", 200000, root=102400))
        self.assertFalse(self.gate("runtime", 200000, tmp=65535))
        self.assertTrue(self.gate("runtime", 200000, tmp=65536))
        self.assertFalse(self.gate("starting", 200000, load=6.0))
        self.assertTrue(self.gate("starting", 200000, load=5.99))


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("H4_CHECKPOINT_CONTRACT PASS")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
