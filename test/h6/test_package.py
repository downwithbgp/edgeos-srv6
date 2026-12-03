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
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BUILD = REPO / "scripts" / "h6" / "build-package.sh"
VALIDATE = REPO / "scripts" / "h6" / "validate-package.sh"
MODULE = REPO / ".work" / "sr-iv-b" / "module-mips" / "srv6_core.ko"
SOURCE_DATE_EPOCH = "1760000000"
VERSION = "0.1.8"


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

    def build(self, name: str,
              version: str = VERSION) -> tuple[Path, Path]:
        out = self.tmp / name
        manifest = self.tmp / f"{name}.json"
        env = dict(os.environ)
        env.update({
            "EDGEOS_SRV6_VERSION": version,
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
        kmod = out / f"edgeos-srv6-kmod_{VERSION}_mipsel.deb"
        config = out / f"edgeos-srv6_{VERSION}_all.deb"
        self.assertTrue(kmod.is_file())
        self.assertTrue(config.is_file())
        data = json.loads(manifest.read_text())
        self.assertEqual(data["phase"], "H6")
        self.assertEqual(data["version"], VERSION)
        self.assertEqual(data["module"]["size"], 19452)
        self.assertEqual(data["module"]["sha256"], sha256(MODULE))
        r = subprocess.run(["sh", str(VALIDATE), str(out)], text=True,
                           capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("H6_PACKAGE_VALIDATE_PASS", r.stdout)

    def test_reproducible_package_hashes(self):
        one, _ = self.build("one")
        two, _ = self.build("two")
        for name in (f"edgeos-srv6-kmod_{VERSION}_mipsel.deb",
                     f"edgeos-srv6_{VERSION}_all.deb"):
            self.assertEqual(sha256(one / name), sha256(two / name),
                             f"{name} is not reproducible")

    def test_reproducible_without_epoch_env_across_seconds(self):
        # The builder's default epoch comes from git. It must be exported to
        # dpkg-deb, or the ar member seconds differ between builds.
        env = dict(os.environ)
        env.pop("SOURCE_DATE_EPOCH", None)
        outs = []
        for name in ("cross-one", "cross-two"):
            out = self.tmp / name
            manifest = self.tmp / f"{name}.json"
            e = dict(env)
            e.update({
                "EDGEOS_SRV6_VERSION": VERSION,
                "EDGEOS_SRV6_BUILD_OUT": str(out),
                "EDGEOS_SRV6_MANIFEST": str(manifest),
            })
            r = subprocess.run(
                ["sh", str(BUILD)], env=e, text=True,
                capture_output=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            outs.append(out)
            time.sleep(1.1)
        for name in (f"edgeos-srv6-kmod_{VERSION}_mipsel.deb",
                     f"edgeos-srv6_{VERSION}_all.deb"):
            self.assertEqual(
                sha256(outs[0] / name), sha256(outs[1] / name),
                f"{name} is not reproducible without an epoch env")

    def test_version_parameterization_and_control_pins(self):
        for version in ("0.1.0", "0.1.8"):
            out, manifest = self.build(f"v{version}", version)
            kmod = out / f"edgeos-srv6-kmod_{version}_mipsel.deb"
            config = out / f"edgeos-srv6_{version}_all.deb"
            self.assertTrue(kmod.is_file(), version)
            self.assertTrue(config.is_file(), version)
            self.assertEqual(
                subprocess.check_output(
                    ["dpkg-deb", "-f", str(kmod), "Version"], text=True
                ).strip(), version)
            self.assertEqual(
                subprocess.check_output(
                    ["dpkg-deb", "-f", str(config), "Version"], text=True
                ).strip(), version)
            depends = subprocess.check_output(
                ["dpkg-deb", "-f", str(config), "Depends"], text=True)
            self.assertIn(f"edgeos-srv6-kmod (= {version})", depends)
            self.assertEqual(
                json.loads(manifest.read_text())["version"], version)

    def test_post_hook_selects_source_by_session(self):
        root = self.tmp / "hookroot"
        sbin = root / "opt" / "vyatta" / "sbin"
        sbin.mkdir(parents=True)
        log = self.tmp / "hook.log"
        stub = sbin / "vyatta-srv6"
        stub.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> "
                        + str(log) + "\n")
        stub.chmod(0o755)
        hook = REPO / "packaging" / "h6" / "config" / "post-hook"
        base = dict(os.environ)
        base["EDGEOS_SRV6_TEST_ROOT"] = str(root)
        for key in ("CMD_WRAPPER_SESSION_ID", "VYATTA_EDIT_LEVEL",
                    "VYATTA_CONFIG_TMP", "VYATTA_TEMP_CONFIG_DIR"):
            base.pop(key, None)
        subprocess.run(
            ["sh", str(hook)],
            env=dict(base, CMD_WRAPPER_SESSION_ID="test"),
            check=True, timeout=30)
        self.assertEqual(log.read_text().strip(), "reconcile-working")
        log.unlink()
        subprocess.run(["sh", str(hook)], env=base, check=True, timeout=30)
        self.assertEqual(log.read_text().strip(), "reconcile-active")

    def test_package_contents(self):
        out, _ = self.build("contents")
        kmod = out / f"edgeos-srv6-kmod_{VERSION}_mipsel.deb"
        config = out / f"edgeos-srv6_{VERSION}_all.deb"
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
        hook = subprocess.run(
            ["dpkg-deb", "--fsys-tarfile", str(config)],
            capture_output=True, check=True).stdout
        self.assertIn(b"reconcile-active", hook)


if __name__ == "__main__":
    unittest.main(verbosity=2)
