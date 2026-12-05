#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""End-to-end controller lifecycle regression on the physical staging layout.

This test executes the real ``run-physical.py`` teardown functions against a
disposable guest whose root contains the exact staged path
``/tmp/h4/h4-legacy.sh``.  It exercises the real command construction,
including the marker-framed session calls, rather than comparing strings.

The harness at the staged path is a disposable stub: it records the invocation
and implements only the qualified ``cleanup`` / ``module-refs`` contract
(PASS/RETAIN and a reference count).  The real harness behaviour is exercised
separately in the disposable Malta reference environment.

Root is required because the test creates and removes ``/tmp/h4``.  Without
root, or when ``/tmp/h4`` is already in use, the test reports SKIP and does not
touch the path.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = Path("/tmp/h4")

STUB_HARNESS = """#!/bin/sh
# Disposable H4 harness stub for the controller lifecycle regression.
echo "$0 $*" >> "$H4_TEST_HARNESS_LOG"
case "$1" in
  cleanup)
    if [ -e "$H4_TEST_FAIL_CLEANUP" ]; then
      echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=injected"
      exit 1
    fi
    echo "H4_LEGACY_CLEANUP PASS"
    ;;
  module-refs)
    if [ -e "$H4_TEST_REFS_NONZERO" ]; then
      echo "H4_MODULE_REFS 1"
    else
      echo "H4_MODULE_REFS 0"
    fi
    ;;
  *)
    echo "unexpected invocation: $*" >&2
    exit 2
    ;;
esac
"""

STUB_IP = """#!/bin/sh
# The disposable guest has no experiment namespaces or routes.
exit 0
"""

STUB_GREP = """#!/bin/sh
if [ "$1" = "-q" ] && [ "$2" = "^srv6_core " ]; then
  [ -e "$H4_TEST_MODULE_PRESENT" ] && exit 0 || exit 1
fi
if [ "$1" = "-q" ] && [ "$2" = "^h4" ]; then
  exit 1
fi
exec /usr/bin/grep "$@"
"""

STUB_RMMOD = """#!/bin/sh
echo "rmmod $*" >> "$H4_TEST_HARNESS_LOG"
rm -f "$H4_TEST_MODULE_PRESENT"
exit 0
"""

STUB_DMESG = """#!/bin/sh
exit 0
"""

STUB_IP6TABLES = """#!/bin/sh
# No H4_BOUNDARY / H4_INNER chains in the disposable guest.
exit 1
"""


def load_physical():
    spec = importlib.util.spec_from_file_location(
        "h4physical", HERE / "run-physical.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h4physical"] = mod
    spec.loader.exec_module(mod)
    return mod


class LocalSession:
    """Marker-framed local shell with the physical session's contract."""

    def __init__(self, env: dict[str, str]):
        self.env = env
        self.buffer = ""
        self.rc = 0
        self.commands: list[str] = []

    def send(self, text: str) -> None:
        line = text.rstrip("\n")
        if line.startswith("echo ") and line.endswith("$?"):
            marker = line[len("echo "):-len("$?")]
            self.buffer += f"{marker}{self.rc}\r\n"
            return
        self.commands.append(line)
        result = subprocess.run(
            ["sh", "-c", line], text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, env=self.env, cwd="/")
        self.rc = result.returncode
        self.buffer += f"root@h4-test:~# {line}\r\n"
        self.buffer += result.stdout
        if result.stdout and not result.stdout.endswith("\n"):
            self.buffer += "\r\n"

    def read_until(self, marker: str, timeout: float) -> tuple[int | None, str]:
        match = re.search(re.escape(marker) + r"(\d+)", self.buffer)
        if match is None:
            out = self.buffer
            self.buffer = ""
            return None, out
        out = self.buffer[:match.end()]
        self.buffer = self.buffer[match.end():]
        return int(match.group(1)), out

    def close(self) -> None:
        pass


class PhysicalLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.geteuid() != 0:
            raise unittest.SkipTest("requires root to exercise /tmp/h4")
        if STAGE.exists():
            raise unittest.SkipTest("/tmp/h4 is already in use")
        cls.p = load_physical()
        cls.work = Path(tempfile.mkdtemp(prefix="h4-lifecycle-", dir="/var/tmp"))
        cls.stub_dir = cls.work / "bin"
        cls.stub_dir.mkdir()
        cls._write_stub("ip", STUB_IP)
        cls._write_stub("grep", STUB_GREP)
        cls._write_stub("rmmod", STUB_RMMOD)
        cls._write_stub("dmesg", STUB_DMESG)
        cls._write_stub("ip6tables", STUB_IP6TABLES)
        cls.p.WORK = cls.work
        cls.p.mod.WORK = cls.work
        cls.p.mod.LOG = cls.work / "physical.log"
        cls.p.mod.SUMMARY = cls.work / "physical.json"
        cls.p.mod.LOG_FILE = None
        cls.original = {
            "capture_erx": cls.p.capture_erx,
            "collect_evidence": cls.p.collect_evidence,
            "compare_erx": cls.p.compare_erx,
            "physical_resource_gate": cls.p.physical_resource_gate,
            "teardown_host": cls.p.teardown_host,
            "_remove_staging": cls.p._remove_staging,
            "record": cls.p.mod.record,
            "record_status": cls.p.mod.record_status,
            "log": cls.p.mod.log,
        }
        cls.p.mod.log = lambda msg: None
        cls.p.capture_erx = lambda label: True
        cls.p.compare_erx = lambda evidence: True

    @classmethod
    def tearDownClass(cls):
        for name, value in cls.original.items():
            if name == "record":
                cls.p.mod.record = value
            elif name == "record_status":
                cls.p.mod.record_status = value
            elif name == "log":
                cls.p.mod.log = value
            else:
                setattr(cls.p, name, value)
        shutil.rmtree(cls.work, ignore_errors=True)
        if STAGE.exists():
            shutil.rmtree(STAGE)

    @classmethod
    def _write_stub(cls, name: str, body: str) -> None:
        path = cls.stub_dir / name
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)

    def setUp(self):
        self.records: list[tuple[str, str, str]] = []
        self.order: list[str] = []
        self.host_ok = True
        self.p.mod.record = lambda name, ok, detail="": self.records.append(
            ("PASS" if ok else "FAIL", name, detail))
        self.p.mod.record_status = lambda name, status, detail="": (
            self.records.append((status, name, detail)))
        self.p.collect_evidence = lambda: self.work / "evidence.tar"
        self.p.physical_resource_gate = lambda phase, raise_on_fail=True: (
            self.order.append("gate") or True)
        self.p.teardown_host = lambda: (
            self.order.append("host") or self.host_ok)
        self.real_remove = self.p._remove_staging

        def remove():
            self.order.append("remove")
            return self.real_remove()
        self.p._remove_staging = remove
        self.env: dict[str, str] = {}
        self.session: LocalSession | None = None
        self.p.PRE_CAPTURE_TAKEN = True

    def tearDown(self):
        self.p._remove_staging = self.real_remove
        self.p._guest = None
        if STAGE.exists():
            shutil.rmtree(STAGE)

    def start(self, *, module=True, refs_nonzero=False, fail_cleanup=False):
        if STAGE.exists():
            shutil.rmtree(STAGE)
        STAGE.mkdir(mode=0o755)
        harness = STAGE / "h4-legacy.sh"
        harness.write_text(STUB_HARNESS, encoding="utf-8")
        harness.chmod(0o755)

        flags = {
            "module": self.work / "module.present",
            "refs": self.work / "refs.nonzero",
            "fail": self.work / "fail.cleanup",
        }
        for path in flags.values():
            if path.exists():
                path.unlink()
        if module:
            flags["module"].write_text("1", encoding="utf-8")
        if refs_nonzero:
            flags["refs"].write_text("1", encoding="utf-8")
        if fail_cleanup:
            flags["fail"].write_text("1", encoding="utf-8")

        self.env = dict(os.environ)
        self.env.update({
            "PATH": f"{self.stub_dir}:/usr/bin:/bin:/sbin:/usr/sbin",
            "H4_TEST_HARNESS_LOG": str(self.work / "harness-calls.log"),
            "H4_TEST_MODULE_PRESENT": str(flags["module"]),
            "H4_TEST_REFS_NONZERO": str(flags["refs"]),
            "H4_TEST_FAIL_CLEANUP": str(flags["fail"]),
        })
        (self.work / "harness-calls.log").write_text("", encoding="utf-8")
        self.new_session()

    def new_session(self):
        self.session = LocalSession(self.env)
        self.p._guest = self.session

    def calls(self) -> str:
        return (self.work / "harness-calls.log").read_text(encoding="utf-8")

    def statuses(self) -> dict[str, str]:
        return {name: status for status, name, _ in self.records}

    def test_staged_cleanup_executes_the_authoritative_path(self):
        self.start(module=True)
        self.assertTrue(self.p.cleanup_guest())
        self.assertTrue(self.p.cleanup_all())
        calls = self.calls()
        self.assertIn("/tmp/h4/h4-legacy.sh cleanup", calls)
        self.assertIn("/tmp/h4/h4-legacy.sh module-refs", calls)
        self.assertIn("rmmod srv6_core", calls)
        self.assertIn("sh /tmp/h4/h4-legacy.sh cleanup",
                      self.session.commands)
        self.assertIn("sh /tmp/h4/h4-legacy.sh module-refs",
                      self.session.commands)
        for command in self.session.commands:
            self.assertNotIn("/test/h4", command)
            self.assertNotIn("/tmp/h4/bin/h4/", command)
        self.assertFalse(STAGE.exists())
        self.assertEqual(self.order, ["host", "remove", "gate"])
        self.assertEqual(self.statuses()["teardown"], "PASS")

    def test_cleanup_failure_retains_harness_and_recovery_succeeds(self):
        self.start(module=True, fail_cleanup=True)
        self.assertFalse(self.p.cleanup_guest())
        self.assertFalse(self.p.cleanup_all())
        self.assertTrue((STAGE / "h4-legacy.sh").exists())
        self.assertNotIn("rmmod srv6_core", self.calls())
        self.assertEqual(self.statuses()["teardown staging retained"],
                         "RETAINED")
        self.assertNotIn("teardown staging removed", self.statuses())
        self.assertFalse(any(
            status == "PASS" and name == "teardown"
            for status, name, _ in self.records))

        # The same preserved harness must recover after the invalid cleanup
        # path is removed.
        (self.work / "fail.cleanup").unlink()
        self.new_session()
        self.assertTrue(self.p.cleanup_guest())
        self.assertTrue(self.p.cleanup_all())
        self.assertIn("/tmp/h4/h4-legacy.sh cleanup", self.calls())
        self.assertIn("rmmod srv6_core", self.calls())
        self.assertFalse(STAGE.exists())
        self.assertTrue(any(
            status == "PASS" and name == "teardown"
            for status, name, _ in self.records))

    def test_undrained_refs_retain_harness_and_never_force_rmmod(self):
        self.start(module=True, refs_nonzero=True)
        self.assertFalse(self.p.cleanup_guest())
        self.assertFalse(self.p.cleanup_all())
        self.assertTrue((STAGE / "h4-legacy.sh").exists())
        self.assertNotIn("rmmod srv6_core", self.calls())
        statuses = self.statuses()
        self.assertEqual(statuses["teardown module drain"], "FAIL")
        self.assertEqual(statuses["teardown module removal"], "FAIL")
        self.assertEqual(statuses["teardown staging retained"], "RETAINED")

        (self.work / "refs.nonzero").unlink()
        self.new_session()
        self.assertTrue(self.p.cleanup_guest())
        self.assertTrue(self.p.cleanup_all())
        self.assertIn("rmmod srv6_core", self.calls())
        self.assertFalse(STAGE.exists())

    def test_evidence_collection_does_not_delete_staging(self):
        self.start(module=True)
        self.assertTrue(self.p.cleanup_guest())
        self.assertTrue((STAGE / "h4-legacy.sh").exists())
        self.assertNotIn("teardown staging removed", self.statuses())
        self.assertTrue(self.p.cleanup_all())
        self.assertFalse(STAGE.exists())
        self.assertEqual(self.statuses()["teardown staging removed"], "PASS")

    def test_host_teardown_failure_retains_staging(self):
        self.start(module=True)
        self.host_ok = False
        self.assertTrue(self.p.cleanup_guest())
        self.assertFalse(self.p.cleanup_all())
        self.assertTrue((STAGE / "h4-legacy.sh").exists())
        self.assertNotIn("remove", self.order)
        self.assertEqual(self.statuses()["teardown staging retained"],
                         "RETAINED")
        self.assertFalse(any(
            status == "PASS" and name == "teardown"
            for status, name, _ in self.records))

    def test_nothing_staged_is_not_a_failure(self):
        self.p.PRE_CAPTURE_TAKEN = False
        if STAGE.exists():
            shutil.rmtree(STAGE)
        self.env = dict(os.environ)
        self.env.update({
            "PATH": f"{self.stub_dir}:/usr/bin:/bin:/sbin:/usr/sbin",
            "H4_TEST_HARNESS_LOG": str(self.work / "harness-calls.log"),
            "H4_TEST_MODULE_PRESENT": str(self.work / "module.present"),
            "H4_TEST_REFS_NONZERO": str(self.work / "refs.nonzero"),
            "H4_TEST_FAIL_CLEANUP": str(self.work / "fail.cleanup"),
        })
        for name in ("module.present", "refs.nonzero", "fail.cleanup"):
            path = self.work / name
            if path.exists():
                path.unlink()
        self.new_session()
        self.assertTrue(self.p.cleanup_guest())
        self.assertTrue(self.p.cleanup_all())
        statuses = self.statuses()
        self.assertEqual(statuses["teardown guest experimental state"],
                         "NOT_RUN")
        self.assertEqual(statuses["teardown module removal"],
                         "NOT_APPLICABLE")
        self.assertEqual(statuses["teardown"], "PASS")


def main() -> int:
    if os.geteuid() != 0:
        print("H4_PHYSICAL_LIFECYCLE SKIP requires root to exercise /tmp/h4")
        return 0
    if STAGE.exists():
        print("H4_PHYSICAL_LIFECYCLE SKIP /tmp/h4 is already in use")
        return 0
    suite = unittest.defaultTestLoader.loadTestsFromModule(
        sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        print("H4_PHYSICAL_LIFECYCLE PASS")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
