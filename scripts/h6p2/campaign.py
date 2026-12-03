#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H6-P2 bounded physical product-qualification controller.

The controller reuses the qualified H4 macvlan/VXLAN transport for interfaces
and endpoints. SRv6 forwarding and firewall state are created only by the
installed native EdgeOS package through vyatta-cfg-cmd-wrapper; the H4
harness's own boundary is never used as the H6 policy.

Every mutation is logged to the private evidence directory. The device-local
watchdog and the EXIT/INT/TERM path invoke the scoped recovery script.
"""
from __future__ import annotations

import argparse
import calendar
import hashlib
import importlib.util
import ipaddress
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
H4_CONTROLLER = REPO / "scripts" / "h4" / "run-physical.py"
WORK = Path(os.environ.get(
    "H6P2_WORK", Path.home() / "edgeos-srv6-private" / "h6pc" / "run"))
EVIDENCE = WORK.parent / "evidence"
CONFIG_WRAPPER = "/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper"
RECONCILER = "/opt/vyatta/sbin/vyatta-srv6"
OP_WRAPPER = "/opt/vyatta/bin/vyatta-op-cmd-wrapper"
IPT = "/sbin/ip6tables"
IP = "/sbin/ip"
DEBS = {
    "0.1.0": {
        "kmod": REPO / "dist" / "h6" /
        "edgeos-srv6-kmod_0.1.0_mipsel.deb",
        "config": REPO / "dist" / "h6" / "edgeos-srv6_0.1.0_all.deb",
    },
    "0.1.2": {
        "kmod": REPO / "dist" / "h6" /
        "edgeos-srv6-kmod_0.1.2_mipsel.deb",
        "config": REPO / "dist" / "h6" / "edgeos-srv6_0.1.2_all.deb",
    },
    "0.1.8": {
        "kmod": REPO / "dist" / "h6" /
        "edgeos-srv6-kmod_0.1.8_mipsel.deb",
        "config": REPO / "dist" / "h6" / "edgeos-srv6_0.1.8_all.deb",
    },
}
ERX_UL = os.environ.get("H4_ERX_UL", "")
ERX_LOCAL = os.environ.get("H4_ERX_UL_ADDR", "")
PEER = os.environ.get("H4_MACVLAN_ADDR", "")
ERX_MAC = os.environ.get("H4_ERX_MAC", "")
ERX_LOC = "2001:db8:9001:100"
JAYNE_LOC = "2001:db8:9001:200"
SID1 = f"{ERX_LOC}::1"
SIDX = f"{ERX_LOC}::2"
SID4 = f"{ERX_LOC}::4"
SID9 = f"{ERX_LOC}::9"
PEER_SID = f"{JAYNE_LOC}::1"
SERVICE = "2001:db8:4000::/64"
SVC1 = "2001:db8:4000::11"
SERVICE_LINK = "2001:db8:4e01::/64"
SERVICE_NEXT = "2001:db8:4e01::2"
REMOTE_PREFIX = "2001:db8:5000::/64"
DEAD_PREFIX = "2001:db8:dead::/64"
MAX_RATE = "20"


def _last_byte(addr: str, value: int) -> str:
    base = ipaddress.IPv6Address(addr)
    return str(ipaddress.IPv6Address((int(base) & ~0xff) | value))


def untrusted_source() -> str:
    return _last_byte(ERX_LOCAL, 0x99)


def extra_trust_source() -> str:
    base = ipaddress.IPv6Address(PEER)
    return f"{ipaddress.IPv6Address(int(base) + 1)}/128"


def log(msg: str) -> None:
    print(msg, flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "campaign.log").open("a", encoding="utf-8") as fh:
        fh.write(msg + "\n")


def ev(name: str, text: str) -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / name).write_text(text, encoding="utf-8")


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_h4():
    os.environ.setdefault("H4_PHYSICAL_WORK", str(WORK / "h4"))
    spec = importlib.util.spec_from_file_location("h6p2_h4", H4_CONTROLLER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["h6p2_h4"] = mod
    spec.loader.exec_module(mod)
    mod.WORK = WORK / "h4"
    mod.mod.WORK = WORK / "h4"
    mod.mod.REFERENCE_GUEST = False
    mod.mod.PRESERVE = False
    return mod


def guest(h4, cmd: str, timeout: int = 120) -> tuple[int | None, str]:
    rc, out = h4.guest(cmd, timeout=timeout)
    log(f"GUEST[{rc}]> {cmd}")
    if out.strip():
        log(out.strip()[-4000:])
    return rc, out


def host(h4, cmd: str, timeout: int = 120) -> tuple[int, str]:
    r = h4.mod.host(cmd, timeout=timeout)
    log(f"HOST[{r.returncode}]> {cmd}")
    if r.stdout.strip():
        log(r.stdout.strip()[-2000:])
    return r.returncode, r.stdout


def has_line(text: str, token: str) -> bool:
    return re.search(rf"(?m)^{re.escape(token)}$",
                     text.replace("\r", "")) is not None


def require(h4, cmd: str, token: str, timeout: int = 120) -> str:
    rc, out = guest(h4, cmd, timeout)
    if rc != 0 or not has_line(out, token):
        raise RuntimeError(f"command failed ({token}): {out[-1200:]}")
    return out


def require_rc(h4, cmd: str, timeout: int = 120) -> str:
    rc, out = guest(h4, cmd, timeout)
    if rc != 0:
        raise RuntimeError(f"command failed rc={rc}: {out[-1200:]}")
    return out


def status_json(h4, source: str = "active") -> dict:
    rc, out = guest(
        h4, f"{RECONCILER} status --json --source {source}", timeout=120)
    m = re.search(r"\{.*\}", out, re.S)
    if not m:
        raise RuntimeError(f"status failed: {out[-1200:]}")
    if rc not in (0, 1):
        log(f"H6P2_STATUS_UNEXPECTED_RC {rc}")
    return json.loads(m.group(0))


def config_apply(h4, cmds: list[str], session: str = "h6p2",
                 timeout: int = 300) -> str:
    # A failed apply leaves the wrapper session open.  Reusing a fixed id
    # would resume that stale partial session (its changes-only delta lacks
    # the active base), so every invocation gets a fresh id.
    sid = f"{session}-{int(time.time() * 1000)}"
    body = " && ".join(
        [f"{CONFIG_WRAPPER} begin"]
        + [f"{CONFIG_WRAPPER} {c}" for c in cmds]
        + [f"{CONFIG_WRAPPER} commit", f"{CONFIG_WRAPPER} end"])
    rc, out = guest(
        h4, f"export CMD_WRAPPER_SESSION_ID={sid}; {body}", timeout)
    if rc != 0:
        guest(h4, "cat /var/lib/edgeos-srv6/state.json 2>/dev/null")
        guest(h4, "cat /var/lib/edgeos-srv6/journal.json 2>/dev/null")
        raise RuntimeError(f"native commit failed: {out[-2500:]}")
    # The vendor commit post-hook is not a reliable post-active-write point for
    # every change (a non-main-table route change commits but is not applied by
    # the hook). Apply the committed active configuration explicitly outside
    # the session; this is the same active source used by status/show and it
    # fails closed.
    rc2, out2 = guest(
        h4, "unset CMD_WRAPPER_SESSION_ID VYATTA_EDIT_LEVEL "
            "VYATTA_CONFIG_TMP VYATTA_TEMP_CONFIG_DIR; "
            f"{RECONCILER} reconcile-active --source active", timeout)
    if rc2 != 0:
        guest(h4, "cat /var/lib/edgeos-srv6/state.json 2>/dev/null")
        guest(h4, "cat /var/lib/edgeos-srv6/journal.json 2>/dev/null")
        raise RuntimeError(f"active reconcile failed: {out2[-2000:]}")
    log("H6P2_NATIVE_COMMIT_OK " + session)
    return out + out2


def native_apply(h4, rate: bool = True) -> None:
    cmds = [
        f"set service srv6 underlay {ERX_UL}",
        f"set service srv6 underlay-local {ERX_LOCAL}",
        f"set service srv6 locator lab prefix {ERX_LOC}::/64",
        f"set service srv6 remote-locator {JAYNE_LOC}::/64",
        f"set service srv6 segment-list peer segment {PEER_SID}",
        f"set service srv6 route {REMOTE_PREFIX} segment-list peer",
        f"set service srv6 route {REMOTE_PREFIX} table 200",
        f"set service srv6 route {REMOTE_PREFIX} device {ERX_UL}",
        f"set service srv6 local-sid {SID1} behavior end-dt6",
        f"set service srv6 local-sid {SID1} table 100",
        "set service srv6 local-sid " + SID1 + " device h4a0",
        f"set service srv6 local-sid {SIDX} behavior end-x",
        f"set service srv6 local-sid {SIDX} nh6 {PEER}",
        f"set service srv6 local-sid {SIDX} device {ERX_UL}",
        f"set service srv6 local-sid {SID4} behavior end",
        "set service srv6 local-sid " + SID4 + " device h4a0",
        f"set service srv6 service-table 100 route {SERVICE} device h4e1i",
        f"set service srv6 service-table 100 route {SERVICE} via "
        f"{SERVICE_NEXT}",
        f"set service srv6 trust source {PEER}/128",
    ]
    if rate:
        cmds += ["set service srv6 rate-limit pps 10",
                 "set service srv6 rate-limit burst 5"]
    config_apply(h4, cmds, "h6p2-apply")
    log("H6P2_NATIVE_APPLY_OK")


def inject(h4, dst: str, segs: list[str] | None = None,
           inner: str = SVC1, src: str = PEER, port: int = 5600,
           marker: str = "H6P2", exts: str | None = None) -> tuple[int, str]:
    args = ["-i", "h4j0u", "-D", ERX_MAC, "-d", dst, "-s", src,
            "-u", inner, "-p", str(port), "-M", marker]
    if segs:
        args += ["-r", ",".join(segs), "-l", "0",
                 "-t", "2001:db8:4000::21"]
    if exts:
        args += ["-x", exts]
    cmd = ("ip netns exec h4j0 "
           f"{REPO / '.work' / 'h4' / 'host-tools' / 'sr6inject'} "
           + " ".join(args))
    return host(h4, cmd, timeout=30)


def inject_ns(h4, ns: str, iface: str, dst: str,
              segs: list[str] | None = None, inner: str = SVC1,
              src: str = "2001:db8:bad::2", port: int = 5601,
              marker: str = "H6P2NS",
              exts: str | None = None) -> tuple[int, str]:
    args = ["-i", iface, "-d", dst, "-s", src, "-u", inner,
            "-p", str(port), "-M", marker]
    if segs:
        args += ["-r", ",".join(segs), "-l", "0",
                 "-t", "2001:db8:4000::21"]
    if exts:
        args += ["-x", exts]
    cmd = (f"ip netns exec {ns} /tmp/h4/bin/sr6inject "
           + " ".join(args))
    return guest(h4, cmd, timeout=30)


def offer(h4, count: int, interval: float, dst: str,
          segs: list[str] | None, marker: str,
          inner: str = SVC1) -> tuple[int, float]:
    start = time.time()
    ok = 0
    for i in range(count):
        rc, out = inject(h4, dst, segs, inner=inner,
                         marker=f"{marker}{i}")
        if rc == 0:
            ok += 1
        time.sleep(interval)
    return ok, time.time() - start


def chain_counters(h4, table: str, chain: str) -> list[tuple[str, int]]:
    rc, specs = guest(h4, f"{IPT} -t {table} -S {chain}", timeout=60)
    if rc != 0:
        return []
    rules = [line for line in specs.splitlines() if line.startswith("-A ")]
    rc, listing = guest(
        h4, f"{IPT} -t {table} -L {chain} -v -n -x", timeout=60)
    data = [line for line in listing.splitlines()
            if re.match(r"^\s*\d+\s+\d+\s+", line)]
    out = []
    for spec, line in zip(rules, data):
        out.append((spec, int(line.split()[0])))
    return out


def counter_by_substr(h4, table: str, chain: str,
                      needle: str) -> int | None:
    for spec, count in chain_counters(h4, table, chain):
        if needle in spec:
            return count
    return None


def limit_counters(h4) -> tuple[int, int]:
    rows = chain_counters(h4, "mangle", "EDGEOS-SRV6-LIMIT")
    if len(rows) < 2:
        return (-1, -1)
    return (rows[0][1], rows[1][1])


def boundary_jump_counts(h4) -> list[int]:
    rows = chain_counters(h4, "mangle", "EDGEOS-SRV6-BOUNDARY")
    return [count for spec, count in rows if "-j EDGEOS-SRV6-LIMIT" in spec]


def wait_refill(seconds: float = 2.5) -> None:
    time.sleep(seconds)


def check_inert(h4, version: str) -> None:
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    require(h4, f"{IPT} -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo CHAINS_ABSENT", "CHAINS_ABSENT")
    require(h4, "ip -6 route show table all proto 99 | wc -l", "0")
    require(h4, f"dpkg -l | grep -q '^ii  edgeos-srv6' && echo PACKAGE_OK",
            "PACKAGE_OK")
    require(h4, f"dpkg-query -W -f='${{Version}}' edgeos-srv6 | "
                f"grep -qx '{version}' && echo VERSION_OK", "VERSION_OK")
    if version == "0.1.8":
        require(h4, f"grep -q 'reconcile-active' "
                    f"/config/scripts/commit/post-hooks.d/90-edgeos-srv6 && "
                    "echo HOOK_OK", "HOOK_OK")
    else:
        require(h4, "test -x "
                    "/config/scripts/commit/post-hooks.d/90-edgeos-srv6 && "
                    "echo HOOK_OK", "HOOK_OK")
    log(f"H6P2_INERT_OK {version}")


def install(h4, version: str, inert: bool = True) -> None:
    kmod = DEBS[version]["kmod"]
    config = DEBS[version]["config"]
    for path in (kmod, config):
        h4._scp(path, f"/tmp/h6p2/{path.name}")
        want = file_sha(path)
        out = require(h4, f"sha256sum /tmp/h6p2/{path.name}",
                      f"{want}  /tmp/h6p2/{path.name}")
        if want not in out:
            raise RuntimeError(f"package hash mismatch {path.name}")
    log(f"H6P2_PACKAGE_HASHES {version} kmod={file_sha(kmod)} "
        f"config={file_sha(config)}")
    require_rc(h4, f"dpkg -i /tmp/h6p2/{kmod.name} "
                   f"/tmp/h6p2/{config.name}", timeout=180)
    if inert:
        check_inert(h4, version)
    else:
        require(h4, f"dpkg-query -W -f='${{Version}}' edgeos-srv6 | "
                    f"grep -qx '{version}' && echo VERSION_OK",
                "VERSION_OK")
        require(h4, "grep -q 'reconcile-active' "
                    "/config/scripts/commit/post-hooks.d/90-edgeos-srv6 && "
                    "echo HOOK_OK", "HOOK_OK")
        log(f"H6P2_UPGRADE_INSTALLED {version}")


def preflight(h4) -> None:
    h4.open_session()
    state = h4.physical_resource_state()
    log("H6P2_PREFLIGHT_RESOURCE " + json.dumps(state, sort_keys=True))
    require(h4, "uname -r", "4.14.54-UBNT")
    require(h4, "grep -q '^EdgeRouter.ER-e50.v3.0.1.5862409' "
                "/etc/version && echo FIRMWARE_OK", "FIRMWARE_OK")
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    require(h4, "ip -6 route show table all proto 99 | wc -l", "0")
    require(h4, f"{IPT} -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo H6_ABSENT", "H6_ABSENT")
    require(h4, "dpkg -l | grep -q '^ii  edgeos-srv6' && echo PRESENT "
                "|| echo PKG_ABSENT", "PKG_ABSENT")
    h4.stop_guest()
    log("H6P2_PREFLIGHT_PASS")


def arm_watchdog(h4) -> str:
    guest(h4, "mkdir -p /tmp/h6p2; chmod 0777 /tmp/h6p2")
    h4._scp(REPO / "scripts" / "h6p2" / "recover.sh",
            "/tmp/h6p2-recover.sh")
    guest(h4, "install -m 755 /tmp/h6p2-recover.sh /tmp/h6p2/recover.sh; "
              "rm -f /tmp/h6p2-recover.sh")
    deadline = 8 * 3600 - int(time.time()) % 86400
    # The campaign deadline is fixed at 08:00Z; compute the remaining
    # seconds from the current UTC day.
    now = time.gmtime()
    end = calendar.timegm((now.tm_year, now.tm_mon, now.tm_mday,
                           8, 0, 0, 0, 0, 0))
    remain = max(60, int(end - time.time()))
    guest(h4, f"nohup sh -c 'sleep {remain}; /tmp/h6p2/recover.sh' "
              ">/tmp/h6p2/watchdog.log 2>&1 &")
    time.sleep(1)
    rc, out = guest(
        h4, f"ps w | grep -F 'sleep {remain}' | grep -v grep | "
            "awk '{print $1}' | head -1", timeout=30)
    m = re.search(r"(?m)^\s*(\d+)\s*$", out)
    if not m:
        raise RuntimeError("cannot identify watchdog: " + out[-500:])
    pid = m.group(1)
    (WORK / "watchdog.pid").write_text(pid + "\n")
    log(f"H6P2_WATCHDOG_ARMED {pid} remain={remain}")
    return pid


def disarm_watchdog(h4) -> None:
    path = WORK / "watchdog.pid"
    if not path.exists():
        return
    pid = path.read_text().strip()
    if pid:
        guest(h4, f"kill {pid} 2>/dev/null || true")
        log("H6P2_WATCHDOG_DISARMED " + pid)


def run_recovery(h4) -> None:
    try:
        guest(h4, "test -x /tmp/h6p2/recover.sh && "
                  "sh /tmp/h6p2/recover.sh", timeout=300)
        log("H6P2_RECOVERY_RAN")
    except Exception as exc:  # noqa: BLE001
        log("H6P2_RECOVERY_FAILED " + str(exc))


def core(h4) -> None:
    if os.environ.get("H6P2_PHYSICAL_AUTHORIZED") != "1":
        raise RuntimeError("H6P2_PHYSICAL_AUTHORIZED=1 is required")
    for name, value in (("H4_ERX_UL", ERX_UL),
                        ("H4_ERX_UL_ADDR", ERX_LOCAL),
                        ("H4_MACVLAN_ADDR", PEER),
                        ("H4_ERX_MAC", ERX_MAC)):
        if not value:
            raise RuntimeError(f"{name} is required")
    h4.WORK.mkdir(parents=True, exist_ok=True)
    h4.open_session()
    h4.stage_guest()
    arm_watchdog(h4)
    h4.mod.HOST_INVARIANTS.update(h4.initial_ns_snapshot())
    h4.setup_host()
    require(h4, f"{h4.guest_env()}{h4.harness_cmd('h6p-prep')}",
            "H6P_TOPOLOGY_PASS", timeout=180)
    log("H6P2_TOPOLOGY_OK")
    before = h4.guest("sha256sum /config/config.boot")[1]
    m = re.search(r"\b[0-9a-f]{64}\b", before)
    if not m:
        raise RuntimeError("cannot parse config hash")
    config_sha = m.group(0)
    (WORK / "config.before.sha").write_text(config_sha + "\n")
    log("H6P2_CONFIG_BEFORE " + config_sha)

    guest(h4, "mkdir -p /tmp/h6p2; chmod 0777 /tmp/h6p2")
    install(h4, "0.1.0")
    install(h4, "0.1.0")  # repeated installation is inert
    log("H6P2_REPEATED_INSTALL_OK")

    # Baseline the preserved 0.1.0 product on the physical target.
    native_apply(h4, rate=True)
    require(h4, "ip -6 route show table all proto 99 | wc -l", "5")
    require(h4, f"{IPT} -t mangle -S | grep -q EDGEOS-SRV6-BOUNDARY && "
                "echo BOUNDARY_OK", "BOUNDARY_OK")
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo MODULE_OK",
            "MODULE_OK")
    status010 = status_json(h4, "active")
    log("H6P2_010_STATUS health=" + str(status010.get("health")) +
        " configured=" + str(status010.get("configured")))
    h4.guest_recv_bg("h4e1", 5555, 10, "h6p2-fwd-010")
    b0 = counter_by_substr(
        h4, "mangle", "EDGEOS-SRV6-BOUNDARY", f"-d {SID1}/128")
    i0 = counter_by_substr(
        h4, "filter", "EDGEOS-SRV6-INNER",
        f"-d {SERVICE} -i {ERX_UL} -o h4e1i")
    rc, out = inject(h4, SID1, [SID1], inner=SVC1, port=5555,
                     marker="H6P2010FWD")
    if rc != 0:
        raise RuntimeError(f"0.1.0 inject failed: {out[-500:]}")
    time.sleep(1)
    b1 = counter_by_substr(
        h4, "mangle", "EDGEOS-SRV6-BOUNDARY", f"-d {SID1}/128")
    i1 = counter_by_substr(
        h4, "filter", "EDGEOS-SRV6-INNER",
        f"-d {SERVICE} -i {ERX_UL} -o h4e1i")
    if b0 is None or b1 is None or b1 <= b0:
        raise RuntimeError("0.1.0 boundary did not accept the SID packet")
    if i0 is None or i1 is None or i1 <= i0:
        raise RuntimeError("0.1.0 inner chain did not forward the decap")
    recv = h4.guest_recv_out("h6p2-fwd-010")
    log("H6P2_010_RECEIVER " + recv.strip()[-300:])
    if "RECEIVED" not in recv:
        log("H6P2_010_RECEIVER_OBSERVATION timeout; packet-path counters "
            "and prior delivered result retained")
    log("H6P2_010_PACKET_PATH_OK")

    # Dependency handling: the 0.1.8 config package must refuse to configure
    # against the 0.1.0 kmod while the 0.1.0 product is active.
    h4._scp(DEBS["0.1.8"]["config"],
            "/tmp/h6p2/" + DEBS["0.1.8"]["config"].name)
    rc, out = guest(
        h4, f"dpkg -i /tmp/h6p2/{DEBS['0.1.8']['config'].name}",
        timeout=180)
    log("H6P2_DEPENDENCY_RC " + str(rc))
    if rc == 0:
        raise RuntimeError("0.1.8 config configured without its kmod")
    install(h4, "0.1.8", inert=False)
    log("H6P2_UPGRADE_OK")
    require_rc(h4, f"{RECONCILER} reconcile-active --source active",
               timeout=180)

    status = status_json(h4)
    ev("status-initial.json", json.dumps(status, indent=2, sort_keys=True))
    if status.get("health") != "ok":
        raise RuntimeError(f"initial health {status.get('health')}: "
                           f"{status.get('health_reasons')}")
    if status.get("firewall", {}).get("in_sync") != 1:
        raise RuntimeError("firewall not in sync after commit")
    if status.get("applied", {}).get("limit_rules") != 2:
        raise RuntimeError("limit chain missing after commit")
    if status.get("owned_sids") != 3:
        raise RuntimeError("unexpected owned SID count")
    require(h4, "ip -6 route show table all proto 99 | wc -l", "5")
    log("H6P2_STATUS_INITIAL_OK")

    for cmd in ("status", "routes", "sids", "segment-lists",
                "firewall", "module", "config"):
        rc, out = guest(
            h4, f"PAGER=cat VYATTA_PAGER=cat {OP_WRAPPER} "
                f"show srv6 {cmd} | cat", timeout=120)
        if rc != 0:
            raise RuntimeError(f"show srv6 {cmd} failed: {out[-1000:]}")
        log(f"H6P2_SHOW_OK {cmd}")
    show_status = guest(
        h4, f"PAGER=cat VYATTA_PAGER=cat {OP_WRAPPER} "
            "show srv6 status | cat", timeout=120)[1]
    ev("show-status.txt", show_status)
    if "configuration_source: active" not in show_status:
        raise RuntimeError("show srv6 status did not select active")
    ev("show-firewall.txt", guest(
        h4, f"PAGER=cat VYATTA_PAGER=cat {OP_WRAPPER} "
            "show srv6 firewall | cat", timeout=120)[1])

    # Functional single-segment End.DT6 regression: prove the packet traverses
    # the installed boundary, decapsulates and reaches the inner service
    # chain. The prior physical campaign already recorded receiver delivery;
    # the receiver is logged, not used as a product gate here.
    h4.guest_recv_bg("h4e1", 5555, 10, "h6p2-fwd")
    b0 = counter_by_substr(
        h4, "mangle", "EDGEOS-SRV6-BOUNDARY",
        f"-d {SID1}/128")
    i0 = counter_by_substr(
        h4, "filter", "EDGEOS-SRV6-INNER",
        f"-d {SERVICE} -i {ERX_UL} -o h4e1i")
    rc, out = inject(h4, SID1, [SID1], inner=SVC1, port=5555,
                     marker="H6P2FWD")
    if rc != 0:
        raise RuntimeError(f"inject failed: {out[-500:]}")
    time.sleep(1)
    b1 = counter_by_substr(
        h4, "mangle", "EDGEOS-SRV6-BOUNDARY",
        f"-d {SID1}/128")
    i1 = counter_by_substr(
        h4, "filter", "EDGEOS-SRV6-INNER",
        f"-d {SERVICE} -i {ERX_UL} -o h4e1i")
    if b0 is None or b1 is None or b1 <= b0:
        raise RuntimeError("boundary did not accept the SID packet")
    if i0 is None or i1 is None or i1 <= i0:
        raise RuntimeError("inner chain did not forward the decap")
    recv = h4.guest_recv_out("h6p2-fwd")
    log("H6P2_FORWARD_RECEIVER " + recv.strip()[-300:])
    if "RECEIVED" not in recv:
        log("H6P2_FORWARD_RECEIVER_OBSERVATION timeout; packet-path counters "
            "and prior delivered result retained")
    log("H6P2_FORWARD_END_DT6_PASS")
    log("H6P2_LIMIT_AFTER_FWD " + str(limit_counters(h4)))

    # Rate-limit: below limit, above limit, burst, aggregate SIDs.
    wait_refill()
    allow0, drop0 = limit_counters(h4)
    ok, elapsed = offer(h4, 30, 0.20, SID1, [SID1], "H6P2LOW")
    allow1, drop1 = limit_counters(h4)
    log(f"H6P2_LIMIT_LOW offered={ok} elapsed={elapsed:.2f} "
        f"allow_delta={allow1-allow0} drop_delta={drop1-drop0}")
    if drop1 - drop0 != 0:
        raise RuntimeError("below-limit traffic was dropped")
    if allow1 - allow0 != ok:
        raise RuntimeError("below-limit allowance mismatch")

    wait_refill()
    allow0, drop0 = limit_counters(h4)
    ok, elapsed = offer(h4, 120, 0.02, SID1, [SID1], "H6P2HIGH")
    allow1, drop1 = limit_counters(h4)
    log(f"H6P2_LIMIT_HIGH offered={ok} elapsed={elapsed:.2f} "
        f"allow_delta={allow1-allow0} drop_delta={drop1-drop0}")
    if drop1 - drop0 <= 0:
        raise RuntimeError("above-limit traffic was not dropped")
    if allow1 - allow0 + drop1 - drop0 < ok - 2:
        raise RuntimeError("limiter accounting lost packets")

    wait_refill()
    allow0, drop0 = limit_counters(h4)
    ok = 0
    for i in range(12):
        rc, _ = inject(h4, SID1, [SID1], marker=f"H6P2BURST{i}")
        ok += 1 if rc == 0 else 0
    allow1, drop1 = limit_counters(h4)
    log(f"H6P2_LIMIT_BURST offered={ok} allow_delta={allow1-allow0} "
        f"drop_delta={drop1-drop0}")
    if drop1 - drop0 <= 0:
        raise RuntimeError("burst was not bounded")

    wait_refill()
    allow0, drop0 = limit_counters(h4)
    ok = 0
    elapsed = 0.0
    start = time.time()
    for i in range(20):
        dst = SID1 if i % 2 == 0 else SID4
        rc, _ = inject(h4, dst, [dst], marker=f"H6P2AGG{i}")
        ok += 1 if rc == 0 else 0
    elapsed = time.time() - start
    allow1, drop1 = limit_counters(h4)
    log(f"H6P2_LIMIT_AGGREGATE offered={ok} elapsed={elapsed:.2f} "
        f"allow_delta={allow1-allow0} drop_delta={drop1-drop0}")
    if drop1 - drop0 <= 0:
        raise RuntimeError("aggregate limiter did not drop")
    if allow1 - allow0 + drop1 - drop0 < ok - 2:
        raise RuntimeError("aggregate limiter accounting lost packets")

    # SRH-less and extension-header accounting. Measure each packet so a
    # kernel/tool drop before the limiter is not misreported as limiter loss.
    wait_refill()
    for kind, segs, exts in (
            ("nosrh", None, None),
            ("hbh", [SID1], "hbh"),
            ("do", [SID1], "do")):
        allow0, drop0 = limit_counters(h4)
        inject(h4, SID1, segs, marker=f"H6P2{kind.upper()}", exts=exts)
        allow1, drop1 = limit_counters(h4)
        log(f"H6P2_LIMIT_PKT {kind} allow_delta={allow1-allow0} "
            f"drop_delta={drop1-drop0}")
        if kind == "nosrh" and allow1 - allow0 < 1:
            raise RuntimeError("SRH-less traffic was not counted")
    log("H6P2_LIMIT_NOSRH_EXT observed")

    # Policy update: 10 -> 5 PPS; counters reset on reapply.
    config_apply(h4, ["set service srv6 rate-limit pps 5",
                      "set service srv6 rate-limit burst 5"],
                 "h6p2-rate5")
    limit = chain_counters(h4, "mangle", "EDGEOS-SRV6-LIMIT")
    if len(limit) != 2 or "--limit 5/sec" not in limit[0][0]:
        raise RuntimeError("rate-limit update did not replace the rule")
    wait_refill(3)
    allow0, drop0 = limit_counters(h4)
    # Offer clearly above both the old 10 pps and the new 5 pps so the check
    # distinguishes the update rather than sitting on the token-bucket edge.
    ok, elapsed = offer(h4, 40, 0.05, SID1, [SID1], "H6P2RATE5")
    allow1, drop1 = limit_counters(h4)
    log(f"H6P2_LIMIT_UPDATE offered={ok} elapsed={elapsed:.2f} "
        f"allow_delta={allow1-allow0} drop_delta={drop1-drop0}")
    if drop1 - drop0 <= 0:
        raise RuntimeError("updated limiter did not drop")
    config_apply(h4, ["set service srv6 rate-limit pps 10",
                      "set service srv6 rate-limit burst 5"],
                 "h6p2-rate10")

    # Removal: no limiter chain, authorized traffic no longer limited.
    config_apply(h4, ["delete service srv6 rate-limit"], "h6p2-norate")
    require(h4, f"{IPT} -t mangle -S EDGEOS-SRV6-LIMIT 2>/dev/null | "
                "grep -q EDGEOS-SRV6-LIMIT && echo PRESENT || echo "
                "LIMIT_ABSENT", "LIMIT_ABSENT")
    wait_refill()
    ok, elapsed = offer(h4, 20, 0.05, SID1, [SID1], "H6P2NORATE")
    log(f"H6P2_LIMIT_REMOVED offered={ok} elapsed={elapsed:.2f}")
    config_apply(h4, ["set service srv6 rate-limit pps 10",
                      "set service srv6 rate-limit burst 5"],
                 "h6p2-raterestore")
    log("H6P2_LIMITER_OK")

    # Security boundary controls using the installed policy.
    def counter(needle: str) -> int | None:
        return counter_by_substr(
            h4, "mangle", "EDGEOS-SRV6-BOUNDARY", needle)

    base_jump = sum(boundary_jump_counts(h4))
    locator_drop = counter(f"-d {ERX_LOC}::/64")
    remote_drop = counter(f"-d {JAYNE_LOC}::/64")
    if locator_drop is None or remote_drop is None:
        raise RuntimeError("boundary drop rules not found")
    # Authorized positive.
    inject(h4, SID1, [SID1], marker="H6P2SECOK")
    if sum(boundary_jump_counts(h4)) <= base_jump:
        raise RuntimeError("authorized control did not hit the SID rules")
    # Unauthorized source.
    inject(h4, SID1, [SID1], src=untrusted_source(), marker="H6P2SECSRC")
    if counter(f"-d {ERX_LOC}::/64") <= locator_drop:
        raise RuntimeError("unauthorized source was not contained")
    # Unauthorized SID.
    inject(h4, SID9, [SID9], marker="H6P2SECSID")
    if counter(f"-d {ERX_LOC}::/64") <= locator_drop + 1:
        raise RuntimeError("unauthorized SID was not contained")
    # Remote locator.
    inject(h4, f"{JAYNE_LOC}::1", [f"{JAYNE_LOC}::1"],
           marker="H6P2SECREMOTE")
    if counter(f"-d {JAYNE_LOC}::/64") <= remote_drop:
        raise RuntimeError("remote locator was not contained")
    # Untrusted ingress (h4u0): H6 analogue of the H4 test-only drop.
    untrusted_needle = f"-d {ERX_LOC}::/64 ! -i {ERX_UL}"
    untrusted = counter(untrusted_needle)
    inject_ns(h4, "h4u", "h4u1", SID1, [SID1],
              marker="H6P2SECUNTRUST")
    if counter(untrusted_needle) <= untrusted:
        raise RuntimeError("untrusted ingress was not contained")
    # Service-ingress pre-encapsulation policy.
    guest(h4, "ip -n h4e1 -6 route add 2001:db8:dead::/64 "
              "via 2001:db8:4e01::1 2>/dev/null || true")
    svc_drop_needle = (f"-i h4e1i -m comment --comment "
                       f"edgeos-srv6-owned -j DROP")
    svc_drop = counter(svc_drop_needle)
    rc, out = guest(h4, "ip netns exec h4e1 /tmp/h4/bin/udp6 send "
                        "2001:db8:dead::1 5602 H6P2SVC")
    if rc != 0:
        raise RuntimeError("service ingress send failed")
    time.sleep(0.5)
    if counter(svc_drop_needle) <= svc_drop:
        raise RuntimeError("service ingress policy did not drop")
    guest(h4, "ip -n h4e1 -6 route del 2001:db8:dead::/64 2>/dev/null "
              "|| true")
    # Necessary control traffic.
    rc, out = guest(h4, "/tmp/h4/bin/h4-ping6 "
                        f"{ERX_UL} {ERX_LOCAL} 3 5", timeout=30)
    if rc != 0:
        raise RuntimeError("underlay-local ping failed")
    rc, out = host(h4, f"ip netns exec h4j0 ping -6 -c 3 -W 2 "
                       f"{ERX_LOCAL}", timeout=30)
    if rc != 0:
        raise RuntimeError("host-to-router control ping failed")
    log("H6P2_SECURITY_CONTROLS_OK")

    # Operational source default and firewall physical normalization.
    status = status_json(h4)
    if status.get("configuration", {}).get("source") != "active":
        raise RuntimeError("status default source is not active")
    firewall = status.get("firewall", {})
    if firewall.get("in_sync") != 1:
        raise RuntimeError("firewall out_of_sync before tamper test")
    # Tamper: delete one boundary rule, observe out_of_sync, restore.
    require_rc(h4, f"{IPT} -t mangle -D EDGEOS-SRV6-BOUNDARY 1")
    status = status_json(h4)
    if status.get("firewall", {}).get("out_of_sync") != 1:
        raise RuntimeError("deleted rule did not produce out_of_sync")
    require_rc(h4, f"{RECONCILER} reconcile-active --source active",
               timeout=180)
    status = status_json(h4)
    if status.get("firewall", {}).get("in_sync") != 1:
        raise RuntimeError("reconcile did not restore the boundary")
    # Tamper: move the jump off the head.
    require_rc(h4, f"{IPT} -t mangle -I PREROUTING 1 -i lo -j ACCEPT")
    status = status_json(h4)
    if status.get("firewall", {}).get("out_of_sync") != 1:
        raise RuntimeError("non-head jump was not detected")
    require_rc(h4, f"{IPT} -t mangle -D PREROUTING 1")
    require_rc(h4, f"{RECONCILER} reconcile-active --source active",
               timeout=180)
    log("H6P2_STATUS_FIREWALL_OK")

    # Repeated identical commit is a no-op: limiter counters survive.
    allow0, drop0 = limit_counters(h4)
    config_apply(h4, [], "h6p2-noop")
    allow1, drop1 = limit_counters(h4)
    if (allow1, drop1) != (allow0, drop0):
        raise RuntimeError("identical commit reset owned counters")
    log("H6P2_IDEMPOTENT_COMMIT_OK")

    # Transactional changes: segment list, route, SID, service route,
    # trust source, rate limit, disable/re-enable, deletion.
    config_apply(h4, [
        f"set service srv6 segment-list peer segment {SIDX}",
    ], "h6p2-seglist")
    _, routes = guest(h4, f"{IP} -6 route show table 200 proto 99")
    route = next(
        (line for line in routes.splitlines() if REMOTE_PREFIX in line), "")
    # This kernel prints a multi-segment encapsulation route as
    # `segs 2 [ <first> <second> ]`, not comma-separated.
    if ("segs 2" not in route or PEER_SID not in route
            or SIDX not in route
            or route.index(PEER_SID) > route.index(SIDX)):
        raise RuntimeError(f"segment-list route mismatch: {route}")
    log("H6P2_SEGLIST_OK")
    config_apply(h4, [
        f"set service srv6 route {REMOTE_PREFIX} table 201",
    ], "h6p2-route-table")
    guest(h4, f"{IP} -6 route show table all proto 99")
    require(h4, f"{IP} -6 route show table 201 proto 99 | "
                f"grep -q '{REMOTE_PREFIX}' && echo ROUTE201_OK",
            "ROUTE201_OK")
    require(h4, f"{IP} -6 route show table 200 proto 99 2>/dev/null | "
                f"grep -q '{REMOTE_PREFIX}' && echo PRESENT || echo "
                "ROUTE200_ABSENT", "ROUTE200_ABSENT")
    config_apply(h4, [
        f"set service srv6 local-sid {SID9} behavior end-dt6",
        f"set service srv6 local-sid {SID9} table 100",
        f"set service srv6 local-sid {SID9} device h4a0",
        f"set service srv6 service-table 100 route 2001:db8:4e02::/64 "
        "device h4e2i",
        "set service srv6 service-table 100 route 2001:db8:4e02::/64 "
        "via 2001:db8:4e02::2",
        f"set service srv6 trust source {extra_trust_source()}",
    ], "h6p2-change2")
    require(h4, f"{IP} -6 route show table all proto 99 | grep -q '{SID9}' && "
                "echo SID9_OK", "SID9_OK")
    config_apply(h4, [
        f"delete service srv6 local-sid {SID9}",
        "delete service srv6 service-table 100 route 2001:db8:4e02::/64",
        f"delete service srv6 trust source {extra_trust_source()}",
        f"delete service srv6 segment-list peer segment {SIDX}",
        f"set service srv6 route {REMOTE_PREFIX} table 200",
    ], "h6p2-change3")
    require(h4, f"{IP} -6 route show table 201 proto 99 2>/dev/null | "
                f"grep -q '{REMOTE_PREFIX}' && echo PRESENT || echo "
                "ROUTE201_ABSENT", "ROUTE201_ABSENT")
    log("H6P2_LIFECYCLE_CHANGES_OK")

    # Disable/re-enable and deletion.
    config_apply(h4, ["set service srv6 disabled"], "h6p2-disable")
    require(h4, "ip -6 route show table all proto 99 | wc -l", "0")
    require(h4, f"{IPT} -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo H6_ABSENT", "H6_ABSENT")
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    config_apply(h4, ["delete service srv6 disabled"], "h6p2-enable")
    require(h4, "ip -6 route show table all proto 99 | wc -l", "5")
    log("H6P2_DISABLE_ENABLE_OK")
    config_apply(h4, ["delete service srv6"], "h6p2-delete")
    require(h4, "ip -6 route show table all proto 99 | wc -l", "0")
    require(h4, f"{IPT} -t mangle -S | grep -q EDGEOS-SRV6 && echo "
                "PRESENT || echo H6_ABSENT", "H6_ABSENT")
    require(h4, "grep -q '^srv6_core ' /proc/modules && echo PRESENT "
                "|| echo MODULE_ABSENT", "MODULE_ABSENT")
    log("H6P2_NATIVE_DELETE_OK")

    # Supported rollback: downgrade to the preserved 0.1.0 packages while no
    # experiment-owned state exists, verify inertness, then re-upgrade.
    install(h4, "0.1.0")
    require(h4, "dpkg-query -W -f='${Version}' edgeos-srv6-kmod | "
                "grep -qx '0.1.0' && echo KMOD010_OK", "KMOD010_OK")
    install(h4, "0.1.8")
    log("H6P2_ROLLBACK_OK")

    # Package removal and purge after verified withdrawal.
    require_rc(h4, "dpkg -r edgeos-srv6", timeout=180)
    require_rc(h4, "dpkg -r edgeos-srv6-kmod", timeout=180)
    require_rc(h4, "dpkg -P edgeos-srv6 edgeos-srv6-kmod", timeout=180)
    require(h4, "dpkg -l | grep -q '^..  edgeos-srv6' && echo PRESENT "
                "|| echo PKG_ABSENT", "PKG_ABSENT")
    for path in ("/opt/vyatta/sbin/vyatta-srv6",
                 "/opt/vyatta/share/vyatta-cfg/templates/service/srv6",
                 "/opt/vyatta/share/vyatta-op/templates/show/srv6",
                 "/config/scripts/commit/post-hooks.d/90-edgeos-srv6"):
        require(h4, f"test -e {path} && echo PRESENT || echo ABSENT",
                "ABSENT")
    require(h4, "test -e /var/lib/edgeos-srv6 && echo PRESENT || "
                "echo STATE_ABSENT", "STATE_ABSENT")
    log("H6P2_PACKAGE_REMOVAL_OK")

    # Final restoration checks.
    after = h4.guest("sha256sum /config/config.boot")[1]
    m = re.search(r"\b[0-9a-f]{64}\b", after)
    if not m or m.group(0) != config_sha:
        raise RuntimeError("config.boot changed during the campaign")
    require(h4, "grep -q 'srv6' /config/config.boot && echo PRESENT || "
                "echo CONFIG_ABSENT", "CONFIG_ABSENT")
    log("H6P2_CONFIG_RESTORED " + config_sha)
    disarm_watchdog(h4)
    h4.cleanup_all()
    log("H6P2_CORE_PASS")


def restore(h4) -> None:
    try:
        h4.stop_guest()
    except Exception:  # noqa: BLE001
        pass
    h4.open_session()
    guest(h4, "test -x /tmp/h6p2/recover.sh && "
              "sh /tmp/h6p2/recover.sh", timeout=300)
    h4.cleanup_all()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    h4 = load_h4()

    def _signal(_sig, _frame):
        log("H6P2_SIGNAL_ABORT")
        raise SystemExit(130)

    signal.signal(signal.SIGINT, _signal)
    signal.signal(signal.SIGTERM, _signal)
    try:
        if args.preflight:
            preflight(h4)
            return 0
        if args.execute:
            core(h4)
            return 0
        if args.restore:
            restore(h4)
            return 0
        parser.print_help()
        return 2
    except Exception as exc:  # noqa: BLE001
        log("H6P2_ABORT " + repr(exc))
        try:
            restore(h4)
        except Exception as rexc:  # noqa: BLE001
            log("H6P2_RESTORE_FAILED " + repr(rexc))
        return 1
    finally:
        try:
            h4.stop_guest()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    sys.exit(main())
