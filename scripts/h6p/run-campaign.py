#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Bounded H6-P physical qualification controller.

The controller reuses the H4 physical transport/session and stages only the
experiment's topology/tools. SRv6 forwarding state is created by the native
EdgeOS configuration wrapper, never by the H4 harness. Run with the H4_*
private environment exported.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
H4_CONTROLLER = REPO / "scripts" / "h4" / "run-physical.py"
WORK = Path(os.environ.get(
    "H6P_WORK", Path.home() / "edgeos-srv6-private" / "h6p" / "run"))
CONFIG_WRAPPER = "/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper"
WRAP = "/opt/vyatta/sbin/vyatta-srv6"
DEBS = {
    "edgeos-srv6-kmod": REPO / "dist" / "h6" /
    "edgeos-srv6-kmod_0.1.0_mipsel.deb",
    "edgeos-srv6": REPO / "dist" / "h6" / "edgeos-srv6_0.1.0_all.deb",
}
ERX_UNDERLAY = os.environ.get("H4_ERX_UL", "vxlan900")
ERX_LOCAL = os.environ.get("H4_ERX_UL_ADDR", "")
PEER = os.environ.get("H4_MACVLAN_ADDR", "")
ERX_LOC = "2001:db8:9001:100"
JAYNE_LOC = "2001:db8:9001:200"
SID1 = f"{ERX_LOC}::1"
SIDX = f"{ERX_LOC}::2"
SID4 = f"{ERX_LOC}::4"
PEER_SID = f"{JAYNE_LOC}::1"
SERVICE = "2001:db8:4000::/64"
SVC1 = "2001:db8:4000::11"
SVC1X = "2001:db8:4000::13"
SERVICE_LINK = "2001:db8:4e01::/64"
SERVICE_NEXT = "2001:db8:4e01::2"
REMOTE_PREFIX = "2001:db8:5000::/64"
MAX_PACKET = 24
MAX_RATE = "20"


def log(msg: str) -> None:
    print(msg, flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "campaign.log").open("a", encoding="utf-8") as fh:
        fh.write(msg + "\n")


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_h4():
    os.environ.setdefault("H4_PHYSICAL_WORK", str(WORK / "h4"))
    spec = importlib.util.spec_from_file_location("h6p_h4", H4_CONTROLLER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h6p_h4"] = mod
    spec.loader.exec_module(mod)
    mod.WORK = WORK / "h4"
    mod.mod.WORK = WORK / "h4"
    mod.mod.REFERENCE_GUEST = False
    mod.mod.PRESERVE = False
    return mod


def guest(h4, cmd: str, timeout: int = 120) -> tuple[int | None, str]:
    return h4.guest(cmd, timeout=timeout)


def require(h4, cmd: str, token: str, timeout: int = 120) -> str:
    rc, out = guest(h4, cmd, timeout)
    if rc != 0 or token not in out:
        raise RuntimeError(f"command failed ({token}): {out[-800:]}")
    return out


def write_auth() -> dict:
    WORK.mkdir(parents=True, exist_ok=True)
    auth = {
        "schema": 1,
        "phase": "H6-P",
        "confirmed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "window_seconds": 7200,
        "scope": ["package", "native-cli", "functional", "security",
                  "rate-limit", "lifecycle", "restore"],
        "reboot": "NOT_TESTED",
        "save": False,
        "external_sid": False,
        "head": subprocess.check_output(
            ["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip(),
        "packages": {name: {"sha256": file_sha(path),
                            "size": path.stat().st_size}
                     for name, path in DEBS.items()},
        "h4_harness": file_sha(REPO / "test" / "h4" / "h4-legacy.sh"),
        "h6_reconciler": file_sha(REPO / "src" / "h6" / "vyatta-srv6"),
    }
    (WORK / "authorization.json").write_text(
        json.dumps(auth, indent=2, sort_keys=True) + "\n")
    return auth


def _apt_cmd(h4, cmd: str, timeout: int = 120) -> tuple[int | None, str]:
    return guest(h4, cmd, timeout)


def native_apply(h4, rate: bool = False) -> None:
    cmds = [
        "set service srv6 underlay " + ERX_UNDERLAY,
        "set service srv6 underlay-local " + ERX_LOCAL,
        "set service srv6 locator lab prefix " + ERX_LOC + "::/64",
        "set service srv6 remote-locator " + JAYNE_LOC + "::/64",
        "set service srv6 segment-list peer segment " + PEER_SID,
        "set service srv6 route " + REMOTE_PREFIX + " segment-list peer",
        "set service srv6 route " + REMOTE_PREFIX + " table 200",
        "set service srv6 route " + REMOTE_PREFIX + " device " + ERX_UNDERLAY,
        "set service srv6 local-sid " + SID1 + " behavior end-dt6",
        "set service srv6 local-sid " + SID1 + " table 100",
        "set service srv6 local-sid " + SID1 + " device h4a0",
        "set service srv6 local-sid " + SIDX + " behavior end-x",
        "set service srv6 local-sid " + SIDX + " nh6 " + PEER,
        "set service srv6 local-sid " + SIDX + " device " + ERX_UNDERLAY,
        "set service srv6 local-sid " + SID4 + " behavior end",
        "set service srv6 local-sid " + SID4 + " device h4a0",
        "set service srv6 service-table 100 route " + SERVICE +
        " device h4e1i",
        "set service srv6 service-table 100 route " + SERVICE +
        " via " + SERVICE_NEXT,
        "set service srv6 trust source " + PEER + "/128",
    ]
    if rate:
        cmds += ["set service srv6 rate-limit pps 10",
                 "set service srv6 rate-limit burst 5"]
    cmds += ["commit", "end"]
    all_cmds = " ; ".join(
        [f"{CONFIG_WRAPPER} begin"] + [f"{CONFIG_WRAPPER} {c}" for c in cmds])
    rc, out = guest(h4, f"export CMD_WRAPPER_SESSION_ID=h6p; {all_cmds}",
                    timeout=300)
    if rc != 0:
        raise RuntimeError(f"native commit failed: {out[-2000:]}")
    log("H6P_NATIVE_APPLY_OK")


def native_delete(h4) -> None:
    cmds = [f"{CONFIG_WRAPPER} begin",
            f"{CONFIG_WRAPPER} delete service srv6",
            f"{CONFIG_WRAPPER} commit",
            f"{CONFIG_WRAPPER} end"]
    rc, out = guest(h4, " ; ".join(cmds), timeout=300)
    if rc != 0:
        raise RuntimeError(f"native delete failed: {out[-2000:]}")
    log("H6P_NATIVE_DELETE_OK")


def preflight(h4) -> None:
    h4.open_session()
    state = h4.physical_resource_state()
    log("H6P_PREFLIGHT_RESOURCE " + json.dumps(state, sort_keys=True))
    require(h4, "uname -r", "4.14.54-UBNT")
    require(h4, "cat /etc/version", "EdgeRouter.ER-e50.v3.0.1.5862409")
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    require(h4, "ip -6 route show proto 99 | wc -l", "0")
    require(h4, "ip6tables -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo H6_ABSENT", "H6_ABSENT")
    h4.stop_guest()
    log("H6P_PREFLIGHT_PASS")


def arm_watchdog(h4) -> str:
    guest(h4, "mkdir -p /tmp/h6p; chmod 0777 /tmp/h6p")
    h4._scp(REPO / "scripts" / "h6p" / "recover.sh",
            "/tmp/h6p/recover.sh")
    guest(h4, "chmod +x /tmp/h6p/recover.sh")
    rc, out = guest(
        h4, "nohup sh -c 'sleep 7200; /tmp/h6p/recover.sh' "
            ">/tmp/h6p/watchdog.log 2>&1 &")
    if rc != 0:
        raise RuntimeError("cannot arm watchdog: " + out[-500:])
    time.sleep(1)
    rc, out = guest(
        h4, "ps w | grep -F 'sleep 7200' | grep -v grep | "
            "awk '{print $1}' | head -1", timeout=30)
    m = re.search(r"(?m)^\s*(\d+)\s*$", out)
    if not m:
        raise RuntimeError("cannot identify watchdog pid: " + out[-500:])
    pid = m.group(1)
    (WORK / "watchdog.pid").write_text(pid + "\n")
    log("H6P_WATCHDOG_ARMED " + pid)
    return pid


def disarm_watchdog(h4) -> None:
    path = WORK / "watchdog.pid"
    if not path.exists():
        return
    pid = path.read_text().strip()
    if pid:
        guest(h4, f"kill {pid} 2>/dev/null || true")
        log("H6P_WATCHDOG_DISARMED " + pid)


def run_recovery(h4) -> None:
    try:
        guest(h4, "test -x /tmp/h6p/recover.sh && sh /tmp/h6p/recover.sh",
              timeout=300)
        log("H6P_RECOVERY_RAN")
    except Exception as exc:  # noqa: BLE001
        log("H6P_RECOVERY_FAILED " + str(exc))


def execute(h4) -> None:
    if os.environ.get("H6P_PHYSICAL_AUTHORIZED") != "1":
        raise RuntimeError("H6P_PHYSICAL_AUTHORIZED=1 is required")
    auth = write_auth()
    log("H6P_AUTH " + json.dumps({
        "head": auth["head"], "window": auth["window_seconds"]}, sort_keys=True))
    h4.WORK.mkdir(parents=True, exist_ok=True)
    h4.open_session()
    h4.stage_guest()
    arm_watchdog(h4)
    h4.mod.HOST_INVARIANTS.update(h4.initial_ns_snapshot())
    h4.setup_host()
    require(h4, f"{h4.guest_env()}{h4.harness_cmd('h6p-prep')}",
            "H6P_TOPOLOGY_PASS", timeout=180)
    log("H6P_TOPOLOGY_OK")
    before_text = h4.guest("sha256sum /config/config.boot")[1]
    m = re.search(r"\b[0-9a-f]{64}\b", before_text)
    if not m:
        raise RuntimeError("cannot parse config hash")
    before = m.group(0)
    (WORK / "config.before.sha").write_text(before + "\n")
    log("H6P_CONFIG_BEFORE " + before)

    guest(h4, "mkdir -p /tmp/h6p")
    for name, path in DEBS.items():
        h4._scp(path, f"/tmp/h6p/{path.name}")
    for name, path in DEBS.items():
        want = file_sha(path)
        out = h4.guest(f"sha256sum /tmp/h6p/{path.name}")[1]
        m = re.search(r"\b[0-9a-f]{64}\b", out)
        got = m.group(0) if m else ""
        if got != want:
            raise RuntimeError(f"package hash mismatch {name}")
    rc, out = guest(h4, "test -e /usr/bin/dpkg && echo DPKG_OK")
    require(h4, "dpkg -l | grep -q '^ii  edgeos-srv6' && echo PRESENT "
                "|| echo PKG_ABSENT", "PKG_ABSENT")
    require(h4, "dpkg -i /tmp/h6p/edgeos-srv6-kmod_0.1.0_mipsel.deb",
            "Setting up edgeos-srv6-kmod", timeout=180)
    require(h4, "dpkg -i /tmp/h6p/edgeos-srv6_0.1.0_all.deb",
            "Setting up edgeos-srv6", timeout=180)
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    require(h4, "ip6tables -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo H6_ABSENT", "H6_ABSENT")
    after_text = h4.guest("sha256sum /config/config.boot")[1]
    m = re.search(r"\b[0-9a-f]{64}\b", after_text)
    after = m.group(0) if m else ""
    if before != after:
        raise RuntimeError("package installation changed config.boot")
    log("H6P_INSTALL_INERT_OK")

    native_apply(h4, rate=False)
    rc, out = guest(h4, f"{WRAP} status --json", timeout=120)
    log("H6P_STATUS_JSON " + out.strip()[-4000:])
    require(h4, "ip -6 route show proto 99 | wc -l", "5")
    require(h4, "ip6tables -t mangle -S EDGEOS-SRV6-BOUNDARY | grep -q "
                "edgeos-srv6-owned && echo BOUNDARY_OK", "BOUNDARY_OK", timeout=60)
    require(h4, f"{WRAP} module --json", '"loaded": 1')

    # Functional: native End.DT6 service delivery.
    h4.guest_recv_bg("h4e1", 5555, 8, "h6p-fwd")
    code = ("import socket; s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM);"
            f"s.sendto(b'H6P-FWD',('{SVC1}',5555))")
    rc, out = h4.mod.host(f"ip netns exec h4j0 python3 -c \"{code}\"")
    log("H6P_SEND rc=" + str(rc) + " " + out.strip()[-300:])
    recv = h4.guest_recv_out("h6p-fwd")
    log("H6P_RECV " + recv.strip()[-600:])
    if "RECEIVED" not in recv:
        raise RuntimeError("native End.DT6 forwarding did not deliver")
    log("H6P_FORWARD_END_DT6_PASS")

    # Status and cleanup.
    rc, out = guest(h4, f"{WRAP} status", timeout=120)
    log("H6P_STATUS " + out.strip()[-3000:])
    native_delete(h4)
    rc, out = guest(h4, f"{WRAP} withdraw --allow-enabled", timeout=180)
    log("H6P_WITHDRAW rc=" + str(rc) + " " + out.strip()[-1000:])
    require(h4, "ip -6 route show proto 99 | wc -l", "0")
    require(h4, "ip6tables -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo H6_ABSENT", "H6_ABSENT")
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    guest(h4, "dpkg -r edgeos-srv6 edgeos-srv6-kmod")
    require(h4, "dpkg -l | grep -q '^ii  edgeos-srv6' && echo PRESENT "
                "|| echo PKG_ABSENT", "PKG_ABSENT")
    log("H6P_RESTORE_OK")
    disarm_watchdog(h4)
    h4.cleanup_all()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    h4 = load_h4()
    try:
        if args.preflight:
            preflight(h4)
            return 0
        if args.execute:
            execute(h4)
            return 0
        if args.restore:
            h4.open_session()
            native_delete(h4)
            guest(h4, f"{WRAP} withdraw --allow-enabled")
            guest(h4, "dpkg -r edgeos-srv6 edgeos-srv6-kmod")
            h4.cleanup_all()
            return 0
        parser.print_help()
        return 2
    finally:
        try:
            h4.stop_guest()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
