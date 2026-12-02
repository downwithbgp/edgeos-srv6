#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Off-device end-to-end rehearsal of the H5 campaign controller.

The rehearsal builds a disposable namespace topology that mirrors the physical
layout closely enough for the H5 layer:

    host initial namespace (ER-X main stand-in)
      |  veth ul-erx/h4j0u
      +-- h4j0 (Jayne underlay) --- h5j1 client 2001:db8:5001::21
      +-- h5e1 receiver 2001:db8:5000::11

It then runs the real ``H5Campaign.execute()`` with only the H4 physical
lifecycle (SSH, module staging/insertion, H4 harness) replaced by local
equivalents.  The H5 setup, precheck, traffic, collection, cleanup and
failure-path teardown are the committed controller code.

This driver requires passwordless sudo and the host's ip/ip6tables/iperf3.  It
does not touch the physical router or any production interface.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONTROLLER = HERE / "run-campaign.py"
HARNESS = REPO / "test" / "h5" / "h5-harness.sh"

# The host initial namespace stands in for the ER-X main namespace.  This
# avoids the invalid nested-netns peer reference that `ip netns add` produces
# when invoked from a non-initial namespace.  Only H5-owned chains and
# documentation-prefix routes are added, and they are removed on cleanup.
JAYNE_NS = "h4j0"
RECEIVER_NS = "h5e1"
CLIENT_NS = "h5j1"
UNDERLAY_ERX = "ul-erx"
UNDERLAY_JAYNE = "h4j0u"
ERX_UL_ADDR = "2001:db8:9000::1"
JAYNE_UL_ADDR = "2001:db8:9000::3"
ROUTE_PROTO = "98"


def run(argv: list[str], timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(argv, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout)


def sudo(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return run(["sudo", "-n", *argv], timeout=timeout)


def netns_exec(ns: str, cmd: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return sudo("ip", "netns", "exec", ns, "sh", "-c", cmd, timeout=timeout)


def namespaces() -> list[str]:
    r = sudo("ip", "netns", "list")
    return [line.split()[0] for line in r.stdout.splitlines() if line.strip()]


def cleanup_local(verbose: bool = False) -> None:
    """Remove only the rehearsal-owned H5 state on the host and namespaces."""
    # The host initial namespace is the ER-X main stand-in.  Remove only the
    # H5-owned chains and documentation-prefix routes; other host rules are
    # untouched.
    for args in (
            ("-t", "mangle", "-D", "PREROUTING", "-j", "H5_BOUNDARY"),
            ("-t", "mangle", "-F", "H5_BOUNDARY"),
            ("-t", "mangle", "-X", "H5_BOUNDARY"),
            ("-D", "FORWARD", "-j", "H5_INNER"),
            ("-F", "H5_INNER"),
            ("-X", "H5_INNER"),
    ):
        sudo("ip6tables", *args)
    sudo("ip", "-6", "route", "del", "2001:db8:5000::11/128",
         "proto", ROUTE_PROTO)
    sudo("ip", "-6", "route", "del", "2001:db8:5001::21/128",
         "proto", ROUTE_PROTO)
    for ns in (RECEIVER_NS, CLIENT_NS, JAYNE_NS):
        if ns in namespaces():
            sudo("ip", "netns", "del", ns)
    for dev in (UNDERLAY_ERX, UNDERLAY_JAYNE, "h5e1i", "h5j1i"):
        sudo("ip", "link", "del", dev)
    if verbose:
        print("LOCAL_CLEANUP namespaces=" + ",".join(namespaces()))


def local_setup() -> None:
    """Create the Jayne stand-in and the host-side ER-X underlay."""
    cleanup_local()
    r = sudo("ip", "netns", "add", JAYNE_NS)
    if r.returncode != 0:
        raise RuntimeError(f"namespace add failed: {r.stdout}")
    netns_exec(JAYNE_NS, "ip link set lo up; "
               "sysctl -qw net.ipv6.conf.all.forwarding=1; "
               "sysctl -qw net.ipv6.conf.default.dad_transmits=0; "
               "sysctl -qw net.ipv6.conf.all.dad_transmits=0")
    r = sudo("ip", "link", "add", UNDERLAY_ERX, "type", "veth",
             "peer", "name", UNDERLAY_JAYNE)
    if r.returncode != 0:
        raise RuntimeError(f"underlay veth failed: {r.stdout}")
    sudo("ip", "link", "set", UNDERLAY_JAYNE, "netns", JAYNE_NS)
    sudo("sysctl", "-qw", "net.ipv6.conf.all.forwarding=1")
    sudo("sh", "-c",
         f"echo 0 > /proc/sys/net/ipv6/conf/{UNDERLAY_ERX}/dad_transmits")
    sudo("ip", "link", "set", UNDERLAY_ERX, "up")
    sudo("ip", "-6", "addr", "add", f"{ERX_UL_ADDR}/64",
         "dev", UNDERLAY_ERX, "nodad")
    netns_exec(JAYNE_NS,
               f"ip link set {UNDERLAY_JAYNE} up; "
               f"ip -6 addr add {JAYNE_UL_ADDR}/64 "
               f"dev {UNDERLAY_JAYNE} nodad")
    # h5e1 is created by the harness in the host initial namespace (ER-X main
    # stand-in); h5j1 is created by the controller's setup_h5_host.


def local_cleanup_all() -> bool:
    cleanup_local()
    return True


def local_guest(cmd: str, timeout: int = 120) -> tuple[int, str]:
    try:
        r = run(["sudo", "-n", "sh", "-c", cmd], timeout=timeout)
        return r.returncode, r.stdout
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"


def local_scp(local: Path, remote: str) -> None:
    Path(remote).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(local, remote)
    os.chmod(remote, 0o755)


def local_resource_state() -> dict:
    # The rehearsal is not a memory-pressure qualification; use a safe
    # synthetic state so the real safety checks exercise their passing path.
    return {
        "mem_available_kb": 120000,
        "rootfs_free_kb": 200000,
        "tmp_free_kb": 120000,
        "load": 0.2,
        "shmem_kb": 4096,
        "oom_kill": 0,
        "dmesg_fail": 0,
    }


class DummyWatchdog:
    def __init__(self, *_args, **_kwargs):
        self.stop_event = threading.Event()

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def set_current(self, _proc) -> None:
        pass


def local_post_verify(campaign) -> None:
    ns = namespaces()
    present = [name for name in (JAYNE_NS, RECEIVER_NS, CLIENT_NS)
               if name in ns]
    state = sudo(
        "sh", "-c",
        "ip6tables -t mangle -S H5_BOUNDARY >/dev/null 2>&1 && "
        "echo H5_CHAIN_PRESENT; "
        "ip6tables -S H5_INNER >/dev/null 2>&1 && echo H5_INNER_PRESENT; "
        "ip -6 route show 2001:db8:5000::11/128 2>/dev/null | grep -q . && "
        "echo H5_ROUTE_PRESENT; "
        "ip -6 route show 2001:db8:5001::21/128 2>/dev/null | grep -q . && "
        "echo H5_REVERSE_PRESENT")
    campaign.post = {
        "local_namespaces_absent": not present,
        "local_h5_state_absent": not state.stdout.strip(),
        "local_namespaces": present,
        "local_h5_state": state.stdout.strip().splitlines(),
    }
    campaign.post_ok = (campaign.post["local_namespaces_absent"]
                        and campaign.post["local_h5_state_absent"])
    campaign.h4.mod.record("H5 local post-run state", campaign.post_ok,
                           str(campaign.post))


def patch_h4(h4) -> None:
    h4.ERX_USER = "root"
    h4.ERX_HOST = "local-rehearsal"
    h4.ERX_UL = UNDERLAY_ERX
    h4.ERX_UL_ADDR = ERX_UL_ADDR
    h4.MACVLAN_ADDR = JAYNE_UL_ADDR
    h4.JAYNE_UL_ADDR = JAYNE_UL_ADDR
    h4.UNDERLAY_PREFIX = "2001:db8:9000::/64"
    h4.open_session = lambda: None
    h4.stop_guest = lambda: None
    h4.verify_target_utilities = lambda: None
    h4.refuse_existing_state = lambda: None
    h4.physical_resource_gate = lambda phase, raise_on_fail=True: True
    h4.headroom_gate = lambda phase, staged: True
    def setup_host_local() -> None:
        local_setup()
        r = run(["sudo", "-n", "ip", "link", "show", UNDERLAY_ERX])
        m = re.search(r"link/ether ([0-9a-fA-F:]{17})", r.stdout)
        if not m:
            raise RuntimeError("local underlay MAC unavailable")
        h4.ERX_MAC = m.group(1)

    h4.setup_host = setup_host_local
    h4.stage_guest = lambda: 0
    h4.capture_erx = lambda label: True
    h4.insert_module = lambda: None
    h4.setup_guest = lambda skip_inner=False: None
    h4.cleanup_all = local_cleanup_all
    h4.initial_ns_snapshot = lambda: {}
    h4.physical_resource_state = local_resource_state
    h4.physical_health_keys = lambda _values: {}
    h4.check_health = lambda _health: ([], [])
    h4.guest = local_guest
    h4._scp = local_scp
    h4.PRE_CAPTURE_TAKEN = False


def load_controller():
    spec = importlib.util.spec_from_file_location("h5_rehearsal_controller",
                                                  CONTROLLER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h5_rehearsal_controller"] = mod
    spec.loader.exec_module(mod)
    return mod


def reduced_cases(rc):
    cases = rc.build_cases()
    udp = [c for c in cases
           if c.path == "ipv6-vxlan" and c.proto == "udp"][:2]
    tcp = [c for c in cases
           if c.path == "ipv6-vxlan" and c.proto == "tcp"][:1]
    latency = [c for c in cases if c.path == "ipv6-vxlan-latency"][:1]
    return udp + tcp + latency


def prepare(failure: bool) -> tuple[object, object, Path]:
    work = Path(tempfile.mkdtemp(prefix="h5-rehearsal-", dir="/tmp"))
    manifest = work / "campaign.json"
    manifest.write_text(json.dumps({
        "confirmation": {
            "confirmed": True,
            "confirmed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                          time.gmtime()),
        },
        "campaign": {"duration_minutes": 120},
        "renewed_campaign": {"attempts": []},
    }, indent=2) + "\n", encoding="utf-8")
    os.environ["H5_WORK"] = str(work / "run")
    os.environ["H5_LOCK"] = str(work / "campaign.lock")
    os.environ["H5_CAMPAIGN_MANIFEST"] = str(manifest)
    os.environ["H5_PHYSICAL_AUTHORIZED"] = "1"
    os.environ["H5_MAINTENANCE_DEADLINE"] = time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))
    rc = load_controller()
    h4 = rc.load_h4()
    patch_h4(h4)
    rc.load_h4 = lambda: h4
    rc.Watchdog = DummyWatchdog
    campaign = rc.H5Campaign(attempt=1, max_seconds=1800,
                             max_mbps=50, max_pps=10000)
    campaign.cases = reduced_cases(rc)
    campaign.post_verify = lambda: local_post_verify(campaign)

    def srv6_setup_skip() -> None:
        campaign.h4.mod.log(
            "H5_SRV6_SKIPPED_LOCAL physical module required")

    def srv6_precheck_skip() -> None:
        campaign.h4.mod.log(
            "H5_SRV6_PRECHECK_SKIPPED_LOCAL physical module required")

    orig_run_cases = campaign.run_cases

    def run_cases(family: str | None = None) -> None:
        if family == "srv6":
            campaign.h4.mod.log(
                "H5_SRV6_CASES_SKIPPED_LOCAL physical module required")
            campaign.results.append({
                "id": "srv6-family-local-skip", "path": "srv6-family",
                "proto": "skip", "size": 0, "rate_mbps": 0,
                "duration": 0, "rep": 0, "warmup": 0,
                "direction": "forward", "external_generator": True,
                "valid": False, "optional": True, "client": {},
                "server": {}, "stats": {}, "resource": {}, "host": {},
                "notes": "SKIPPED: physical module required",
            })
            return
        orig_run_cases(family)

    campaign.setup_h5_srv6 = srv6_setup_skip
    campaign.precheck_srv6 = srv6_precheck_skip
    campaign.run_cases = run_cases
    if failure:
        def injected() -> None:
            raise rc.HarnessError("injected local precheck failure")
        campaign.precheck_baseline = injected
    return rc, campaign, work


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--failure", action="store_true",
                        help="inject a precheck failure and verify restoration")
    args = parser.parse_args()
    cleanup_local(verbose=True)
    rc, campaign, work = prepare(args.failure)
    try:
        rc_code = campaign.execute()
    finally:
        cleanup_local(verbose=True)
    summary_path = work / "run" / "campaign.json"
    ok = True
    if not summary_path.is_file():
        print("REHEARSAL_FAIL no campaign summary")
        return 1
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    print("REHEARSAL_SUMMARY " + json.dumps({
        "failure_path": args.failure,
        "controller_rc": rc_code,
        "aborted": summary.get("aborted"),
        "stop_reason": summary.get("stop_reason"),
        "cases": len(summary.get("cases", [])),
        "baseline_cleanup_ok": summary.get("baseline_cleanup_ok"),
        "srv6_cleanup_ok": summary.get("srv6_cleanup_ok"),
        "h5_cleanup_ok": summary.get("h5_cleanup_ok"),
        "teardown_ok": summary.get("teardown_ok"),
        "post_ok": summary.get("post_ok"),
        "setup_cycles": summary.get("setup_cycles"),
        "module_insertion_cycles": summary.get("module_insertion_cycles"),
        "performance_exposure_s": summary.get("performance_exposure_s"),
    }, sort_keys=True))
    if args.failure:
        # A precheck failure is expected; restoration must still pass.
        ok = (rc_code != 0 and summary.get("aborted") is True
              and summary.get("h5_cleanup_ok") is True
              and summary.get("teardown_ok") is True
              and summary.get("post_ok") is True)
    else:
        ok = (rc_code == 0 and summary.get("aborted") is False
              and summary.get("h5_cleanup_ok") is True
              and summary.get("teardown_ok") is True
              and summary.get("post_ok") is True
              and len(summary.get("cases", [])) >= 1)
    print("REHEARSAL " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
