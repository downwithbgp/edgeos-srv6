#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Regression: pmtud_lab.py must never overwrite committed evidence.

The lab used to write the condition log to a fixed path under
``manifests/h8-ii/evidence/``, so a routine re-run replaced published
qualification evidence.  A new run must either select a fresh default
directory, accept an explicit ``--out`` directory, or use ``--run-id``.
The committed historical logs must remain byte-for-byte unchanged.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LAB = REPO / "scripts/h8/pmtud_lab.py"
HISTORICAL = REPO / "manifests/h8-ii/evidence"
LOGS = (HISTORICAL / "h8ii-pmtud-a.log",
        HISTORICAL / "h8ii-pmtud-b.log",
        HISTORICAL / "h8ii-pmtud-rootcause-a.log")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class EvidenceIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.before = {path: digest(path) for path in LOGS if path.exists()}
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = dict(os.environ, TMPDIR=self.tmp.name)

    def run_lab(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(LAB), *args],
            cwd=REPO, env=self.env, text=True, capture_output=True,
            timeout=120)

    @staticmethod
    def evidence_paths(out: str) -> list[Path]:
        return [Path(p) for p in re.findall(r"^EVIDENCE (.+)$", out, re.M)]

    def assert_history_unchanged(self) -> None:
        self.assertTrue(self.before, "no committed history to protect")
        for path, sha in self.before.items():
            self.assertTrue(path.exists(), f"{path} disappeared")
            self.assertEqual(sha, digest(path), f"{path} was overwritten")

    def test_default_runs_use_unique_directories_outside_history(self) -> None:
        first = self.run_lab("A", "--dry-run")
        second = self.run_lab("A", "--dry-run")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        paths = self.evidence_paths(first.stdout) + self.evidence_paths(
            second.stdout)
        self.assertEqual(len(paths), 2)
        self.assertNotEqual(paths[0], paths[1])
        for path in paths:
            self.assertTrue(path.is_file(), path)
            self.assertNotIn(HISTORICAL.resolve(), path.parents, path)
        self.assert_history_unchanged()

    def test_explicit_historical_directory_is_refused(self) -> None:
        proc = self.run_lab("A", "--out", str(HISTORICAL), "--dry-run")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("refusing", (proc.stdout + proc.stderr).lower())
        self.assert_history_unchanged()

    def test_explicit_out_directory_is_honoured(self) -> None:
        outdir = Path(self.tmp.name) / "explicit"
        proc = self.run_lab("B", "--out", str(outdir), "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((outdir / "h8ii-pmtud-b.log").is_file())
        self.assert_history_unchanged()

    def test_run_id_creates_a_unique_subdirectory(self) -> None:
        proc = self.run_lab("A", "--run-id", "regression-1", "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        paths = self.evidence_paths(proc.stdout)
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0].parent.name, "regression-1")
        self.assertTrue(paths[0].is_file())
        self.assert_history_unchanged()


if __name__ == "__main__":
    unittest.main()
