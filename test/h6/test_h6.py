#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Off-device regression tests for the native H6 SRv6 extension.

No sudo, no network namespaces and no router access.  The real reconciler is
exercised through its JSON configuration source against a fake argv runtime.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SCRIPT = REPO / "src" / "h6" / "vyatta-srv6"
RUNNER = HERE / "fake-runner"
VALID = REPO / "examples" / "h6" / "valid-basic.json"


class H6Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="h6-test-"))
        self.module = self.tmp / "srv6_core.ko"
        self.module.write_bytes(b"H6TESTMODULE")
        self.sha = hashlib.sha256(self.module.read_bytes()).hexdigest()
        self.version = self.tmp / "version"
        self.version.write_text(
            "EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407\n")
        self.proc = self.tmp / "modules"
        self.proc.write_text("")
        self.state = self.tmp / "fake-state.json"
        self.log = self.tmp / "fake.log"
        self.fake_state = {
            "chains": {
                "mangle:PREROUTING": [],
                "filter:FORWARD": ["-j UNRELATED"],
                "filter:UNRELATED": ["-j ACCEPT"],
                "filter:INPUT": [],
            },
            "routes": {},
            "ifaddrs": {
                "h4e1i": ["2001:db8:4e01::2/64"],
                "vxlan900": ["2001:db8:9000::3/64"],
                "vxlan901": ["2001:db8:9000::4/64"],
            },
            "tunsrc": "::",
            "module": False,
            "module_refs": 0,
        }
        self.state.write_text(json.dumps(self.fake_state))
        self.sys = self.tmp / "sys"
        for dev in ("vxlan900", "vxlan901"):
            root = self.sys / "net" / "ipv6" / "conf" / dev
            root.mkdir(parents=True)
            (root / "seg6_enabled").write_text("0\n")
        self.env = dict(os.environ)
        self.env.update({
            "EDGEOS_SRV6_TEST_MODE": "1",
            "EDGEOS_SRV6_VERSION_FILE": str(self.version),
            "EDGEOS_SRV6_UNAME": "4.14.54-UBNT",
            "EDGEOS_SRV6_MODULE": str(self.module),
            "EDGEOS_SRV6_MODULE_SHA": self.sha,
            "EDGEOS_SRV6_MODULE_SIZE": str(len(self.module.read_bytes())),
            "EDGEOS_SRV6_STATE_DIR": str(self.tmp / "state"),
            "EDGEOS_SRV6_LOCK": str(self.tmp / "lock"),
            "EDGEOS_SRV6_IP": "ip",
            "EDGEOS_SRV6_IP6TABLES": "ip6tables",
            "EDGEOS_SRV6_RUN": str(RUNNER),
            "EDGEOS_SRV6_PROC_MODULES": str(self.proc),
            "EDGEOS_SRV6_API": str(self.tmp / "my_cli_shell_api"),
            "EDGEOS_SRV6_PROC_SYS": str(self.sys),
            "H6_FAKE_API_WORKING": str(HERE / "api-working.json"),
            "H6_FAKE_API_ACTIVE": str(HERE / "api-active.json"),
            "H6_FAKE_STATE": str(self.state),
            "H6_FAKE_LOG": str(self.log),
            "H6_FAKE_PROC_MODULES": str(self.proc),
        })
        self.valid = self.tmp / "valid.json"
        shutil.copyfile(VALID, self.valid)
        self.disabled = self.tmp / "disabled.json"
        self.disabled.write_text(json.dumps({"disabled": True}))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args: str, env: dict | None = None):
        e = dict(self.env)
        if env:
            e.update(env)
        return subprocess.run(
            ["perl", str(SCRIPT), *args], env=e, text=True,
            capture_output=True, timeout=60)

    def fake_log(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in
                self.log.read_text().splitlines() if line.strip()]

    def mutating(self) -> list[list[str]]:
        out = []
        for entry in self.fake_log():
            argv = entry["argv"]
            base = os.path.basename(argv[0]) if argv else ""
            if base in ("ip6tables", "insmod", "rmmod"):
                if any(x in argv for x in ("-A", "-I", "-D", "-N", "-F",
                                           "-X")):
                    out.append(argv)
                elif base in ("insmod", "rmmod"):
                    out.append(argv)
            elif base == "ip" and "route" in argv and any(
                    x in argv for x in ("replace", "del", "add")):
                out.append(argv)
            elif base == "ip" and "tunsrc" in argv and "set" in argv:
                out.append(argv)
        return out

    def test_valid_config_accepts(self):
        r = self.run_cli("validate-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("valid", r.stdout)

    def test_invalid_config_rejects(self):
        cfg = json.loads(self.valid.read_text())
        cfg["trust_sources"] = []
        path = self.tmp / "bad.json"
        path.write_text(json.dumps(cfg))
        r = self.run_cli("validate-working", "--config", str(path))
        self.assertEqual(r.returncode, 1)
        self.assertIn("trust source", r.stderr)

    def test_hostile_ifname_rejected_without_execution(self):
        cfg = json.loads(self.valid.read_text())
        cfg["routes"][0]["device"] = "vxlan900;touch /tmp/h6-pwn"
        path = self.tmp / "hostile.json"
        path.write_text(json.dumps(cfg))
        r = self.run_cli("validate-working", "--config", str(path))
        self.assertEqual(r.returncode, 1)
        self.assertIn("invalid route device", r.stderr)
        self.assertFalse(Path("/tmp/h6-pwn").exists())

    def test_apply_and_status(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.tmp / "state" / "state.json").exists())
        fake = json.loads(self.state.read_text())
        self.assertIn("mangle:EDGEOS-SRV6-BOUNDARY", fake["chains"])
        self.assertIn("filter:EDGEOS-SRV6-INNER", fake["chains"])
        self.assertTrue(fake["module"])
        r = self.run_cli("status", "--json", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        status = json.loads(r.stdout)
        self.assertEqual(status["config_valid"], 1)
        self.assertEqual(status["module_loaded"], 1)
        self.assertTrue(status["owned_sids"] >= 3)
        self.assertTrue(status["owned_routes"] >= 1)

    def test_apply_is_idempotent(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.log.write_text("")
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.mutating(), [])

    def test_golden_h4_order_and_commands(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        cmds = [" ".join(c) for c in self.mutating()]
        joined = "\n".join(cmds)
        self.assertIn("-t mangle -N EDGEOS-SRV6-BOUNDARY", joined)
        self.assertIn("-t filter -N EDGEOS-SRV6-INNER", joined)
        self.assertIn("-I PREROUTING 1 -j EDGEOS-SRV6-BOUNDARY", joined)
        self.assertIn("-I FORWARD 1 -j EDGEOS-SRV6-INNER", joined)
        self.assertIn("insmod", joined)
        self.assertIn("action End.DT6 table 100 dev h4a0", joined)
        self.assertIn("action End.X nh6 fd00::1 dev vxlan900", joined)
        self.assertIn("action End dev h4a0", joined)
        self.assertIn("2001:db8:4000::/64 encap seg6 mode encap", joined)
        self.assertIn("2001:db8:4e01::/64 dev h4e1i", joined)
        # Boundary jump precedes module and forwarding.
        jump = next(i for i, c in enumerate(cmds) if "-I PREROUTING" in c)
        mod = next(i for i, c in enumerate(cmds) if c.startswith("insmod"))
        fwd = next(i for i, c in enumerate(cmds)
                   if "action End.DT6" in c)
        self.assertLess(jump, mod)
        self.assertLess(mod, fwd)

    def test_withdraw_removes_only_owned_state(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("withdraw", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        fake = json.loads(self.state.read_text())
        self.assertNotIn("mangle:EDGEOS-SRV6-BOUNDARY", fake["chains"])
        self.assertNotIn("filter:EDGEOS-SRV6-INNER", fake["chains"])
        self.assertIn("filter:UNRELATED", fake["chains"])
        self.assertIn("-j UNRELATED", fake["chains"]["filter:FORWARD"])
        self.assertFalse((self.tmp / "state" / "state.json").exists())

    def test_rollback_leaves_immutable_residue(self):
        r = self.run_cli(
            "reconcile-working", "--config", str(self.valid),
            env={"H6_FAIL_MATCH": "End.DT6"})
        self.assertEqual(r.returncode, 1)
        state = json.loads((self.tmp / "state" / "state.json").read_text())
        self.assertTrue(state.get("residue"))
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stderr, r"interrupted operation|residue")

    def test_seg6_enabled_is_owned_and_restored(self):
        path = self.sys / "net" / "ipv6" / "conf" / "vxlan900" / "seg6_enabled"
        self.assertEqual(path.read_text().strip(), "0")

        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(path.read_text().strip(), "1")
        status = json.loads(self.run_cli(
            "status", "--json", "--config", str(self.valid)).stdout)
        self.assertEqual(status["seg6_enabled"], "1")

        r = self.run_cli("withdraw", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(path.read_text().strip(), "0")

        path.write_text("1\n")
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("withdraw", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(path.read_text().strip(), "1")

    def test_empty_config_withdraws_owned_state(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        empty = self.tmp / "empty.json"
        empty.write_text("{}")
        r = self.run_cli("validate-working", "--config", str(empty))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("absent", r.stdout)
        r = self.run_cli("reconcile-working", "--config", str(empty))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.tmp / "state" / "state.json").exists())
        fake = json.loads(self.state.read_text())
        self.assertNotIn("mangle:EDGEOS-SRV6-BOUNDARY", fake["chains"])
        self.assertIn("filter:UNRELATED", fake["chains"])

    def test_disabled_config_withdraws(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("reconcile-working", "--config",
                         str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.tmp / "state" / "state.json").exists())
        fake = json.loads(self.state.read_text())
        self.assertNotIn("mangle:EDGEOS-SRV6-BOUNDARY", fake["chains"])

    def test_plan_is_json_and_ordered(self):
        r = self.run_cli("plan", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertTrue(plan["boundary"])
        self.assertTrue(plan["inner"])
        self.assertEqual(len(plan["jumps"]), 2)
        self.assertTrue(plan["forwarding"])
        first = " ".join(str(x) for x in plan["boundary"][0])
        self.assertIn("hashlimit", first)
        # The boundary must start with SID accepts, not a service DROP.
        sid = " ".join(str(x) for x in plan["boundary"][1])
        self.assertIn("-d 2001:db8:9001:100::1/128", sid)
        self.assertIn("-j ACCEPT", sid)

    def test_withdraw_respects_module_references(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.proc.write_text("srv6_core 11387 2 - Live 0x00000000 (O)\n")
        fake = json.loads(self.state.read_text())
        fake["module_refs"] = 2
        self.state.write_text(json.dumps(fake))
        self.log.write_text("")
        r = self.run_cli("withdraw", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        cmds = [" ".join(str(x) for x in c) for c in self.mutating()]
        self.assertFalse(any(c.startswith("rmmod") for c in cmds))
        fake = json.loads(self.state.read_text())
        self.assertTrue(fake["module"])

    def test_interrupted_journal_refuses_then_withdraw_recovers(self):
        state_dir = self.tmp / "state"
        state_dir.mkdir()
        (state_dir / "journal.json").write_text(json.dumps({
            "schema": 1, "operation": "apply", "phase": "applying",
            "started": "2026-12-02T00:00:00Z",
        }))
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 1)
        self.assertIn("interrupted operation", r.stderr)
        r = self.run_cli("withdraw", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((state_dir / "journal.json").exists())
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_reassert_without_config_withdraws(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("reassert", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.tmp / "state" / "state.json").exists())
        fake = json.loads(self.state.read_text())
        self.assertNotIn("mangle:EDGEOS-SRV6-BOUNDARY", fake["chains"])

    def test_status_health_and_exit_codes(self):
        empty = self.tmp / "empty.json"
        empty.write_text("{}")
        r = self.run_cli("status", "--json", "--config", str(empty))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["health"], "unconfigured")
        r = self.run_cli("status", "--json", "--config",
                         str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["health"], "disabled")

        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("status", "--json", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        status = json.loads(r.stdout)
        self.assertEqual(status["health"], "ok")
        self.assertEqual(status["firewall"]["in_sync"], 1)
        self.assertEqual(status["firewall"]["out_of_sync"], 0)
        self.assertTrue(status["module"]["hash_ok"])

        fake = json.loads(self.state.read_text())
        fake["chains"]["mangle:EDGEOS-SRV6-BOUNDARY"].pop()
        self.state.write_text(json.dumps(fake))
        r = self.run_cli("status", "--json", "--config", str(self.valid))
        self.assertEqual(r.returncode, 1)
        status = json.loads(r.stdout)
        self.assertEqual(status["health"], "degraded")
        self.assertEqual(status["firewall"]["out_of_sync"], 1)
        self.assertIn("firewall out of sync", status["health_reasons"])

    def test_status_reports_invalid_and_post_hook(self):
        cfg = json.loads(self.valid.read_text())
        cfg["trust_sources"] = []
        bad = self.tmp / "bad-status.json"
        bad.write_text(json.dumps(cfg))
        r = self.run_cli("status", "--json", "--config", str(bad))
        self.assertEqual(r.returncode, 1)
        status = json.loads(r.stdout)
        self.assertEqual(status["health"], "failed")
        self.assertEqual(status["config_valid"], 0)
        self.assertTrue(status["config_errors"])

        hook = self.tmp / "90-edgeos-srv6"
        hook.write_text("#!/bin/sh\n")
        r = self.run_cli("status", "--json", "--config", str(self.valid),
                         env={"EDGEOS_SRV6_POST_HOOK": str(hook)})
        status = json.loads(r.stdout)
        self.assertEqual(status["post_hook"]["installed"], 1)
        self.assertEqual(status["post_hook"]["path"], str(hook))

    def test_show_commands_are_read_only_json(self):
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.log.write_text("")
        for command in ("routes", "sids", "segment-lists", "firewall",
                        "module", "config"):
            r = self.run_cli(command, "--json", "--config", str(self.valid))
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["schema"], 1, command)
        self.assertEqual(self.mutating(), [])

        r = self.run_cli("routes", "--json", "--config", str(self.valid))
        routes = json.loads(r.stdout)
        self.assertEqual(routes["configured"][0]["prefix"],
                         "2001:db8:4000::/64")
        self.assertTrue(routes["owned"])

        r = self.run_cli("sids", "--json", "--config", str(self.valid))
        sids = json.loads(r.stdout)
        self.assertEqual(len(sids["configured"]), 3)
        self.assertTrue(sids["owned"])

        r = self.run_cli("segment-lists", "--json", "--config",
                         str(self.valid))
        lists = json.loads(r.stdout)["segment_lists"]
        self.assertEqual(len(lists["two"]), 2)

        r = self.run_cli("firewall", "--json", "--config", str(self.valid))
        firewall = json.loads(r.stdout)["firewall"]
        self.assertEqual(firewall["in_sync"], 1)
        self.assertEqual(firewall["boundary_chain_name"],
                         "EDGEOS-SRV6-BOUNDARY")

        r = self.run_cli("module", "--json", "--config", str(self.valid))
        module = json.loads(r.stdout)["module"]
        self.assertEqual(module["loaded"], 1)
        self.assertEqual(module["hash_ok"], 1)

        r = self.run_cli("config", "--json", "--config", str(self.valid))
        self.assertEqual(json.loads(r.stdout)["config"]["underlay"],
                         "vxlan900")

    def test_show_templates_dispatch_read_only_commands(self):
        root = REPO / "templates" / "op" / "show" / "srv6"
        for command in ("status", "routes", "sids", "segment-lists",
                        "firewall", "module", "config"):
            text = (root / command / "node.def").read_text()
            self.assertIn(
                f"run: /opt/vyatta/sbin/vyatta-srv6 {command}\n", text)

    def test_fake_api_working_and_active(self):
        r = self.run_cli("validate-working")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertEqual(len(plan["jumps"]), 2)

        r = self.run_cli("reconcile-working")
        self.assertEqual(r.returncode, 0, r.stderr)
        status = json.loads(self.run_cli("status", "--json").stdout)
        self.assertEqual(status["health"], "ok")
        fake = json.loads(self.state.read_text())
        boundary = "\n".join(fake["chains"]["mangle:EDGEOS-SRV6-BOUNDARY"])
        self.assertIn("vxlan900", boundary)

        r = self.run_cli("reconcile-active")
        self.assertEqual(r.returncode, 0, r.stderr)
        fake = json.loads(self.state.read_text())
        boundary = "\n".join(fake["chains"]["mangle:EDGEOS-SRV6-BOUNDARY"])
        self.assertIn("vxlan901", boundary)
        active = json.loads(self.run_cli(
            "status", "--json", "--source", "active").stdout)
        self.assertEqual(active["health"], "ok")
        working = json.loads(self.run_cli("status", "--json").stdout)
        self.assertEqual(working["committed_not_applied"], 1)

    def test_fake_api_fail_closed(self):
        r = self.run_cli("validate-working",
                         env={"H6_FAKE_API_FAIL": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("fake my_cli_shell_api failure", r.stderr)
        self.assertIn("configuration API", r.stderr)

    def test_simulated_forwarding_model_is_labeled(self):
        """Off-device model over fake routes; not hardware forwarding."""
        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        fake = json.loads(self.state.read_text())

        def lookup(prefix: str, table: str = "main") -> str:
            return fake["routes"].get(f"{prefix}|{table}", "")

        service = lookup("2001:db8:4e01::/64", "100")
        self.assertIn("dev h4e1i", service)
        sid = lookup("2001:db8:9001:100::1/128", "100")
        self.assertIn("seg6local action End.DT6 table 100 dev h4a0", sid)
        encap = lookup("2001:db8:4000::/64", "100")
        self.assertIn("encap seg6 mode encap", encap)
        self.assertIn("dev vxlan900", encap)

    def test_unrelated_route_and_table_preserved(self):
        fake = json.loads(self.state.read_text())
        fake["routes"]["2001:db8:ffff::/64|main"] = \
            "ip -6 route replace 2001:db8:ffff::/64 dev vxlan900"
        fake["routes"]["2001:db8:eeee::/64|200"] = \
            "ip -6 route replace 2001:db8:eeee::/64 dev vxlan900 table 200"
        fake["chains"]["filter:UNRELATED"] = ["-j ACCEPT"]
        self.state.write_text(json.dumps(fake))

        r = self.run_cli("reconcile-working", "--config", str(self.valid))
        self.assertEqual(r.returncode, 0, r.stderr)
        fake = json.loads(self.state.read_text())
        self.assertIn("2001:db8:ffff::/64|main", fake["routes"])
        self.assertIn("2001:db8:eeee::/64|200", fake["routes"])

        r = self.run_cli("withdraw", "--config", str(self.disabled))
        self.assertEqual(r.returncode, 0, r.stderr)
        fake = json.loads(self.state.read_text())
        self.assertIn("2001:db8:ffff::/64|main", fake["routes"])
        self.assertIn("2001:db8:eeee::/64|200", fake["routes"])
        self.assertIn("filter:UNRELATED", fake["chains"])

    def test_phase_docs_registered_and_sanitized(self):
        required = ("README.md", "architecture.md", "configuration.md",
                    "security.md", "packaging.md", "operations.md",
                    "limitations.md", "qualification.md")
        for name in required:
            self.assertTrue((REPO / "docs" / "phase-h6" / name).is_file(),
                            name)
        self.assertIn("phase-h6", (REPO / "scripts" / "ci" /
                                   "check-docs.py").read_text())
        self.assertIn("phase-h6/", (REPO / "docs" / "README.md").read_text())
        self.assertIn("H6", (REPO / "CHANGELOG.md").read_text())
        self.assertIn("spec/h6/", (REPO / "scripts" / "ci" /
                                   "check-publication.py").read_text())
        manifest = json.loads(
            (REPO / "manifests" / "h6" / "qualification.json").read_text())
        self.assertEqual(manifest["fragment_policy"], "unverified")
        self.assertIn("off-device", manifest["evidence_labels"])

        r = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "ci" /
                                 "check-docs.py")],
            cwd=REPO, text=True, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "ci" /
                                 "check-publication.py")],
            cwd=REPO, text=True, capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
