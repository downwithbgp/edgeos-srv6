#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Off-device package build and lifecycle tests for H6.

These tests require dpkg-deb and the exact qualified module artifact.  When
either is absent they skip with a clear reason; they never install a package
on a router.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BUILD = REPO / "scripts" / "h6" / "build-package.sh"
VALIDATE = REPO / "scripts" / "h6" / "validate-package.sh"
MODULE = REPO / ".work" / "sr-iv-b" / "module-mips" / "srv6_core.ko"
SOURCE_DATE_EPOCH = "1760000000"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("dpkg-deb") is None:
            raise unittest.SkipTest("dpkg-deb is unavailable")
        if not MODULE.exists():
            raise unittest.SkipTest(
                f"qualified module artifact is absent: {MODULE}")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="h6-package-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def build(self, name: str) -> tuple[Path, Path]:
        out = self.tmp / name
        manifest = self.tmp / f"{name}.json"
        env = dict(os.environ)
        env.update({
            "EDGEOS_SRV6_BUILD_OUT": str(out),
            "EDGEOS_SRV6_MANIFEST": str(manifest),
            "SOURCE_DATE_EPOCH": SOURCE_DATE_EPOCH,
        })
        r = subprocess.run(["sh", str(BUILD)], env=env, text=True,
                           capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out, manifest

    def test_build_manifest_and_validate(self):
        out, manifest = self.build("first")
        kmod = out / "edgeos-srv6-kmod_0.1.0_mipsel.deb"
        config = out / "edgeos-srv6_0.1.0_all.deb"
        self.assertTrue(kmod.is_file())
        self.assertTrue(config.is_file())
        data = json.loads(manifest.read_text())
        self.assertEqual(data["phase"], "H6")
        self.assertEqual(data["module"]["size"], 19452)
        self.assertEqual(data["module"]["sha256"], sha256(MODULE))
        r = subprocess.run(["sh", str(VALIDATE), str(out)], text=True,
                           capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("H6_PACKAGE_VALIDATE_PASS", r.stdout)

    def test_reproducible_package_hashes(self):
        one, _ = self.build("one")
        two, _ = self.build("two")
        for name in ("edgeos-srv6-kmod_0.1.0_mipsel.deb",
                     "edgeos-srv6_0.1.0_all.deb"):
            self.assertEqual(sha256(one / name), sha256(two / name),
                             f"{name} is not reproducible")

    def test_package_contents(self):
        out, _ = self.build("contents")
        kmod = out / "edgeos-srv6-kmod_0.1.0_mipsel.deb"
        config = out / "edgeos-srv6_0.1.0_all.deb"
        r = subprocess.run(["dpkg-deb", "-c", str(kmod)], text=True,
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("/lib/modules/4.14.54-UBNT/extra/srv6_core.ko",
                      r.stdout)
        r = subprocess.run(["dpkg-deb", "-c", str(config)], text=True,
                           capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        for path in ("/opt/vyatta/sbin/vyatta-srv6",
                     "/opt/vyatta/share/vyatta-cfg/templates/service/srv6",
                     "/opt/vyatta/share/vyatta-op/templates/show/srv6",
                     "/config/scripts/commit/post-hooks.d/90-edgeos-srv6"):
            self.assertIn(path, r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
