#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H4 physical execution controller (owner-guarded).

This controller prepares the corrected physical execution without running it.
``--preflight`` is read-only. ``--execute`` requires both the explicit flag and
the environment guard ``H4_PHYSICAL_AUTHORIZED=1``; H4-R3 does not set it and
does not perform a physical retry.

All private underlay values are supplied through environment variables and are
never committed.  The controller imports the committed rehearsal driver, reuses
its checkpoint/receiver/counter/teardown assertions, and adds:

- the committed physical session parser (CRLF + line-anchored tokens);
- the EdgeOS-compatible bounded ``h4-ping6`` wrapper;
- mandatory checkpoint abort and active resource gates;
- the minimal physical staging (the target's own qualified userspace is
  reused under sha256 verification; only the experiment's files are staged);
- evidence collection to Jayne before staging removal;
- the fail-closed teardown and production-invariant comparisons.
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
DRIVER = HERE / "run-rehearsal.py"
sys.path.insert(0, str(HERE))
from physical_session import (  # noqa: E402
    PHYSICAL_HARNESS, SSHSession, health_findings, line_token,
    parse_erx_health, parse_erx_resource, parse_resource, rewrite_physical)

# Private, owner-supplied values.  Never commit concrete values.
ERX_HOST = os.environ.get("H4_ERX_HOST", "")
ERX_USER = os.environ.get("H4_ERX_USER", "ubnt")
ERX_UL = os.environ.get("H4_ERX_UL", "vxlan900")
ERX_UL_ADDR = os.environ.get("H4_ERX_UL_ADDR", "")
JAYNE_UL = os.environ.get("H4_JAYNE_UL", "vxlan900c")
JAYNE_UL_ADDR = os.environ.get("H4_JAYNE_UL_ADDR", "")
MACVLAN_ADDR = os.environ.get("H4_MACVLAN_ADDR", "")
ERX_MAC = os.environ.get("H4_ERX_MAC", "")
UNDERLAY_PREFIX = os.environ.get("H4_UNDERLAY_PREFIX", "")

CANDIDATE_SHA = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
# The target already runs the exact EdgeOS 3.0.1 (ER-e50.v3.0.1.5862409)
# userspace that the previous run staged.  Reuse it, bound by these hashes;
# any mismatch refuses the run instead of duplicating 15 MB in tmpfs.
FIRMWARE_UTILS = {
    "/sbin/ip": "a60e853dd0652bad0ed1557e90d89c904a196fac43993dcb4557a32e01142c15",
    "/bin/ping6": "7bd2619104f0e900cee477c0313d3d11068424ab09a1fc5cc2cabfff04b38e4c",
    "/sbin/ip6tables": "066b447c5c2165523724de7f71774d241ada7e9af8bafc2da55a61fa131dfc80",
    "/bin/busybox": "9d7ca334562a333de391f7b0337ddbfe223229055dc2adf00c56ac1d4b12d770",
}
# Planning budget: page-allocated staging (5,240 kB) plus directory overhead.
STAGING_ESTIMATE_KB = 5376
STAGING_TOLERANCE_KB = 512
EXPERIMENT_DELTA_KB = 10304   # measured in the physical H4 run
SAFETY_MARGIN_KB = 2048
HARNESS_PATH = REPO / "test" / "h4" / "h4-legacy.sh"
WRAPPER_PATH = REPO / "test" / "h4" / "h4-ping6"
# The staged harness has one authoritative remote path.  Setup, checkpoint
# execution, cleanup and module-refs all resolve here; no command carries a
# second spelling of the staged directory.
REMOTE_HARNESS = PHYSICAL_HARNESS
CANDIDATE_LOCAL = REPO / ".work" / "sr-iv-b" / "module-mips" / "srv6_core.ko"
MIPS_TOOLS = REPO / ".work" / "h4" / "tools"
STATIC_BUSYBOX = REPO / ".work" / "sr-iii-c" / "malta-root" / "bin" / "busybox"
WORK = Path(os.environ.get("H4_PHYSICAL_WORK",
                           Path.home() / "edgeos-srv6-private" / "h4" / "run"))

REQUIRED_ENV = (
    "H4_ERX_HOST", "H4_ERX_UL_ADDR", "H4_JAYNE_UL_ADDR",
    "H4_MACVLAN_ADDR", "H4_ERX_MAC", "H4_UNDERLAY_PREFIX",
)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# Bind the committed driver to the physical topology.
spec = importlib.util.spec_from_file_location("h4driver", DRIVER)
mod = importlib.util.module_from_spec(spec)
sys.modules["h4driver"] = mod
spec.loader.exec_module(mod)
mod.WORK = WORK
mod.LOG = WORK / "physical.log"
mod.SUMMARY = WORK / "physical.json"
mod.LOG_FILE = None


def _log(msg: str) -> None:
    """Write every controller line to physical.log as well as the console."""
    print(msg, flush=True)
    if mod.LOG_FILE:
        mod.LOG_FILE.write((msg + "\n").encode())
        mod.LOG_FILE.flush()


mod.log = _log
mod.HOST_TOOLS = REPO / ".work" / "h4" / "host-tools"
mod.MIPS_TOOLS = MIPS_TOOLS
mod.UL_GUEST = ERX_UL_ADDR
mod.OVL_ADDR = MACVLAN_ADDR
mod.GUEST_UL = ERX_UL
mod.UL_HOST = JAYNE_UL_ADDR
mod.set_transport("macvlan")
mod.UNDERLAY_J0 = MACVLAN_ADDR
mod.BOUNDARY_PEER = ERX_UL_ADDR
mod.ROUTE_NEXT_HOP = ERX_UL_ADDR
mod.TRANSPORT = "macvlan"
mod.GUEST_UL = ERX_UL
mod.PRESERVE = False
mod.INJECT = ""
mod.DRILL_FAIL = ""
mod.ABORTED = False
mod.SEQ = 0
mod.HOST_INVARIANTS = {}
mod.REFERENCE_GUEST = False

HARNESS_SHA = file_sha256(HARNESS_PATH)
WRAPPER_SHA = file_sha256(WRAPPER_PATH)

_guest: SSHSession | None = None
STAGING_MEASUREMENT: dict[str, int | None] = {}
PRE_CAPTURE_TAKEN = False


def harness_cmd(*args: str) -> str:
    """Invoke the staged harness at the single authoritative remote path."""
    return " ".join(("sh", REMOTE_HARNESS, *args))


def guest(cmd: str, timeout: int = 120) -> tuple[int | None, str]:
    if _guest is None:
        raise RuntimeError("physical guest session is not running")
    mod.SEQ += 1
    marker = f"QZ{os.getpid()}X{mod.SEQ}"
    cmd = rewrite_physical(cmd, harness=REMOTE_HARNESS,
                           underlay_prefix=UNDERLAY_PREFIX)
    _guest.send(cmd + "\n")
    _guest.send(f"echo {marker}$?\n")
    rc, out = _guest.read_until(marker, timeout)
    mod.log(f"GUEST[{rc}]> {cmd}")
    if rc != 0:
        mod.log(out[-1500:])
    return rc, out


def guest_start(cmd: str) -> str:
    if _guest is None:
        raise RuntimeError("physical guest session is not running")
    mod.SEQ += 1
    marker = f"QZ{os.getpid()}X{mod.SEQ}"
    _guest.send(rewrite_physical(cmd, harness=REMOTE_HARNESS,
                                 underlay_prefix=UNDERLAY_PREFIX) + "\n")
    _guest.send(f"echo {marker}$?\n")
    return marker


def guest_bg(cmd: str, outfile: str) -> None:
    rc, _ = guest(f"{cmd} > {outfile} 2>&1 &")
    if rc != 0:
        raise RuntimeError(f"background command failed: {cmd}")


def guest_cat(path: str) -> str:
    _, out = guest(f"cat {path} 2>/dev/null", timeout=60)
    return out


def guest_sniff(name: str, iface: str, marker: str, tmo: int = 6,
                count: int = 1) -> None:
    rc, _ = guest(harness_cmd("sniff", name, iface, marker,
                              str(tmo), str(count)), timeout=30)
    if rc != 0:
        raise RuntimeError(f"guest sniff {name}")


def guest_cap(name: str) -> str:
    return guest_cat(f"/tmp/h4/caps/{name}.cap")


def guest_wait_port(port: int, proto: str, netns: str | None = None,
                    timeout: float = 8.0) -> bool:
    want = f" {port:04X} "
    prefix = f"ip netns exec {netns} " if netns else ""
    end = time.time() + timeout
    while time.time() < end:
        rc, _ = guest(f"{prefix}/bin/grep -i ':{want.strip()} ' "
                      f"/proc/net/{proto}", timeout=20)
        if rc == 0:
            return True
        time.sleep(0.2)
    return False


def guest_counter(table: str, chain: str, comment: str) -> int:
    rc, out = guest(harness_cmd("counter", table, chain, comment),
                    timeout=30)
    match = re.search(r"H4_COUNTER\s+(\d+)", out)
    return int(match.group(1)) if match else -1


def guest_recv_bg(ns: str, port: int, tmo: int, tag: str) -> None:
    guest_bg(harness_cmd("recv", ns, str(port), str(tmo)),
             f"/tmp/h4/{tag}.out")


def guest_recv_out(tag: str) -> str:
    end = time.time() + 14
    out = ""
    while time.time() < end:
        out = guest_cat(f"/tmp/h4/{tag}.out")
        if "RECEIVED" in out or "TIMEOUT" in out:
            return out
        time.sleep(1)
    return out


def guest_env() -> str:
    return (f"H4_UNDERLAY={ERX_UL} H4_LOCAL={ERX_UL_ADDR} "
            f"H4_PEER={MACVLAN_ADDR} H4_PEER_XFER={MACVLAN_ADDR} "
            "H4_TRANSFER_ROUTE=0 H4_ALL_SEG6=0 H4_UL_SEG6=0 "
            "H4_SKIP_TUNSRC=1 H4_IP=/sbin/ip H4_IP6TABLES=/sbin/ip6tables "
            "H4_PING6=/bin/ping6 "
            f"H4_TIMEOUT=/tmp/h4/bin/timeout H4_TEST_PREFIX={UNDERLAY_PREFIX} ")


def open_session() -> None:
    global _guest
    _guest = SSHSession(ERX_HOST, ERX_USER)
    _guest.send("sudo -n -i\n")
    time.sleep(1.5)
    rc, out = guest("id")
    if rc != 0 or "uid=0(root)" not in out:
        raise RuntimeError(f"root shell unavailable: {out[-300:]}")
    rc, out = guest(
        "export PATH=/tmp/h4/bin:/sbin:/usr/sbin:/usr/bin:/bin; "
        "export H4_IP=/sbin/ip H4_IP6TABLES=/sbin/ip6tables "
        "H4_TOOLS=/tmp/h4/bin "
        f"H4_UNDERLAY={ERX_UL} H4_LOCAL={ERX_UL_ADDR} "
        f"H4_PEER={MACVLAN_ADDR} H4_PEER_XFER={MACVLAN_ADDR} "
        "H4_TRANSFER_ROUTE=0 H4_ALL_SEG6=0 H4_UL_SEG6=0 H4_SKIP_TUNSRC=1 "
        "H4_PING6=/bin/ping6 H4_TIMEOUT=/tmp/h4/bin/timeout "
        f"H4_TEST_PREFIX={UNDERLAY_PREFIX}; "
        "echo H4_ENV_READY")
    if rc != 0 or not line_token("H4_ENV_READY", out):
        raise RuntimeError("guest environment setup failed")
    rc, out = guest("echo H4_READY; uname -a; id")
    if not line_token("H4_READY", out) or "uid=0(root)" not in out:
        raise RuntimeError("guest identity check failed")
    mod.log("H4_PHYSICAL_GUEST_READY " + out.strip().splitlines()[-1])


def _scp(local: Path, remote: str) -> None:
    r = subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
         str(local), f"{ERX_USER}@{ERX_HOST}:{remote}"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise RuntimeError(f"scp {local} failed: {r.stdout[-300:]}")


def _ssh(cmd: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
         f"{ERX_USER}@{ERX_HOST}", cmd], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)


def verify_target_utilities() -> None:
    """Bind the run to the target's own qualified EdgeOS userspace."""
    rc, out = guest(
        "sha256sum /sbin/ip /bin/ping6 /sbin/ip6tables /bin/busybox")
    missing = [path for path, sha in FIRMWARE_UTILS.items()
               if not re.search(
                   rf"(?m)^{re.escape(sha)}\s+{re.escape(path)}$", out)]
    if rc != 0 or missing:
        raise RuntimeError(
            "target userspace does not match the qualified EdgeOS 3.0.1 "
            "firmware: " + (", ".join(missing) or out[-300:]))
    mod.record("staging target utilities verified", True,
               ",".join(FIRMWARE_UTILS))


def stage_guest() -> int:
    """Stage only the experiment's own files; reuse the target userspace.

    The previous package uploaded a 15.8 MB runtime tar and extracted a
    15.4 MB duplicate into tmpfs.  The target already runs the exact
    firmware userspace, so it is reused under hash verification and only
    the experiment's own artifacts (module, harness, wrapper, tools,
    invariant script and, because EdgeOS has no ``timeout``, the static
    bounded-timeout BusyBox) are staged.
    """
    r = _ssh("mkdir -p /tmp/h4/bin /tmp/h4/caps /tmp/h4/prior /tmp/h4/private")
    if r.returncode != 0:
        raise RuntimeError(f"staging mkdir: {r.stdout[-300:]}")
    before = physical_resource_state()
    verify_target_utilities()
    _scp(CANDIDATE_LOCAL, "/tmp/h4/srv6_core.ko")
    _scp(HARNESS_PATH, "/tmp/h4/h4-legacy.sh")
    _scp(WRAPPER_PATH, "/tmp/h4/bin/h4-ping6")
    for name in ("sr6inject", "srv6sniff", "udp6", "tcp6"):
        _scp(MIPS_TOOLS / name, f"/tmp/h4/bin/{name}")
    _scp(REPO / "scripts" / "h3" / "capture-invariants.sh",
         "/tmp/h4/bin/capture-invariants.sh")
    rc, out = guest(
        "if command -v timeout >/dev/null 2>&1; then "
        "ln -sf \"$(command -v timeout)\" /tmp/h4/bin/timeout; "
        "echo TIMEOUT_PRESENT; else echo TIMEOUT_ABSENT; fi")
    if line_token("TIMEOUT_ABSENT", out):
        _scp(STATIC_BUSYBOX, "/tmp/h4/bin/busybox")
        guest("ln -sf busybox /tmp/h4/bin/timeout")
    rc, out = guest(
        "/tmp/h4/bin/timeout -t 1 sh -c 'exit 0' >/dev/null 2>&1 "
        "&& echo TIMEOUT_BB || { /tmp/h4/bin/timeout 1 sh -c 'exit 0' "
        ">/dev/null 2>&1 && echo TIMEOUT_CORE || echo TIMEOUT_FAIL; }")
    if rc != 0 or not (line_token("TIMEOUT_BB", out)
                       or line_token("TIMEOUT_CORE", out)):
        raise RuntimeError(f"timeout provider failed: {out[-300:]}")
    rc, out = guest("chmod +x /tmp/h4/bin/* /tmp/h4/h4-legacy.sh && "
                    "echo H4_STAGE_OK")
    if rc != 0 or not line_token("H4_STAGE_OK", out):
        raise RuntimeError(f"staging failed: {out[-500:]}")
    rc, out = guest(
        "sha256sum /tmp/h4/srv6_core.ko /tmp/h4/h4-legacy.sh "
        "/tmp/h4/bin/h4-ping6")
    expected = (
        (CANDIDATE_SHA, "/tmp/h4/srv6_core.ko"),
        (HARNESS_SHA, "/tmp/h4/h4-legacy.sh"),
        (WRAPPER_SHA, "/tmp/h4/bin/h4-ping6"),
    )
    if rc != 0 or any(
            not re.search(rf"(?m)^{re.escape(sha)}\s+{re.escape(path)}$", out)
            for sha, path in expected):
        raise RuntimeError(f"staged hash mismatch: {out[-500:]}")
    rc, out = guest(
        "test -x /tmp/h4/bin/sr6inject && test -x /tmp/h4/bin/srv6sniff "
        "&& test -x /tmp/h4/bin/udp6 && test -x /tmp/h4/bin/tcp6 "
        "&& test -x /sbin/ip && test -x /sbin/ip6tables "
        "&& test -x /bin/ping6 && test -x /tmp/h4/bin/timeout "
        "&& test -x /tmp/h4/bin/h4-ping6 && echo TOOLS_OK")
    if rc != 0 or not line_token("TOOLS_OK", out):
        raise RuntimeError("staged tools incomplete")
    # Report the allocated staging size.  The parser is anchored to the
    # "du" output line; the command must not filter that line (awk would
    # leave only the number and the anchored parser would correctly refuse
    # to treat an unlabelled number as the staging allocation).
    rc, out = guest("du -sk /tmp/h4")
    staged_kb = parse_staging_kb(out)
    after = physical_resource_state()
    before_shmem = (before or {}).get("shmem_kb")
    after_shmem = (after or {}).get("shmem_kb")
    shmem_delta = (after_shmem - before_shmem
                   if isinstance(before_shmem, int)
                   and isinstance(after_shmem, int) else None)
    STAGING_MEASUREMENT.clear()
    STAGING_MEASUREMENT.update({
        "allocated_kb": staged_kb if staged_kb >= 0 else None,
        "shmem_before_kb": before_shmem,
        "shmem_after_kb": after_shmem,
        "shmem_delta_kb": shmem_delta,
    })
    mod.log("H4_PHYSICAL_STAGING_ALLOC_KB "
            f"{staged_kb if staged_kb >= 0 else 'unavailable'}")
    mod.log("H4_PHYSICAL_STAGING_SHMEM_DELTA_KB "
            f"{shmem_delta if shmem_delta is not None else 'unavailable'} "
            f"(before={before_shmem} after={after_shmem}); "
            "allocated size and total Shmem change are distinct measurements")
    if not staging_budget_ok(staged_kb):
        raise RuntimeError(
            f"staged footprint {staged_kb} kB exceeds the budget "
            f"{STAGING_ESTIMATE_KB}+{STAGING_TOLERANCE_KB} kB")
    rc, out = guest("/sbin/ip -V; /bin/ping6 -V; /sbin/ip6tables -V")
    mod.log("H4_PHYSICAL_STAGE_RUNTIME " + out.strip().replace("\n", " | ")[-400:])
    rc, out = guest("cat /proc/sys/kernel/tainted")
    mod.log(f"H4_PREINSMOD_TAINT {out.strip()}")
    return staged_kb

def capture_erx(label: str) -> bool:
    rc, out = guest(
        "sudo -n env PATH=/tmp/h4/bin:/sbin:/usr/sbin:/usr/bin:/bin "
        "H3_IP=/sbin/ip H3_MODULE=srv6_core "
        f"H3_VTYSH=vtysh vbash /tmp/h4/bin/capture-invariants.sh {label} "
        f"/tmp/h4/private/invariants/{label}", timeout=120)
    ok = rc == 0 and f"H3_INVARIANTS_OK label={label}" in out
    mod.record(f"ER-X invariants {label}", ok, out.strip()[-160:])
    return ok


def compare_erx(evidence: Path | None) -> bool:
    if evidence is None:
        mod.record("ER-X pre/post invariants", False,
                   "no evidence tar from this run")
        return False
    dest = WORK / "erx-evidence" / "compare"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    subprocess.run(["tar", "-xf", str(evidence), "-C", str(dest)], check=True)
    pre = dest / "h4" / "private" / "invariants" / "pre"
    post = dest / "h4" / "private" / "invariants" / "post"
    r = subprocess.run(
        ["python3", str(REPO / "scripts" / "h3" / "compare-invariants.py"),
         str(pre), str(post)], text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT)
    ok = r.returncode == 0 and "INVARIANTS PASS" in r.stdout
    mod.record("ER-X pre/post invariants", ok, r.stdout.strip()[-160:])
    return ok


def insert_module() -> None:
    rc, out = guest("insmod /tmp/h4/srv6_core.ko", timeout=60)
    if rc != 0:
        raise RuntimeError(f"insmod failed: {out[-400:]}")
    rc, out = guest("grep '^srv6_core ' /proc/modules")
    if rc != 0 or not re.search(r"(?m)^srv6_core\s+\d+", out):
        raise RuntimeError("module not present after insmod")
    mod.log("H4_INSMOD " + out.strip())
    rc, out = guest("cat /sys/module/srv6_core/taint 2>/dev/null || echo "
                    "TAINT_UNAVAILABLE")
    mod.log("H4_MODULE_TAINT " + out.strip())
    rc, out = guest("cat /proc/sys/kernel/tainted")
    mod.log(f"H4_POSTINSMOD_TAINT {out.strip()}")
    rc, out = guest("dmesg | tail -30")
    mod.log("H4_INSMOD_DMESG\n" + out[-3000:])


def setup_guest(skip_inner: bool = False) -> None:
    prefix = guest_env()
    if skip_inner:
        prefix += "H4_SKIP_INNER=1 "
    rc, out = guest(f"{prefix}{harness_cmd('setup')}", timeout=180)
    if rc != 0 or "H4_LEGACY_SETUP PASS" not in out:
        mod.log(out[-3000:])
        raise RuntimeError("guest setup failed")
    rc, out = guest(f"{prefix}{harness_cmd('check')}", timeout=60)
    if rc != 0 or "H4_LEGACY_CHECK PASS" not in out:
        mod.log(out[-3000:])
        raise RuntimeError("guest check failed")
    rc, state = guest(
        "{ echo -n 'SEG6_ALL='; cat /proc/sys/net/ipv6/conf/all/seg6_enabled; "
        f"echo -n 'SEG6_UL='; cat /proc/sys/net/ipv6/conf/{ERX_UL}/seg6_enabled; "
        "echo -n 'FWD_ALL='; cat /proc/sys/net/ipv6/conf/all/forwarding; "
        f"echo -n 'FWD_UL='; cat /proc/sys/net/ipv6/conf/{ERX_UL}/forwarding; "
        "echo -n 'TUNSRC='; /sbin/ip sr tunsrc show 2>/dev/null | awk "
        "'{print $NF}'; }")
    mod.log("H4_GUEST_STATE " + state.strip().replace("\n", " ")[-400:])


def collect_evidence() -> Path | None:
    dest = WORK / "erx-evidence"
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / time.strftime("erx-h4-%Y%m%dT%H%M%SZ.tar", time.gmtime())
    with open(out, "wb") as fh:
        r = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
             f"{ERX_USER}@{ERX_HOST}", "sudo -n tar -C /tmp -cf - h4"],
            stdout=fh, stderr=subprocess.PIPE)
    if r.returncode != 0:
        mod.record("evidence collection", False,
                   f"ssh/tar rc={r.returncode}")
        return None
    mod.record("evidence collection", True, f"{out} {out.stat().st_size} bytes")
    return out


def _remove_staging() -> bool:
    rc, out = guest("rm -rf /tmp/h4; test ! -e /tmp/h4 && "
                    "echo H4_STAGING_REMOVED")
    ok = rc == 0 and line_token("H4_STAGING_REMOVED", out)
    mod.record("teardown staging removed", ok, out.strip()[-120:])
    return ok


def guest_state() -> tuple[bool, bool, bool]:
    """Read-only experiment state: (harness staged, module present, h4 ns)."""
    rc, out = guest(
        "test -e /tmp/h4/h4-legacy.sh && echo STAGED=yes || echo STAGED=no; "
        "grep -q '^srv6_core ' /proc/modules && echo MODULE=yes "
        "|| echo MODULE=no; "
        "ip netns list | grep -q '^h4' && echo NS=yes || echo NS=no")
    return (line_token("STAGED=yes", out), line_token("MODULE=yes", out),
            line_token("NS=yes", out))


def _verify_absent() -> bool:
    """Independently verify that no experimental state remains."""
    rc, out = guest(
        "test -e /tmp/h4 && echo STAGE_PRESENT || echo STAGE_ABSENT; "
        "grep -q '^srv6_core ' /proc/modules && echo MODULE_PRESENT "
        "|| echo MODULE_ABSENT; "
        "ip netns list | grep -q '^h4' && echo NS_PRESENT || echo NS_ABSENT")
    return (line_token("STAGE_ABSENT", out)
            and line_token("MODULE_ABSENT", out)
            and line_token("NS_ABSENT", out))


def _verify_residual(expect_harness: bool) -> bool:
    """Verify guest residual state before the staging is removed.

    The harness cleanup already verifies routes, boundaries, namespaces,
    interfaces and restored settings; this is the controller's independent
    check that no experiment state remains and that the recovery harness is
    still present when it is needed.
    """
    rc, out = guest(
        "test -e /tmp/h4/h4-legacy.sh && echo HARNESS_PRESENT "
        "|| echo HARNESS_ABSENT; "
        "grep -q '^srv6_core ' /proc/modules && echo MODULE_PRESENT "
        "|| echo MODULE_ABSENT; "
        "ip netns list | grep -q '^h4' && echo NS_PRESENT || echo NS_ABSENT; "
        "ip -6 route show table all 2>/dev/null | grep -q '2001:db8:9001' "
        "&& echo ROUTE_PRESENT || echo ROUTE_ABSENT")
    harness_present = line_token("HARNESS_PRESENT", out)
    harness_ok = (harness_present if expect_harness
                  else line_token("HARNESS_ABSENT", out))
    module_absent = line_token("MODULE_ABSENT", out)
    ns_absent = line_token("NS_ABSENT", out)
    route_absent = line_token("ROUTE_ABSENT", out)
    ok = harness_ok and module_absent and ns_absent and route_absent
    mod.record("teardown guest residual state", ok,
               f"harness={'present' if harness_present else 'absent'} "
               f"module={'absent' if module_absent else 'present'} "
               f"namespaces={'absent' if ns_absent else 'present'} "
               f"routes={'absent' if route_absent else 'present'}")
    return ok


def cleanup_guest() -> bool:
    """Guest teardown that never deletes its own recovery tooling.

    The staged harness is removed by ``cleanup_all`` only after guest and
    host teardown and residual verification have all succeeded.  A failed
    cleanup, an undrained reference count or a failed module removal leaves
    ``/tmp/h4`` in place so the qualified recovery procedure remains
    available.  Evidence collection is read-only with respect to staging.
    """
    if _guest is None:
        mod.record("teardown guest experimental state", True,
                   "no guest started")
        return True
    try:
        staged, module, ns = guest_state()
        if not staged and not module and not ns:
            # The run aborted before staging or insertion: nothing was
            # attempted, so nothing is classified as a cleanup failure.
            clean = _verify_residual(expect_harness=False)
            mod.record_status("teardown guest experimental state", "NOT_RUN",
                              "nothing was staged and no module was inserted")
            mod.record_status("teardown module removal", "NOT_APPLICABLE",
                              "no module was inserted")
            mod.record_status("teardown evidence collection", "NOT_APPLICABLE",
                              "nothing was staged")
            return clean
        if not staged:
            mod.record("teardown guest experimental state", False,
                       "staging is absent but the module or a namespace remains")
            mod.record("teardown module removal", False,
                       "not attempted: the recovery harness is absent")
            collect_evidence()
            mod.record_status("teardown staging retained", "RETAINED",
                              "no staging to retain; recovery requires the evidence")
            return False
        rc, out = guest(harness_cmd("cleanup"), timeout=120)
        clean = rc == 0 and "H4_LEGACY_CLEANUP PASS" in out
        if not clean:
            status = "RETAINED" if "H4_LEGACY_CLEANUP RETAIN" in out else "FAIL"
            mod.record_status("teardown guest experimental state", status,
                              out.strip()[-160:])
            mod.record("teardown module removal", False,
                       "not attempted: cleanup incomplete")
            collect_evidence()
            mod.record_status("teardown staging retained", "RETAINED",
                              "cleanup failed; recovery tooling preserved")
            return False
        mod.record("teardown guest experimental state", True,
                   out.strip()[-160:])

        rc, out = guest("grep -q '^srv6_core ' /proc/modules && "
                        "echo PRESENT || echo ABSENT")
        module = line_token("PRESENT", out)
        if not module:
            mod.record_status("teardown module drain", "NOT_APPLICABLE",
                              "no module was inserted")
            mod.record_status("teardown module removal", "NOT_APPLICABLE",
                              "no module was inserted")
            module_ok = True
        else:
            rc, out = guest(harness_cmd("module-refs"), timeout=30)
            match = re.search(r"H4_MODULE_REFS\s+(\S+)", out)
            refs = match.group(1) if match else "unknown"
            if refs != "0":
                mod.record("teardown module drain", False,
                           f"references not drained ({refs}); removal not attempted")
                mod.record("teardown module removal", False, "deferred")
                collect_evidence()
                mod.record_status("teardown staging retained", "RETAINED",
                                  "module references not drained; recovery tooling preserved")
                return False
            mod.record("teardown module drain", True, "0 references")
            rc, out = guest("rmmod srv6_core", timeout=30)
            rc2, out2 = guest("grep -q '^srv6_core ' /proc/modules && "
                              "echo H4_MODULE_PRESENT || echo H4_MODULE_ABSENT",
                              timeout=30)
            gone = rc == 0 and line_token("H4_MODULE_ABSENT", out2)
            mod.record("teardown module removal", gone, out2.strip()[-100:])
            rc, dmesg = guest("dmesg | tail -30")
            mod.log("H4_RMMOD_DMESG\n" + dmesg[-3000:])
            module_ok = gone

        residual_ok = _verify_residual(expect_harness=True)
        post_capture_ok = capture_erx("post")
        evidence = collect_evidence()
        if PRE_CAPTURE_TAKEN:
            invariants_ok = compare_erx(evidence)
            gate_ok = post_capture_ok and invariants_ok
        else:
            # The run aborted before the pre-mutation capture: there is
            # nothing to compare.  This is not a cleanup failure and must not
            # retain the staging or block a retry.
            mod.record_status("ER-X pre/post invariants", "NOT_APPLICABLE",
                              "no pre-mutation capture in this execution")
            gate_ok = True
        return module_ok and residual_ok and gate_ok
    except Exception as exc:  # noqa: BLE001
        mod.log(f"guest cleanup exception: {exc}")
        mod.record("teardown guest experimental state", False, str(exc))
        try:
            collect_evidence()
        except Exception as evidence_exc:  # noqa: BLE001
            mod.log(f"evidence collection exception: {evidence_exc}")
        mod.record_status("teardown staging retained", "RETAINED",
                          "cleanup exception; recovery tooling preserved")
        return False


def cleanup_all() -> bool:
    """Fail-closed teardown; staging is removed only after complete success."""
    if mod.PRESERVE:
        mod.record_status("teardown (preserve mode)", "PRESERVED",
                          "lab state retained; not a cleanup PASS")
        return True
    if _guest is None:
        host_ok = teardown_host()
        mod.record("teardown", host_ok, "no guest session; host teardown only")
        return host_ok
    try:
        guest_ok = cleanup_guest()
        host_ok = teardown_host()
        final_ok = False
        if guest_ok and host_ok:
            removed = _remove_staging()
            if removed:
                residual_ok = _verify_absent()
                post_ok = physical_resource_gate("post-teardown",
                                                 raise_on_fail=False)
                final_ok = residual_ok and post_ok
                mod.record("teardown residual state", residual_ok,
                           "independent verification after staging removal")
            else:
                mod.record("teardown residual state", False,
                           "staging removal failed; recovery tooling may remain")
        else:
            mod.record_status("teardown staging retained", "RETAINED",
                              "guest or host teardown failed; recovery tooling preserved")
            mod.record("teardown residual state", False,
                       "teardown incomplete; staging retained")
        mod.record("teardown", final_ok,
                   "all experimental state removed" if final_ok
                   else "residual state or retained recovery tooling")
        return final_ok
    except Exception as exc:  # noqa: BLE001
        mod.log(f"H4_CLEANUP_ABORTED: {exc}")
        mod.record("teardown", False, str(exc))
        return False
    finally:
        stop_guest()

def stop_guest() -> None:
    global _guest
    if _guest is not None:
        try:
            _guest.close()
        finally:
            _guest = None


# ---------------------------------------------------------------------------
# Physical resource gates (ER-X; the guest's storage is not the target).
# ---------------------------------------------------------------------------

HEALTH_PREV: dict = {}
HEALTH_STALLS = 0


def check_health(health: dict | None) -> tuple[list[str], list[str]]:
    """Evaluate one health sample; escalate sustained direct-reclaim stalls."""
    global HEALTH_PREV, HEALTH_STALLS
    if not health or all(v is None for v in health.values()):
        return [], []
    failures, warnings = health_findings(HEALTH_PREV, health)
    if warnings:
        HEALTH_STALLS += 1
        if HEALTH_STALLS >= 2:
            failures.extend(warnings)
            warnings = []
    else:
        HEALTH_STALLS = 0
    HEALTH_PREV = dict(health)
    return failures, warnings


def physical_health_keys(values: dict) -> dict:
    return {key: values.get(key) for key in (
        "shmem_kb", "slab_kb", "sunreclaim_kb", "oom_kill", "allocstall",
        "pgscan_direct", "pgsteal_direct", "sock_tcp", "sock_udp",
        "dmesg_fail")}


def physical_resource_state() -> dict[str, int | float] | None:
    rc, out = guest(
        "free -k; df -k / /tmp; cat /proc/loadavg; "
        "grep -E '^(Shmem|Slab|SUnreclaim):' /proc/meminfo; "
        "grep -E '^(oom_kill |allocstall|pgscan_direct|pgsteal_direct)' "
        "/proc/vmstat; cat /proc/net/sockstat 2>/dev/null; "
        "echo H4_DMESG_FAIL $(dmesg 2>/dev/null | grep -Eci "
        "'out of memory|oom-kill|page allocation failure|allocation failure')",
        timeout=30)
    values = parse_erx_resource(out)
    if values is None:
        mod.log(f"H4_RESOURCE_RAW {out[-500:]!r}")
        return None
    health = parse_erx_health(out)
    if health:
        values.update(health)
    return values


def physical_resource_gate(phase: str, raise_on_fail: bool = True) -> bool:
    values = physical_resource_state()
    name = f"physical resource gate {phase}"
    policy = (mod.RESOURCE_POLICY.get("phases", {})
              .get(phase.replace("-", "_"), {}))
    if values is None or not policy:
        mod.record(name, False, "missing resource state or policy")
        if raise_on_fail:
            raise mod.CheckpointFailure(name)
        return False
    checks = (
        ("mem_available_kb", "min", policy.get("mem_available_kb_min")),
        ("rootfs_free_kb", "min", policy.get("rootfs_free_kb_min")),
        ("tmp_free_kb", "min", policy.get("tmp_free_kb_min")),
        ("load", "max", policy.get("load_max_exclusive")),
    )
    failures = []
    for key, kind, limit in checks:
        if limit is None:
            failures.append(f"policy missing {key}")
            continue
        value = values[key]
        ok = value >= limit if kind == "min" else value < limit
        if not ok:
            failures.append(f"{key}={value} vs {kind} {limit}")
    health = physical_health_keys(values)
    health_failures, health_warnings = check_health(health)
    failures.extend(health_failures)
    if all(v is None for v in health.values()):
        mod.record_status(f"{name} health", "NOT_APPLICABLE",
                          "vendor kernel did not expose the counters")
    elif health_failures:
        pass
    elif health_warnings:
        mod.record_status(f"{name} health", "WARN",
                          "; ".join(health_warnings))
    else:
        mod.record(f"{name} health", True,
                   f"shmem={health['shmem_kb']} slab={health['slab_kb']} "
                   f"sunreclaim={health['sunreclaim_kb']}")
    if health_warnings and not health_failures:
        mod.record_status(name + " warning", "WARN",
                          "; ".join(health_warnings))
    if failures:
        mod.record(name, False, "; ".join(failures))
        if raise_on_fail:
            raise mod.CheckpointFailure(name)
        return False
    mod.record(name, True,
               f"mem={values['mem_available_kb']} "
               f"root={values['rootfs_free_kb']} "
               f"tmp={values['tmp_free_kb']} load={values['load']}")
    return True


def parse_staging_kb(out: str) -> int:
    """Parse the du -sk /tmp/h4 output line, not the echoed command buffer."""
    match = re.search(r"(?m)^(\d+)\s+/tmp/h4\r?$", out)
    return int(match.group(1)) if match else -1


def staging_budget_ok(staged_kb: int) -> bool:
    """True when the measured staging stays within the planned budget."""
    return 0 <= staged_kb <= STAGING_ESTIMATE_KB + STAGING_TOLERANCE_KB


def required_start_kb(floor_kb: int, staging_kb: int,
                      delta_kb: int = EXPERIMENT_DELTA_KB,
                      margin_kb: int = SAFETY_MARGIN_KB) -> int:
    """MemAvailable required so staging plus the experiment stays above the floor."""
    return floor_kb + staging_kb + delta_kb + margin_kb


def headroom_requirement_kb(phase: str, staging_kb: int) -> tuple[int, int, int]:
    """Return (requirement, phase minimum, runtime floor) for a headroom phase."""
    phases = mod.RESOURCE_POLICY.get("phases", {})
    runtime_floor = int(
        phases.get("runtime_abort", {}).get("mem_available_kb_min", 0))
    phase_key = "starting" if phase == "pre-staging" else "pre_mutation"
    phase_min = int(phases.get(phase_key, {}).get("mem_available_kb_min", 0))
    budget = required_start_kb(runtime_floor, staging_kb)
    return max(phase_min, budget), phase_min, runtime_floor


def headroom_gate(phase: str, staging_kb: int) -> bool:
    """Check the revised phase minimum and the staging/delta/margin budget."""
    need, phase_min, runtime_floor = headroom_requirement_kb(phase, staging_kb)
    values = physical_resource_state()
    name = f"headroom gate {phase}"
    ok = (values is not None and phase_min > 0 and runtime_floor > 0
          and values["mem_available_kb"] >= need)
    detail = (f"mem={values['mem_available_kb'] if values else 'unavailable'} "
              f"need>={need} phase_min={phase_min} floor={runtime_floor} "
              f"staging={staging_kb} delta={EXPERIMENT_DELTA_KB} "
              f"margin={SAFETY_MARGIN_KB}")
    mod.record(name, ok, detail)
    if not ok:
        raise mod.CheckpointFailure(name)
    return True


# ---------------------------------------------------------------------------
# Physical Jayne host setup/teardown (the rehearsal driver's assertions).
# ---------------------------------------------------------------------------

def cleanup_host(verify: bool = False) -> bool:
    for name in ("h4j0", "h4j1", "h4j2", "h4decoy"):
        mod.host(f"ip netns del {name} 2>/dev/null || true")
    if not verify:
        return True
    out = mod.host_out("ip netns list")
    left = [n for n in ("h4j0", "h4j1", "h4j2", "h4decoy")
            if re.search(rf"(?m)^{re.escape(n)}\b", out)]
    mod.record("teardown host experimental namespaces", not left,
               ",".join(left) if left else "none")
    parent = mod.host_out(f"ip -d link show {JAYNE_UL}")
    prom = re.search(r"promiscuity (\d+)", parent)
    prom_ok = prom is not None and prom.group(1) == "0"
    mod.record("teardown host macvlan parent promiscuity restored", prom_ok,
               prom.group(0) if prom else "unreadable")
    return not left and prom_ok


def setup_host() -> None:
    cleanup_host()
    for name in ("h4j0", "h4j1", "h4j2", "h4decoy"):
        if not mod.host_ok(f"ip netns add {name}"):
            raise RuntimeError(f"netns {name}")
        mod.host_ok(f"ip netns exec {name} ip link set lo up")

    for ns, dev, addr in (
        ("h4j1", "h4j1i", "2001:db8:4a01::1/64"),
        ("h4j2", "h4j2i", "2001:db8:4a02::1/64"),
        ("h4decoy", "h4decoyi", "2001:db8:4d00::1/64"),
    ):
        peer = dev[:-1] + "s"
        for cmd in (
            f"ip link add {dev} type veth peer name {peer}",
            f"ip link set {dev} netns h4j0",
            f"ip link set {peer} netns {ns}",
            f"ip -n h4j0 link set {dev} up",
            f"ip -n {ns} link set {peer} up",
            f"ip -n h4j0 -6 addr add {addr} dev {dev}",
        ):
            if not mod.host_ok(cmd):
                raise RuntimeError(f"service veth setup: {cmd}")

    for cmd in (
        f"ip link add link {JAYNE_UL} name h4j0u type macvlan mode private",
        "ip link set h4j0u netns h4j0",
        "ip netns exec h4j0 sh -c 'echo 1 > "
        "/proc/sys/net/ipv6/conf/default/addr_gen_mode'",
        "ip -n h4j0 link set h4j0u addrgenmode none",
        "ip -n h4j0 link set h4j0u mtu 1430 up",
        f"ip -n h4j0 -6 addr add {MACVLAN_ADDR}/64 dev h4j0u nodad",
    ):
        if not mod.host_ok(cmd):
            raise RuntimeError(f"macvlan setup: {cmd}")
    out = mod.host_out("ip -n h4j0 -d link show h4j0u")
    if "macvlan mode private" not in out or "addrgenmode none" not in out:
        raise RuntimeError(f"macvlan attributes: {out.strip()[:240]}")
    parent = mod.host_out(f"ip -d link show {JAYNE_UL}")
    if "promiscuity 1" not in parent:
        raise RuntimeError(
            f"macvlan parent promiscuity not raised: {parent.strip()[:240]}")

    mod.host_ok("ip -n h4j1 -6 addr add 2001:db8:4a01::2/64 dev h4j1s")
    mod.host_ok("ip -n h4j1 -6 addr add 2001:db8:4000::21/128 dev h4j1s")
    mod.host_ok("ip -n h4j1 -6 route add 2001:db8:4000::/64 "
                "via 2001:db8:4a01::1")
    mod.host_ok("ip -n h4j2 -6 addr add 2001:db8:4a02::2/64 dev h4j2s")
    mod.host_ok("ip -n h4j2 -6 addr add 2001:db8:4000::22/128 dev h4j2s")
    mod.host_ok("ip -n h4j2 -6 route add 2001:db8:4000::/64 "
                "via 2001:db8:4a02::1")
    mod.host_ok("ip -n h4decoy -6 addr add 2001:db8:4d00::2/64 dev h4decoys")
    mod.host_ok("ip -n h4decoy -6 addr add 2001:db8:4000::99/128 dev h4decoys")

    mod.host_ok(f"ip netns exec h4j0 ip sr tunsrc set {MACVLAN_ADDR}")
    mod.host_ok("ip netns exec h4j0 sh -c 'echo 1 > "
                "/proc/sys/net/ipv6/conf/all/forwarding; "
                "echo 1 > /proc/sys/net/ipv6/conf/all/seg6_enabled; "
                "echo 1 > /proc/sys/net/ipv6/conf/h4j0u/forwarding; "
                "echo 1 > /proc/sys/net/ipv6/conf/h4j0u/seg6_enabled'")

    mod.host_ok("ip netns exec h4j0 ip6tables -t mangle -N H4_BOUNDARY")
    for sid in (mod.JSID1, mod.JSID3, mod.JSIDX):
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i h4j0u -s {ERX_UL_ADDR} -d {sid}/128 -m comment "
                    f"--comment h4-allow-{sid} -j ACCEPT")
    for sid in (mod.SID1, mod.SID3):
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i h4j0u -s {MACVLAN_ADDR} -d {sid}/128 -m comment "
                    f"--comment h4-nextseg-{sid} -j ACCEPT")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i h4j0u -d {mod.JAYNE_LOC}::/64 -m comment "
                f"--comment h4-locator-drop -j DROP")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"! -i h4j0u -d {mod.JAYNE_LOC}::/64 -m comment "
                f"--comment h4-untrusted-drop -j DROP")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-d {mod.ERX_LOC}::/64 -m comment "
                f"--comment h4-remote-locator-drop -j DROP")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-d {MACVLAN_ADDR}/128 -m comment "
                f"--comment h4-underlay-local -j RETURN")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-d {ERX_UL_ADDR}/128 -m comment "
                f"--comment h4-underlay-peer -j RETURN")
    for dev in ("h4j1i", "h4j2i", "h4decoyi"):
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i {dev} -d {mod.SERVICE} -m comment "
                    f"--comment h4-svc-out-{dev} -j ACCEPT")
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i {dev} -d ff00::/8 -m comment "
                    f"--comment h4-svc-mcast-{dev} -j ACCEPT")
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i {dev} -d fe80::/10 -m comment "
                    f"--comment h4-svc-ll-{dev} -j ACCEPT")
    for dev, link in (("h4j1i", "2001:db8:4a01::/64"),
                      ("h4j2i", "2001:db8:4a02::/64"),
                      ("h4decoyi", "2001:db8:4d00::/64")):
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i {dev} -d {link} -m comment "
                    f"--comment h4-svc-link-{dev} -j ACCEPT")
    for dev in ("h4j1i", "h4j2i", "h4decoyi"):
        mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i {dev} -m comment --comment h4-svc-drop-{dev} -j DROP")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-d {mod.SERVICE} -m comment "
                f"--comment h4-service-return -j RETURN")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i h4j0u -p ipv6-icmp --icmpv6-type 135 -m comment "
                f"--comment h4-nd-solicit -j RETURN")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i h4j0u -s {ERX_UL_ADDR} -m comment "
                f"--comment h4-source-contain -j DROP")
    mod.host_ok("ip netns exec h4j0 ip6tables -t mangle -I PREROUTING 1 "
                "-j H4_BOUNDARY")

    mod.host_ok("ip netns exec h4j0 ip6tables -N H4_INNER")
    for dev in ("h4j1i", "h4j2i", "h4decoyi"):
        mod.host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
                    f"-d {mod.SERVICE} -o {dev} -m comment "
                    f"--comment h4-inner-{dev} -j ACCEPT")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
                f"-d {mod.JAYNE_LOC}::/64 -m comment "
                f"--comment h4-inner-outer -j ACCEPT")
    mod.host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
                f"-d {mod.ERX_LOC}::/64 -m comment "
                f"--comment h4-inner-outer-remote -j ACCEPT")
    mod.host_ok("ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
                "-m comment --comment h4-inner-drop -j DROP")
    mod.host_ok("ip netns exec h4j0 ip6tables -I FORWARD 1 -j H4_INNER")
    mod.save_h4j0_rules()

    h4j0 = [
        f"ip -n h4j0 -6 route add {mod.SERVICE} dev h4decoyi proto 99",
        f"ip -n h4j0 -6 route add {mod.SERVICE} dev h4j1i table 200 proto 99",
        f"ip -n h4j0 -6 route add {mod.SERVICE} dev h4j2i table 201 proto 99",
        f"ip -n h4j0 -6 route add {mod.JSID1}/128 encap seg6local action "
        f"End.DT6 table 200 dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {mod.JSIDX}/128 encap seg6local action End.X "
        f"nh6 {mod.ROUTE_NEXT_HOP} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {mod.JSID3}/128 encap seg6local action "
        f"End.DT6 table 201 dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {mod.SVC1}/128 encap seg6 mode encap "
        f"segs {mod.SID1} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {mod.SVC2}/128 encap seg6 mode encap "
        f"segs {mod.SID3} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {mod.SVC1X}/128 encap seg6 mode encap "
        f"segs {mod.SIDX},{mod.SID1} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {mod.ERX_LOC}::/64 via {mod.ROUTE_NEXT_HOP} "
        f"dev h4j0u proto 99",
    ]
    for cmd in h4j0:
        if not mod.host_ok(cmd):
            raise RuntimeError(f"h4j0 setup: {cmd}")
    mod.log("H4_HOST_SETUP_OK")


def initial_ns_snapshot() -> dict[str, str]:
    def norm_addr(text: str) -> str:
        text = re.sub(r" valid_lft \S+", "", text)
        text = re.sub(r" preferred_lft \S+", "", text)
        return "\n".join(line.rstrip() for line in text.splitlines()
                         if line.strip())

    vxlan = mod.sh_out(f"ip -d link show {JAYNE_UL} 2>/dev/null || echo absent")
    prom = re.search(r"promiscuity (\d+)", vxlan)
    return {
        "all_forwarding": mod.sh_out(
            "cat /proc/sys/net/ipv6/conf/all/forwarding"),
        "default_forwarding": mod.sh_out(
            "cat /proc/sys/net/ipv6/conf/default/forwarding"),
        "all_accept_ra": mod.sh_out(
            "cat /proc/sys/net/ipv6/conf/all/accept_ra"),
        "default_accept_ra": mod.sh_out(
            "cat /proc/sys/net/ipv6/conf/default/accept_ra"),
        "default_routes": mod.normalise_routes(
            mod.sh_out("ip -6 route show default")),
        "hostfwd": mod.host_out(
            "ip6tables -S 2>/dev/null | grep -c H4_HOSTFWD || true").strip(),
        "firewall6": mod.host_out("ip6tables -S"),
        "vxlan": vxlan,
        "vxlan_addr": norm_addr(mod.sh_out(
            f"ip -6 addr show dev {JAYNE_UL} 2>/dev/null || echo absent")),
        "vxlan_promisc": prom.group(1) if prom else "absent",
    }


def test_a_physical() -> None:
    h = mod.host(f"ip netns exec h4j0 ping -6 -c 3 -W 3 {ERX_UL_ADDR}")
    mod.expect(h.returncode == 0 and "3 received" in h.stdout,
               "A: experimental->guest underlay ICMPv6",
               h.stdout.strip()[-160:])
    rc, out = guest(harness_cmd("ping6", ERX_UL, MACVLAN_ADDR, "3", "10"),
                    timeout=30)
    mod.expect("H4_PING6 DELIVERED" in out,
               "A: guest->experimental underlay ICMPv6",
               out.strip()[-240:])
    out = mod.host_out("ip -n h4j0 -d link show h4j0u")
    mod.expect("mtu 1430" in out and "macvlan mode private" in out
               and "addrgenmode none" in out,
               "A: macvlan transport MTU/mode/link-local suppression",
               out.strip()[:160])
    out = mod.host_out("ip netns exec h4j0 ip -6 addr show dev h4j0u")
    mod.expect(MACVLAN_ADDR in out and "fe80" not in out,
               "A: macvlan experimental address without link-local",
               out.strip()[:160])
    out = mod.host_out(f"ip -n h4j0 -6 route show {mod.ERX_LOC}::/64")
    mod.expect(mod.ERX_LOC in out, "A: experimental route to ER-X locator",
               out.strip()[:160])
    rc, out = guest(f"ip link show {ERX_UL}")
    mod.expect("mtu 1430" in out, "A: guest underlay MTU 1430",
               out.strip()[:120])
    rc, out = guest(f"ip -6 route show {mod.JAYNE_LOC}::/64")
    mod.expect(mod.JAYNE_LOC in out, "A: guest route to Jayne locator",
               out.strip()[:160])

    now = initial_ns_snapshot()
    for key in ("all_forwarding", "default_forwarding", "all_accept_ra",
                "default_accept_ra", "default_routes", "hostfwd",
                "vxlan_addr"):
        mod.expect(now[key] == mod.HOST_INVARIANTS.get(key),
                   f"A: production invariant unchanged: {key}",
                   (now[key] or "empty")[:120])
    mod.expect(now["vxlan_promisc"] == "1",
               "A: macvlan parent promiscuity raised as authorized",
               now["vxlan_promisc"])
    mod.expect(now["firewall6"] == mod.HOST_INVARIANTS.get("firewall6"),
               "A: production ip6tables unchanged",
               "initial-namespace rule set")
    rc, out = guest(harness_cmd("check"), timeout=30)
    mod.expect(rc == 0 and "H4_LEGACY_CHECK PASS" in out,
               "A: legacy boundary/SID state", out.strip()[-120:])


def inject_host(marker: str, dst: str, segs: list[str] | None,
                inner_dst: str, port: int, src: str | None = None,
                exts: str | None = None) -> tuple[int, str]:
    args = ["-i", "h4j0u", "-D", ERX_MAC,
            "-d", dst, "-s", src or MACVLAN_ADDR,
            "-u", inner_dst, "-p", str(port), "-M", marker]
    if segs:
        args += ["-r", ",".join(segs), "-l", "0", "-t", "2001:db8:4000::21"]
    if exts:
        args += ["-x", exts]
    r = subprocess.run(
        ["sudo", "-n", "ip", "netns", "exec", "h4j0",
         str(mod.HOST_TOOLS / "sr6inject")] + args,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=30)
    mod.log(f"INJECT rc={r.returncode} {marker}: {r.stdout.strip()}")
    return r.returncode, r.stdout


def teardown_host() -> bool:
    if "h4j0" not in mod.host_out("ip netns list"):
        mod.record("teardown host no experiment namespace", True,
                   "h4j0 absent")
        return cleanup_host(verify=True)
    ok = True
    mod.host("pkill -f 'h4/host-tools' 2>/dev/null || true")
    mod.host("pkill -f 'ip netns exec h4j0 ping' 2>/dev/null || true")

    sid_routes = [f"{mod.JSID1}/128", f"{mod.JSIDX}/128", f"{mod.JSID3}/128"]
    svc_routes = [f"{mod.SVC1}/128", f"{mod.SVC2}/128", f"{mod.SVC1X}/128"]
    for spec in sid_routes + svc_routes:
        mod.host(f"ip -n h4j0 -6 route del {spec} proto 99 2>/dev/null || true")
    left = [s for s in sid_routes + svc_routes
            if mod.host_out(f"ip -n h4j0 -6 route show {s} proto 99").strip()]
    mod.record("teardown host SID/service routes removed", not left,
               ",".join(left) if left else "exact routes absent")
    if left:
        mod.record_status("teardown host", "RETAINED",
                          "protective boundary retained (routes present)")
        return False

    invocable = []
    for sid in (mod.JSID1, mod.JSIDX, mod.JSID3):
        out = mod.host_out(f"ip -n h4j0 -6 route get {sid} 2>&1")
        if "seg6local" in out or "End." in out:
            invocable.append(sid)
    mod.record("teardown host SIDs not invocable", not invocable,
               ",".join(invocable) if invocable else "no End/End.X route remains")

    for cmd in (
        f"ip -n h4j0 -6 route del {mod.SERVICE} proto 99",
        f"ip -n h4j0 -6 route del {mod.SERVICE} table 200 proto 99",
        f"ip -n h4j0 -6 route del {mod.SERVICE} table 201 proto 99",
        f"ip -n h4j0 -6 route del {mod.ERX_LOC}::/64 proto 99",
        f"ip -n h4j0 -6 route del {mod.SELFTEST}/128 proto 99",
    ):
        mod.host(f"{cmd} 2>/dev/null || true")
    leftover = mod.h4j0_routes_present()
    mod.record("teardown host remaining forwarding state removed", not leftover,
               "; ".join(leftover)[:200] if leftover else "no proto 99 route")
    if leftover:
        mod.record_status("teardown host", "RETAINED",
                          "protective boundary retained (remaining forwarding state)")
        return False

    for cmd in (
        "echo 0 > /proc/sys/net/ipv6/conf/all/forwarding",
        "echo 0 > /proc/sys/net/ipv6/conf/all/seg6_enabled",
        "echo 0 > /proc/sys/net/ipv6/conf/h4j0u/forwarding",
        "echo 0 > /proc/sys/net/ipv6/conf/h4j0u/seg6_enabled",
        "ip sr tunsrc set ::",
    ):
        mod.host(f"ip netns exec h4j0 sh -c '{cmd}'")
    restored = mod.host_out(
        "ip netns exec h4j0 cat /proc/sys/net/ipv6/conf/all/forwarding").strip()
    mod.record("teardown host settings restored under the boundary",
               restored == "0", f"all.forwarding={restored}")

    mod.host("ip -n h4j0 link del h4j0u 2>/dev/null || true")
    mod.record("teardown host experiment interfaces removed",
               "h4j0u" not in mod.host_out("ip -n h4j0 link show"),
               "macvlan removed before the namespace")
    parent = mod.host_out(f"ip -d link show {JAYNE_UL}")
    mod.expect("promiscuity 0" in parent,
               "teardown host macvlan parent promiscuity restored",
               parent.strip()[:160])

    if not (mod.WORK / "h4j0-boundary.rules").exists():
        mod.record("teardown host boundary set verified", True,
                   "no boundary was installed")
        gone = True
    else:
        saved_b = (mod.WORK / "h4j0-boundary.rules").read_text().strip()
        saved_i = (mod.WORK / "h4j0-inner.rules").read_text().strip()
        cur_b = mod.host_out(
            "ip netns exec h4j0 ip6tables -t mangle -S H4_BOUNDARY").strip()
        cur_i = mod.host_out(
            "ip netns exec h4j0 ip6tables -S H4_INNER").strip()
        if cur_b != saved_b or cur_i != saved_i:
            mod.record("teardown host boundary set verified", False,
                       "rule-set mismatch; boundary retained")
            mod.record_status("teardown host", "RETAINED",
                              "protective boundary retained (rule-set mismatch)")
            return False
        mod.record("teardown host boundary set verified", True,
                   "matches the saved exact rule set")
        mod.host("ip netns exec h4j0 ip6tables -t mangle -D PREROUTING "
                 "-j H4_BOUNDARY")
        mod.host("ip netns exec h4j0 ip6tables -t mangle -F H4_BOUNDARY")
        mod.host("ip netns exec h4j0 ip6tables -t mangle -X H4_BOUNDARY")
        mod.host("ip netns exec h4j0 ip6tables -D FORWARD -j H4_INNER")
        mod.host("ip netns exec h4j0 ip6tables -F H4_INNER")
        mod.host("ip netns exec h4j0 ip6tables -X H4_INNER")
        gone = (mod.host("ip netns exec h4j0 ip6tables -t mangle -S "
                         "H4_BOUNDARY").returncode != 0
                and mod.host("ip netns exec h4j0 ip6tables -S H4_INNER"
                             ).returncode != 0)
    mod.record("teardown host boundary removed after forwarding exposure",
               gone, "exact chains and jumps absent")

    exposed = mod.h4j0_routes_present()
    mod.record("teardown host no experimental forwarding exposure",
               not exposed, "; ".join(exposed)[:200] if exposed else "none")

    now = initial_ns_snapshot()
    for key in ("all_forwarding", "default_forwarding", "all_accept_ra",
                "default_accept_ra", "default_routes", "hostfwd",
                "firewall6", "vxlan", "vxlan_addr", "vxlan_promisc"):
        mod.expect(now[key] == mod.HOST_INVARIANTS.get(key),
                   f"teardown production invariant unchanged: {key}",
                   (now[key] or "empty")[:120])
    ok = ok and not left and not leftover and not exposed and gone
    ok = cleanup_host(verify=True) and ok
    return ok


# Bind the physical implementations into the driver's globals.
mod.HARNESS = REMOTE_HARNESS
mod.guest = guest
mod.guest_start = guest_start
mod.guest_bg = guest_bg
mod.guest_cat = guest_cat
mod.guest_sniff = guest_sniff
mod.guest_cap = guest_cap
mod.guest_wait_port = guest_wait_port
mod.guest_counter = guest_counter
mod.guest_recv_bg = guest_recv_bg
mod.guest_recv_out = guest_recv_out
mod.guest_env = guest_env
mod.stop_guest = stop_guest
mod.cleanup_guest = cleanup_guest
mod.cleanup = cleanup_all
mod.setup_guest = setup_guest
mod.setup_host = setup_host
mod.cleanup_host = cleanup_host
mod.teardown_host = teardown_host
mod.initial_ns_snapshot = initial_ns_snapshot
mod.test_a = test_a_physical
mod.inject_host = inject_host


# ---------------------------------------------------------------------------
# Preflight and guarded execution.
# ---------------------------------------------------------------------------

def preflight() -> int:
    if not ERX_HOST:
        print("H4_PREFLIGHT_FAIL missing H4_ERX_HOST")
        return 2
    try:
        WORK.mkdir(parents=True, exist_ok=True)
        open_session()
        state = physical_resource_state()
        rc, out = guest("uname -a; cat /etc/version; cat /proc/sys/kernel/tainted")
        print("H4_PREFLIGHT_IDENTITY " + out.strip().replace("\n", " | ")[-600:])
        rc, module_out = guest("grep -q '^srv6_core ' /proc/modules && "
                               "echo MODULE_PRESENT || echo MODULE_ABSENT")
        module_ok = line_token("MODULE_ABSENT", module_out)
        print("H4_PREFLIGHT_MODULE " + ("ABSENT" if module_ok else "PRESENT"))
        rc, ns_out = guest("ip netns list | grep -q '^h4' && "
                           "echo NS_PRESENT || echo NS_ABSENT")
        ns_ok = line_token("NS_ABSENT", ns_out)
        print("H4_PREFLIGHT_H4_NS " + ("ABSENT" if ns_ok else "PRESENT"))
        local_ns = mod.host_out("ip netns list")
        local_ok = re.search(r"(?m)^h4", local_ns) is None
        print("H4_PREFLIGHT_LOCAL_NS " + ("ABSENT" if local_ok else "PRESENT"))
        rc, stage_out = guest("test -e /tmp/h4 && echo STALE || echo CLEAN")
        stage_ok = line_token("CLEAN", stage_out)
        print("H4_PREFLIGHT_STAGE " + ("CLEAN" if stage_ok else "STALE"))
        rc, util_out = guest(
            "sha256sum /sbin/ip /bin/ping6 /sbin/ip6tables /bin/busybox")
        util_missing = [path for path, sha in FIRMWARE_UTILS.items()
                        if not re.search(
                            rf"(?m)^{re.escape(sha)}\s+{re.escape(path)}$",
                            util_out)]
        util_ok = rc == 0 and not util_missing
        print("H4_PREFLIGHT_TARGET_UTILS "
              + ("PASS" if util_ok else "FAIL " + ",".join(util_missing)))
        print("H4_PREFLIGHT_RESOURCE " + json.dumps(state, sort_keys=True))
        ok = (state is not None and module_ok and ns_ok and local_ok
              and stage_ok and util_ok)
        print("H4_PREFLIGHT_PASS" if ok else "H4_PREFLIGHT_FAIL")
        return 0 if ok else 1
    except Exception as exc:  # noqa: BLE001
        print(f"H4_PREFLIGHT_FAIL {exc}")
        return 1
    finally:
        stop_guest()


def refuse_existing_state() -> None:
    """Refuse to stage over retained recovery state.

    A failed teardown intentionally leaves /tmp/h4 and the protective state
    in place.  A new execution must not silently overwrite or later remove
    that recovery tooling; the operator recovers first.
    """
    rc, out = guest(
        "test -e /tmp/h4 && echo STAGE_PRESENT || echo STAGE_ABSENT; "
        "grep -q '^srv6_core ' /proc/modules && echo MODULE_PRESENT "
        "|| echo MODULE_ABSENT; "
        "ip netns list | grep -q '^h4' && echo NS_PRESENT || echo NS_ABSENT")
    if rc is None:
        raise RuntimeError(
            "existing-state check failed: no guest response; refusing to "
            "stage over possible retained recovery tooling")
    absent = all(line_token(token, out) for token in (
        "STAGE_ABSENT", "MODULE_ABSENT", "NS_ABSENT"))
    if not absent:
        present = [name for token, name in (
            ("STAGE_PRESENT", "staging /tmp/h4"),
            ("MODULE_PRESENT", "loaded srv6_core"),
            ("NS_PRESENT", "experiment namespace"),
        ) if line_token(token, out)]
        detail = (", ".join(present) if present
                  else "unreadable existing-state response")
        raise RuntimeError(
            "existing H4 state refused (" + detail + "); "
            "recover with the retained /tmp/h4/h4-legacy.sh and the evidence "
            "before a new execution")


def execute(args) -> int:
    global PRE_CAPTURE_TAKEN
    missing = [key for key in REQUIRED_ENV if not os.environ.get(key)]
    if missing:
        print("H4_PHYSICAL_REFUSED missing " + ",".join(missing))
        return 2
    mod.MANDATORY_INJECT = args.inject_mandatory
    mod.RESOURCE_INJECT = args.inject_resource
    WORK.mkdir(parents=True, exist_ok=True)
    mod.PRESERVE = args.preserve
    mod.LOG_FILE = open(mod.LOG, "wb")
    mod.HOST_INVARIANTS.update(initial_ns_snapshot())
    mod.log("H4_PHYSICAL_START candidate=" + CANDIDATE_SHA)
    mod.log("H4_PHYSICAL_TRANSPORT existing lab VXLAN; macvlan private")
    aborted = False
    began = False
    PRE_CAPTURE_TAKEN = False
    try:
        open_session()
        refuse_existing_state()
        began = True
        physical_resource_gate("starting")
        headroom_gate("pre-staging", STAGING_ESTIMATE_KB)
        setup_host()
        staged_kb = stage_guest()
        physical_resource_gate("pre-mutation")
        headroom_gate("pre-insertion", staged_kb)
        PRE_CAPTURE_TAKEN = capture_erx("pre")
        insert_module()
        setup_guest()
        for name, fn in (("A", test_a_physical), ("B", mod.test_b),
                         ("C", mod.test_c), ("D", mod.test_d),
                         ("E", mod.test_e), ("F", mod.test_f),
                         ("G", mod.test_g)):
            mod.checkpoint_run(name, fn,
                               mod.MANDATORY_INJECT
                               if mod.MANDATORY_INJECT == name else "")
    except Exception as exc:  # noqa: BLE001
        aborted = True
        mod.ABORTED = True
        mod.log(f"H4_ABORTED: {exc}")
        mod.record("aborted", False, str(exc))
    finally:
        if began:
            try:
                mod.cleanup()
            except Exception as exc:  # noqa: BLE001
                mod.log(f"H4_CLEANUP_ABORTED: {exc}")
                mod.record("teardown", False, str(exc))
                aborted = True
        else:
            # Refused before mutation: do not run the automatic teardown,
            # because retained recovery tooling must not be removed.
            stop_guest()
    passed = sum(1 for r in mod.RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in mod.RESULTS if r["status"] == "FAIL")
    other = sum(1 for r in mod.RESULTS if r["status"] not in ("PASS", "FAIL"))
    rc = 0 if failed == 0 and not aborted else 1
    result_line = f"H4_PHYSICAL_RESULT pass={passed} fail={failed} other={other}"
    mod.log(result_line)
    mod.log(f"H4_PHYSICAL_EXIT rc={rc}")
    if mod.LOG_FILE:
        mod.LOG_FILE.write(b"\n" + result_line.encode() + b"\n")
        mod.LOG_FILE.write(f"H4_PHYSICAL_EXIT rc={rc}\n".encode())
        mod.LOG_FILE.flush()
        mod.LOG_FILE.close()
    summary = {
        "schema_version": "1.0",
        "phase": "H4-R3",
        "mode": "physical",
        "execution_head": args.execution_head,
        "candidate": CANDIDATE_SHA,
        "harness": HARNESS_SHA,
        "ping_wrapper": WRAPPER_SHA,
        "staging_measurement": STAGING_MEASUREMENT,
        "aborted": aborted,
        "inject_mandatory": mod.MANDATORY_INJECT,
        "inject_resource": mod.RESOURCE_INJECT,
        "results": mod.RESULTS,
        "pass": passed,
        "fail": failed,
        "other": other,
        "initial_invariants": mod.HOST_INVARIANTS,
    }
    mod.SUMMARY.write_text(json.dumps(summary, indent=2) + "\n")
    if args.summary_out:
        Path(args.summary_out).write_text(mod.SUMMARY.read_text())
    return rc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true",
                        help="read-only identity/resource/state check")
    parser.add_argument("--execute", action="store_true",
                        help="execute only with H4_PHYSICAL_AUTHORIZED=1")
    parser.add_argument("--execution-head", default="")
    parser.add_argument("--summary-out", default="")
    parser.add_argument("--inject-mandatory", default="")
    parser.add_argument("--inject-resource", default="")
    parser.add_argument("--preserve", action="store_true")
    args = parser.parse_args()
    if args.preserve:
        print("H4_PHYSICAL_REFUSED: --preserve is not permitted on the "
              "production path; the fail-closed teardown must run")
        return 2
    if args.execution_head and not re.fullmatch(r"[0-9a-f]{40}",
                                                args.execution_head):
        print("H4_PHYSICAL_REFUSED: --execution-head must be a 40-hex commit")
        return 2
    if args.summary_out and REPO in Path(args.summary_out).resolve().parents:
        print("H4_PHYSICAL_REFUSED: --summary-out must stay outside the "
              "repository (private evidence)")
        return 2
    if args.preflight:
        return preflight()
    if not args.execute:
        print("H4_PHYSICAL_REFUSED: pass --preflight or --execute; "
              "no physical retry is authorized by H4-R3")
        return 2
    if os.environ.get("H4_PHYSICAL_AUTHORIZED") != "1":
        print("H4_PHYSICAL_REFUSED: owner authorization guard is not set")
        return 2
    return execute(args)


if __name__ == "__main__":
    sys.exit(main())
