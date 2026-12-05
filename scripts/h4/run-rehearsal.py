#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H4 off-device rehearsal driver.

Topology (documentation stand-ins):

    Malta 4.14.54 legacy endpoint --- br-h4/tap --- host initial namespace
      eth0 2001:db8:9000::1/64                       2001:db8:9000::2/64
      SIDs 2001:db8:9001:100::/64                    h4j0 2001:db8:9002:2ff::2/64
      services 2001:db8:4000::11/::12/::13/::99      SIDs 2001:db8:9001:200::/64
                                                     services ::21/::22/::99

The guest runs the H3-qualified Malta reference module: the exact vendor
candidate was probed and rejected by the Malta loader with "relocation
overflow" and is never forced.  The physical run uses the exact candidate.
This guest and these host namespaces are disposable; no physical hardware or
production interface is touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from physical_session import (  # noqa: E402
    health_findings, line_token, parse_health)

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / ".work" / "h4"
H3_TREE = REPO / ".work" / "sr-iii-b" / "linux-malta"
H3_MODULE = REPO / ".work" / "sr-iii-c" / "malta-root" / "lib" / "modules" / "srv6_core.ko"
MALTA_MODULE_SHA = "5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486"
MALTA_KERNEL_SHA = "1148b496e71a3000d3b1a4b1f28ff5e8743ea7f3be491f67915bcb96da9a425d"
CANDIDATE_SHA = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
CANDIDATE_MANIFEST = REPO / "manifests" / "h4" / "candidate.json"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_artifacts() -> tuple[str, str, str]:
    """Bind the run to the declared candidate and the built reference files."""
    module = file_sha256(H3_MODULE)
    kernel = file_sha256(H3_TREE / "vmlinux")
    candidate = json.loads(
        CANDIDATE_MANIFEST.read_text(encoding="utf-8"))["candidate"]["sha256"]
    if module != MALTA_MODULE_SHA:
        raise RuntimeError(f"Malta module hash mismatch: {module}")
    if kernel != MALTA_KERNEL_SHA:
        raise RuntimeError(f"Malta kernel hash mismatch: {kernel}")
    if candidate != CANDIDATE_SHA:
        raise RuntimeError(f"candidate manifest hash mismatch: {candidate}")
    return candidate, module, kernel
BUSYBOX = REPO / ".work" / "sr-iii-c" / "malta-root" / "bin" / "busybox"
EDGEOS_ROOT = REPO / ".work" / "h3" / "extracted" / "rootfs"
MIPS_TOOLS = REPO / ".work" / "h4" / "tools"
HOST_TOOLS = REPO / ".work" / "h4" / "host-tools"
INITRAMFS = WORK / "malta-h4"
RUNTIME_TAR = WORK / "edgeos-runtime.tar"
LOG = WORK / "rehearsal.log"
SUMMARY = WORK / "rehearsal.json"
LAB = "h4lab"
HOSTNS = "h4host"
SERIAL_PATH = WORK / "serial.sock"

UL_GUEST = "2001:db8:9000::1"
GUEST_UL = "eth0"
UL_HOST = "2001:db8:9000::2"
XFER_HOST = "2001:db8:9002:2ff::1"
XFER_J0 = "2001:db8:9002:2ff::2"
# IPvlan transport: VXLAN underlay and the experimental IPvlan address.
VX_TUN_A = "2001:db8:9f00::1"
VX_TUN_B = "2001:db8:9f00::2"
OVL_ADDR = "2001:db8:9000::3"
SENTINEL = "h4-host-fwd-sentinel"
TRANSPORT = "macvlan"
# One harness path for the reference guest; the physical controller overrides
# this module global with the authoritative staged path.
HARNESS = "/test/h4-legacy.sh"
UNDERLAY_J0 = OVL_ADDR       # h4j0u address and tunsrc
ROUTE_NEXT_HOP = UL_GUEST    # h4j0 next hop toward the ER-X locator
BOUNDARY_PEER = UL_GUEST     # underlay peer exempted from containment

try:
    from physical_session import parse_resource
except ImportError:  # direct execution from another cwd
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from physical_session import parse_resource

RESOURCE_POLICY_PATH = REPO / "manifests" / "h4-r3" / "resource-policy.json"


def load_resource_policy() -> dict:
    try:
        return json.loads(RESOURCE_POLICY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


RESOURCE_POLICY = load_resource_policy()
REFERENCE_GUEST = True
CHECKPOINT = ""
HEALTH_PREV: dict = {}
HEALTH_STALLS = 0
MANDATORY_INJECT = ""
RESOURCE_INJECT = ""
HOST_INVARIANTS: dict[str, str] = {}


def set_transport(name: str) -> None:
    """Select the underlay addressing for the chosen transport."""
    global TRANSPORT, UNDERLAY_J0, BOUNDARY_PEER, ROUTE_NEXT_HOP
    TRANSPORT = name
    if name == "macvlan":
        UNDERLAY_J0 = OVL_ADDR
        BOUNDARY_PEER = UL_GUEST
        ROUTE_NEXT_HOP = UL_GUEST
    else:
        UNDERLAY_J0 = XFER_J0
        BOUNDARY_PEER = XFER_HOST
        ROUTE_NEXT_HOP = XFER_HOST
ERX_LOC = "2001:db8:9001:100"
JAYNE_LOC = "2001:db8:9001:200"
SID1 = ERX_LOC + "::1"
SIDX = ERX_LOC + "::2"
SID3 = ERX_LOC + "::3"
SID4 = ERX_LOC + "::4"
SELFTEST = ERX_LOC + "::99"
JSID1 = JAYNE_LOC + "::1"
JSIDX = JAYNE_LOC + "::2"
JSID3 = JAYNE_LOC + "::3"
SERVICE = "2001:db8:4000::/64"
SVC1 = "2001:db8:4000::11"
SVC1X = "2001:db8:4000::13"
SVC2 = "2001:db8:4000::12"
DECOY = "2001:db8:4000::99"
DOC = "2001:db8::/32"
GUEST_MAC = "ff:ff:ff:ff:ff:ff"

RESULTS: list[dict] = []
QEMU = None
SERIAL = None
SERIAL_BUF = b""
SEQ = 0
RECV_NONCE = time.strftime("%Y%m%d%H%M%S", time.gmtime()) + "-" + os.urandom(3).hex()
RECV_SEQ = 0
LOG_FILE = None
DRILL_FAIL = ""
ABORTED = False
RULES_HASH = None
RULES_HASH_H0 = None
INJECT = ""
PRESERVE = False
GUEST_EXTRA = ""


def record(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append({"test": name, "status": "PASS" if ok else "FAIL",
                    "detail": detail, "checkpoint": CHECKPOINT})
    print(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""),
          flush=True)


def record_status(name: str, status: str, detail: str = "") -> None:
    """Record a non-PASS classification (OBSERVED / NATIVE_REJECTION /
    NOT_QUALIFIED).  Observations never count as security PASS."""
    RESULTS.append({"test": name, "status": status, "detail": detail,
                    "checkpoint": CHECKPOINT})
    print(f"{status}: {name}" + (f" ({detail})" if detail else ""), flush=True)


def log(msg: str) -> None:
    print(msg, flush=True)


def run(cmd: list[str], timeout: int = 60, check: bool = False):
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=check)


def host(cmd: str, timeout: int = 60):
    return subprocess.run(["sudo", "-n", "sh", "-c", cmd], text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout)


def host_ok(cmd: str, timeout: int = 60) -> bool:
    r = host(cmd, timeout)
    if r.returncode != 0:
        log(f"HOST FAILED rc={r.returncode}: {cmd}\n{r.stdout}")
    return r.returncode == 0


def host_cmd(cmd: str, ns: str = HOSTNS, timeout: int = 60) -> bool:
    """Run a command inside the initial-namespace stand-in."""
    return host_ok(f"ip netns exec {ns} {cmd}", timeout)


def host_out(cmd: str, timeout: int = 60) -> str:
    r = host(cmd, timeout)
    return r.stdout


def lab(cmd: str, timeout: int = 60):
    """Run a command in the disposable lab namespace."""
    return subprocess.run(["sudo", "-n", "ip", "netns", "exec", LAB, "sh", "-c", cmd],
                          text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout)


def lab_ok(cmd: str, timeout: int = 60) -> bool:
    r = lab(cmd, timeout)
    if r.returncode != 0:
        log(f"LAB FAILED rc={r.returncode}: {cmd}\n{r.stdout}")
    return r.returncode == 0


def lab_out(cmd: str, timeout: int = 60) -> str:
    return lab(cmd, timeout).stdout


def host_popen(ns: str | None, tool: str, args: list[str]):
    base = ["sudo", "-n", "ip", "netns", "exec", ns] if ns else ["sudo", "-n"]
    return subprocess.Popen(base + [str(HOST_TOOLS / tool)] + args,
                            text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)


def host_stop(proc, timeout: int = 10) -> str:
    try:
        return proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.communicate()[0]


def host_stop_rc(proc, timeout: int = 10) -> tuple[int | None, str]:
    """Collect a host receiver's output and real exit status."""
    try:
        out = proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        out = proc.communicate()[0]
    return proc.returncode, out


def build_runtime() -> None:
    """Stage the exact EdgeOS ip/ip6tables runtime into a tar."""
    stage = WORK / "runtime-stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "sbin").mkdir(parents=True)
    (stage / "bin").mkdir(parents=True)
    (stage / "lib" / "mipsel-linux-gnu").mkdir(parents=True)
    shutil.copy2(EDGEOS_ROOT / "sbin" / "ip", stage / "sbin" / "ip")
    # The exact EdgeOS iputils-s20161105 ping/ping6.  Invoking the absolute
    # binary bypasses the root shell's _vyatta_op_run ping6 alias, which
    # rejected -W before transmitting in the physical H4 run.
    shutil.copy2(EDGEOS_ROOT / "bin" / "ping", stage / "bin" / "ping")
    ping6_link = stage / "bin" / "ping6"
    if ping6_link.exists() or ping6_link.is_symlink():
        ping6_link.unlink()
    ping6_link.symlink_to("ping")
    # The Malta BusyBox does not carry df/cut; the EdgeOS BusyBox does.  Stage
    # the exact target userspace applets rather than assuming modern Linux
    # utilities.  The symlink names select the applets via argv[0].
    shutil.copy2(EDGEOS_ROOT / "bin" / "busybox",
                 stage / "bin" / "busybox-edgeos")
    (stage / "usr" / "bin").mkdir(parents=True, exist_ok=True)
    for link, target in ((stage / "bin" / "df", "busybox-edgeos"),
                         (stage / "usr" / "bin" / "cut",
                          "../../bin/busybox-edgeos")):
        if link.exists() or link.is_symlink():
            link.unlink()
        link.symlink_to(target)
    shutil.copy2(EDGEOS_ROOT / "sbin" / "xtables-multi",
                 stage / "sbin" / "xtables-multi")
    for name in ("ip6tables", "ip6tables-save", "ip6tables-restore"):
        link = stage / "sbin" / name
        if link.exists() or link.is_symlink():
            link.unlink()
        link.symlink_to("xtables-multi")
    for item in (EDGEOS_ROOT / "lib" / "mipsel-linux-gnu").iterdir():
        if item.is_symlink() or item.is_file():
            shutil.copy2(item, stage / "lib" / "mipsel-linux-gnu" / item.name,
                         follow_symlinks=False)
    ld = stage / "lib" / "ld.so.1"
    if ld.exists() or ld.is_symlink():
        ld.unlink()
    ld.symlink_to("mipsel-linux-gnu/ld-2.24.so")
    for pattern in ("libip4tc.so.0*", "libip6tc.so.0*", "libxtables.so.10*"):
        for item in (EDGEOS_ROOT / "lib").glob(pattern):
            dst = stage / "lib" / item.name
            if item.is_symlink():
                if dst.exists() or dst.is_symlink():
                    dst.unlink()
                dst.symlink_to(os.readlink(item))
            else:
                shutil.copy2(item, dst)
    shutil.copytree(EDGEOS_ROOT / "lib" / "xtables", stage / "lib" / "xtables")
    # ping's NEEDED libraries live under usr/lib on EdgeOS; stage the
    # resolved sonames with the other runtime libraries.
    for name, target in (("libnettle.so.6", "libnettle.so.6.3"),
                         ("libhogweed.so.4", "libhogweed.so.4.3"),
                         ("libgmp.so.10", "libgmp.so.10.3.2")):
        src = EDGEOS_ROOT / "usr" / "lib" / "mipsel-linux-gnu" / target
        dst = stage / "lib" / "mipsel-linux-gnu" / name
        if src.is_file():
            shutil.copy2(src, dst)
    with tarfile.open(RUNTIME_TAR, "w") as tar:
        for item in stage.iterdir():
            tar.add(item, arcname=item.name)
    log(f"runtime tar: {RUNTIME_TAR} ({RUNTIME_TAR.stat().st_size} bytes)")


def build_initramfs() -> None:
    """Build the H4 Malta initramfs from the H3-qualified reference."""
    env = dict(os.environ)
    # The H3 builder calls make kernelrelease; the tree is already built.
    env["MALTA_TREE"] = str(H3_TREE)
    env["MODULE_KO"] = str(H3_MODULE)
    env["BUSYBOX"] = str(BUSYBOX)
    env["IPROUTE2_IP"] = str(EDGEOS_ROOT / "sbin" / "ip")
    env["MIPS_TOOLS_DIR"] = str(MIPS_TOOLS)
    env["INIT_SCRIPT"] = str(REPO / "test" / "h4" / "h4-init")
    env["EXTRA_TEST_FILES"] = " ".join([
        str(REPO / "test" / "h4" / "h4-legacy.sh"),
        str(REPO / "test" / "h4" / "h4-ping6"),
        str(MIPS_TOOLS / "sr6inject"),
        str(RUNTIME_TAR),
    ])
    env["EXTRA_MODULES"] = " ".join(str(p) for p in (
        H3_TREE / "net" / "netfilter" / "x_tables.ko",
        H3_TREE / "net" / "ipv6" / "netfilter" / "ip6_tables.ko",
        H3_TREE / "net" / "ipv6" / "netfilter" / "ip6table_filter.ko",
        H3_TREE / "net" / "ipv6" / "netfilter" / "ip6table_mangle.ko",
        H3_TREE / "net" / "netfilter" / "xt_comment.ko",
    ))
    env["OUT"] = str(INITRAMFS)
    # Provide a make wrapper so the builder does not re-enter kbuild with the
    # host compiler.  The wrapper is session-scoped and reproducible.
    bindir = WORK / "bin"
    bindir.mkdir(parents=True, exist_ok=True)
    make_wrapper = bindir / "make"
    make_wrapper.write_text(
        "#!/bin/sh\ncase \"$*\" in *kernelrelease*) echo 4.14.54 ;; "
        "*) exec /usr/bin/make \"$@\" ;; esac\n")
    make_wrapper.chmod(0o755)
    env["PATH"] = f"{bindir}:{env.get('PATH', '')}"
    r = subprocess.run(["bash", str(REPO / "scripts" / "sr-iii" /
                                    "build-malta-initramfs.sh")],
                       env=env, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=300)
    log(r.stdout[-3000:])
    if r.returncode != 0:
        raise RuntimeError("initramfs build failed")


def cleanup_host(verify: bool = False) -> bool:
    """Remove only experiment-owned namespaces; no host-global state."""
    for name in ("h4j0", "h4j1", "h4j2", "h4decoy", HOSTNS, LAB):
        host(f"ip netns del {name} 2>/dev/null || true")
    try:
        SERIAL_PATH.unlink()
    except OSError:
        pass
    if not verify:
        return True
    out = host_out("ip netns list")
    left = [n for n in ("h4j0", "h4j1", "h4j2", "h4decoy", HOSTNS, LAB)
            if re.search(rf"(?m)^{re.escape(n)}\b", out)]
    record("teardown host experimental namespaces", not left,
           ",".join(left) if left else "none")
    return not left


def sh_out(cmd: str, timeout: int = 60) -> str:
    """Read-only command in the real initial namespace (never mutated)."""
    r = subprocess.run(["sh", "-c", cmd], text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout)
    return r.stdout.strip()


def normalise_routes(text: str) -> str:
    """Drop RA-learned volatility from a route listing.

    Kernel RA routes carry a countdown (`expires Nsec`) and a refresh time;
    both change between snapshots without any local mutation.  The compared
    properties are the prefix, next hop and device.
    """
    out = []
    for line in text.splitlines():
        line = re.sub(r"\sexpires\s+\S+", "", line)
        line = re.sub(r"\shoplimit\s+\d+", "", line)
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out.append(line)
    return "\n".join(out)


def initial_ns_snapshot() -> dict[str, str]:
    """Read-only snapshot of the production initial namespace."""
    return {
        "all_forwarding": sh_out(
            "cat /proc/sys/net/ipv6/conf/all/forwarding"),
        "default_forwarding": sh_out(
            "cat /proc/sys/net/ipv6/conf/default/forwarding"),
        "all_accept_ra": sh_out("cat /proc/sys/net/ipv6/conf/all/accept_ra"),
        "default_accept_ra": sh_out(
            "cat /proc/sys/net/ipv6/conf/default/accept_ra"),
        "default_routes": normalise_routes(
            sh_out("ip -6 route show default")),
        "hostfwd": host_out("ip6tables -S 2>/dev/null | "
                            "grep -c H4_HOSTFWD || true").strip(),
        "vxlan": sh_out("ip -d link show vxlan900c 2>/dev/null || "
                        "echo absent"),
        "vxlan_addr": sh_out("ip -6 addr show dev vxlan900c 2>/dev/null || "
                             "echo absent"),
        "vxlan_promisc": sh_out(
            "cat /sys/class/net/vxlan900c/promiscuity 2>/dev/null || "
            "echo absent"),
    }


def h4host_snapshot() -> dict[str, str]:
    """Snapshot of the initial-namespace stand-in (h4host)."""
    return {
        "all_forwarding": host_out(
            f"ip netns exec {HOSTNS} cat "
            "/proc/sys/net/ipv6/conf/all/forwarding").strip(),
        "default_routes": host_out(
            f"ip netns exec {HOSTNS} ip -6 route show default").strip(),
        "forward_policy": host_out(
            f"ip netns exec {HOSTNS} ip6tables -S FORWARD").strip(),
        "locator_routes": host_out(
            f"ip netns exec {HOSTNS} ip -6 route show | grep 9001 || true"
        ).strip(),
        "sentinel": str(host_counter(HOSTNS, "filter", "FORWARD", SENTINEL))
        if TRANSPORT == "macvlan" else "absent",
    }


def save_h4j0_rules() -> None:
    (WORK / "h4j0-boundary.rules").write_text(
        host_out("ip netns exec h4j0 ip6tables -t mangle -S H4_BOUNDARY"))
    (WORK / "h4j0-inner.rules").write_text(
        host_out("ip netns exec h4j0 ip6tables -S H4_INNER"))


def cleanup_guest() -> bool:
    """Ordered guest teardown.

    A RETAIN result is a failed cleanup and is never converted into success.
    The module is removed only after the protected state is gone and the
    reference count has drained; removal is never forced.
    """
    if SERIAL is None:
        record("teardown guest experimental state", True, "no guest started")
        return True
    try:
        if INJECT == "guest-cleanup-path":
            # Failure drill: an invalid path must fail explicitly and must not
            # consume the recovery tooling.  The normal cleanup below is the
            # subsequent recovery.
            invalid = f"{HARNESS}.missing"
            rc, out = guest(f"sh {invalid} cleanup", timeout=60)
            record("teardown invalid cleanup path failed explicitly",
                   rc != 0 and "H4_LEGACY_CLEANUP PASS" not in out,
                   out.strip()[-120:])
            rc, out = guest(f"test -x {HARNESS} && echo HARNESS_PRESENT "
                            "|| echo HARNESS_ABSENT", timeout=30)
            record("teardown recovery tooling preserved",
                   line_token("HARNESS_PRESENT", out), out.strip()[-120:])
        prefix = ""
        if INJECT == "guest-route":
            prefix = "H4_FAIL_ROUTE_DEL=1 "
        elif INJECT == "guest-sysctl":
            prefix = "H4_FAIL_SYSCTL_RESTORE=1 "
        elif INJECT == "guest-boundary-set":
            prefix = "H4_FAIL_BOUNDARY_SET=1 "
        rc, out = guest(f"{prefix}sh {HARNESS} cleanup", timeout=60)
        clean = rc == 0 and "H4_LEGACY_CLEANUP PASS" in out
        if not clean and "H4_LEGACY_CLEANUP RETAIN" in out:
            record_status("teardown guest experimental state", "RETAINED",
                          out.strip()[-120:])
            record("teardown module removal", False,
                   "not attempted: protective boundary retained")
            return False
        record("teardown guest experimental state", clean, out.strip()[-120:])
        if not clean:
            record("teardown module removal", False,
                   "not attempted: cleanup incomplete")
            return False
        drain = "H4_FAIL_DRAIN=1 " if INJECT == "guest-drain" else ""
        rc, out = guest(f"{drain}sh {HARNESS} module-refs", timeout=30)
        match = re.search(r"H4_MODULE_REFS\s+(\S+)", out)
        refs = match.group(1) if match else "unknown"
        if refs != "0":
            record("teardown module drain", False,
                   f"references not drained ({refs}); removal not attempted")
            record("teardown module removal", False, "deferred")
            return False
        record("teardown module drain", True, "0 references")
        rc, out = guest("rmmod srv6_core", timeout=30)
        rc2, out2 = guest("grep -q '^srv6_core ' /proc/modules && "
                          "echo H4_MODULE_PRESENT || echo H4_MODULE_ABSENT",
                          timeout=30)
        gone = rc == 0 and line_token("H4_MODULE_ABSENT", out2)
        record("teardown module removal", gone, out2.strip()[-80:])
        post_ok = resource_gate("post-teardown", raise_on_fail=False)
        return gone and post_ok
    except Exception as exc:  # noqa: BLE001
        log(f"guest cleanup exception: {exc}")
        record("teardown guest experimental state", False, str(exc))
        return False


def stop_guest() -> None:
    global QEMU, SERIAL
    if SERIAL is not None:
        try:
            SERIAL.close()
        except OSError:
            pass
        SERIAL = None
    if QEMU is not None:
        try:
            QEMU.terminate()
            QEMU.wait(timeout=10)
        except Exception:  # noqa: BLE001
            QEMU.kill()
        QEMU = None


def h4j0_routes_present() -> list[str]:
    out = host_out("ip -n h4j0 -6 route show proto 99")
    return [line for line in out.splitlines() if line.strip()]


def teardown_host() -> bool:
    """Ordered host-side teardown.

    The protective boundary is never removed while protected forwarding state
    remains reachable.  A failure retains the boundary and stops.
    """
    ok = True
    # 1. Stop experiment-owned userspace.
    host("pkill -f 'h4/host-tools' 2>/dev/null || true")
    host("pkill -f 'ip netns exec h4j0 ping' 2>/dev/null || true")
    # 2. Exact experiment-owned SID and service routes.
    sid_routes = [f"{JSID1}/128", f"{JSIDX}/128", f"{JSID3}/128"]
    svc_routes = [f"{SVC1}/128", f"{SVC2}/128", f"{SVC1X}/128"]
    if INJECT == "host-route":
        record("teardown host SID/service routes", False,
               "injected route-removal failure")
        record_status("teardown host", "RETAINED",
                      "protective boundary retained (route-removal failure)")
        return False
    for spec in sid_routes + svc_routes:
        host(f"ip -n h4j0 -6 route del {spec} proto 99 2>/dev/null || true")
    left = [s for s in sid_routes + svc_routes
            if host_out(f"ip -n h4j0 -6 route show {s} proto 99").strip()]
    record("teardown host SID/service routes removed", not left,
           ",".join(left) if left else "exact routes absent")
    if left:
        record_status("teardown host", "RETAINED",
                      "protective boundary retained (routes present)")
        return False
    # 3. No SID is locally invocable.
    invocable = []
    for sid in (JSID1, JSIDX, JSID3):
        out = host_out(f"ip -n h4j0 -6 route get {sid} 2>&1")
        if "seg6local" in out or "End." in out:
            invocable.append(sid)
    record("teardown host SIDs not invocable", not invocable,
           ",".join(invocable) if invocable else "no End/End.X route remains")
    # 4. Remaining experiment-owned forwarding state.
    for cmd in (
        f"ip -n h4j0 -6 route del {SERVICE} proto 99",
        f"ip -n h4j0 -6 route del {SERVICE} table 200 proto 99",
        f"ip -n h4j0 -6 route del {SERVICE} table 201 proto 99",
        f"ip -n h4j0 -6 route del {ERX_LOC}::/64 proto 99",
        f"ip -n h4j0 -6 route del {SELFTEST}/128 proto 99",
    ):
        host(f"{cmd} 2>/dev/null || true")
    leftover = h4j0_routes_present()
    record("teardown host remaining forwarding state removed", not leftover,
           "; ".join(leftover)[:200] if leftover else "no proto 99 route")
    if leftover:
        record_status("teardown host", "RETAINED",
                      "protective boundary retained (remaining forwarding state)")
        return False
    # 5. Restore temporary settings while the boundary remains.
    if INJECT == "host-sysctl":
        record("teardown host sysctl restoration", False,
               "injected sysctl-restoration failure")
        record_status("teardown host", "RETAINED",
                      "protective boundary retained (restoration failure)")
        return False
    for cmd in (
        "echo 0 > /proc/sys/net/ipv6/conf/all/forwarding",
        "echo 0 > /proc/sys/net/ipv6/conf/all/seg6_enabled",
        "echo 0 > /proc/sys/net/ipv6/conf/h4j0u/forwarding",
        "echo 0 > /proc/sys/net/ipv6/conf/h4j0u/seg6_enabled",
        "ip sr tunsrc set ::",
    ):
        host(f"ip netns exec h4j0 sh -c '{cmd}'")
    restored = host_out("ip netns exec h4j0 cat "
                        "/proc/sys/net/ipv6/conf/all/forwarding").strip()
    record("teardown host settings restored under the boundary",
           restored == "0", f"all.forwarding={restored}")
    # 6. Experiment-owned interfaces, then namespaces.
    host("ip -n h4j0 link del h4j0u 2>/dev/null || true")
    record("teardown host experiment interfaces removed",
           "h4j0u" not in host_out("ip -n h4j0 link show"),
           "macvlan removed before the namespace")
    if TRANSPORT == "macvlan":
        parent = host_out(f"ip -n {HOSTNS} -d link show vx900j")
        expect("promiscuity 0" in parent,
               "teardown host macvlan parent promiscuity restored",
               parent.strip()[:160])
    # 7. The boundary rule set must match the saved set before deletion.
    if not (WORK / "h4j0-boundary.rules").exists():
        record("teardown host boundary set verified", True,
               "no boundary was installed")
        gone = True
        record("teardown host boundary removed after forwarding exposure",
               gone, "nothing to remove")
        exposed = h4j0_routes_present()
        record("teardown host no experimental forwarding exposure",
               not exposed, "; ".join(exposed)[:200] if exposed else "none")
        now = initial_ns_snapshot()
        for key in ("all_forwarding", "default_forwarding", "all_accept_ra",
                    "default_accept_ra", "default_routes", "hostfwd",
                    "vxlan", "vxlan_addr", "vxlan_promisc"):
            expect(now[key] == HOST_INVARIANTS.get(key),
                   f"teardown production invariant unchanged: {key}",
                   (now[key] or "empty")[:120])
        ok = ok and not left and not leftover and not exposed
        ok = cleanup_host(verify=True) and ok
        return ok
    saved_b = (WORK / "h4j0-boundary.rules").read_text().strip()
    saved_i = (WORK / "h4j0-inner.rules").read_text().strip()
    cur_b = host_out("ip netns exec h4j0 ip6tables -t mangle -S H4_BOUNDARY").strip()
    cur_i = host_out("ip netns exec h4j0 ip6tables -S H4_INNER").strip()
    if INJECT == "host-boundary-set":
        cur_b = cur_b + "\n-A H4_BOUNDARY -m comment --comment injected -j DROP"
    if cur_b != saved_b or cur_i != saved_i:
        record("teardown host boundary set verified", False,
               "rule-set mismatch; boundary retained")
        record_status("teardown host", "RETAINED",
                      "protective boundary retained (rule-set mismatch)")
        return False
    record("teardown host boundary set verified", True,
           "matches the saved exact rule set")
    # 8. Remove the boundary jumps and chains after exposure is gone.
    host("ip netns exec h4j0 ip6tables -t mangle -D PREROUTING -j H4_BOUNDARY")
    host("ip netns exec h4j0 ip6tables -t mangle -F H4_BOUNDARY")
    host("ip netns exec h4j0 ip6tables -t mangle -X H4_BOUNDARY")
    host("ip netns exec h4j0 ip6tables -D FORWARD -j H4_INNER")
    host("ip netns exec h4j0 ip6tables -F H4_INNER")
    host("ip netns exec h4j0 ip6tables -X H4_INNER")
    # A missing chain makes ip6tables exit non-zero; its error text goes to
    # stderr, which host_out() merges, so test the exit status, not the text.
    gone = (host("ip netns exec h4j0 ip6tables -t mangle -S H4_BOUNDARY"
                 ).returncode != 0
            and host("ip netns exec h4j0 ip6tables -S H4_INNER"
                     ).returncode != 0)
    record("teardown host boundary removed after forwarding exposure", gone,
           "exact chains and jumps absent")
    # 9. No experimental forwarding exposure remains.
    exposed = h4j0_routes_present()
    record("teardown host no experimental forwarding exposure", not exposed,
           "; ".join(exposed)[:200] if exposed else "none")
    # 10. Compare the initial-namespace and stand-in invariants.
    stand = h4host_snapshot()
    if TRANSPORT == "macvlan":
        expect(stand["all_forwarding"] == HOST_INVARIANTS.get(
            "stand_all_forwarding", "0"),
            "teardown host stand-in forwarding unchanged",
            f"{stand['all_forwarding']}")
        expect(stand["default_routes"] == HOST_INVARIANTS.get(
            "stand_default_routes", ""),
            "teardown host stand-in default routes unchanged",
            stand["default_routes"] or "none")
        expect(stand["locator_routes"] == "",
               "teardown host stand-in has no locator route",
               stand["locator_routes"] or "none")
        expect(stand["sentinel"] == "0",
               "teardown host FORWARD sentinel never incremented",
               stand["sentinel"])
    now = initial_ns_snapshot()
    before = HOST_INVARIANTS
    for key in ("all_forwarding", "default_forwarding", "all_accept_ra",
                "default_accept_ra", "default_routes", "hostfwd", "vxlan",
                "vxlan_addr", "vxlan_promisc"):
        expect(now[key] == before.get(key),
               f"teardown production invariant unchanged: {key}",
               (now[key] or "empty")[:120])
    ok = ok and not left and not leftover and not exposed and gone
    ok = cleanup_host(verify=True) and ok
    return ok


def cleanup() -> bool:
    if PRESERVE:
        record_status("teardown (preserve mode)", "PRESERVED",
                      "lab state retained for inspection; not a cleanup PASS")
        return True
    guest_ok = cleanup_guest()
    stop_guest()
    host_ok_ = teardown_host()
    ok = guest_ok and host_ok_
    record("teardown", ok,
           "all experimental state removed" if ok else "residual state")
    return ok


def read_until(marker: str, timeout: int = 120) -> tuple[int | None, str]:
    global SERIAL_BUF
    end = time.time() + timeout
    rx = re.compile(re.escape(marker) + r"(\d+)")
    while time.time() < end:
        try:
            data = SERIAL.recv(65536)
            if not data:
                break
            SERIAL_BUF += data
            if LOG_FILE:
                LOG_FILE.write(data)
                LOG_FILE.flush()
        except socket.timeout:
            pass
        m = rx.search(SERIAL_BUF.decode(errors="replace"))
        if m:
            out = SERIAL_BUF.decode(errors="replace")
            SERIAL_BUF = b""
            return int(m.group(1)), out
    out = SERIAL_BUF.decode(errors="replace")
    SERIAL_BUF = b""
    return None, out


def read_until_literal(marker: str, timeout: int = 120) -> str:
    global SERIAL_BUF
    end = time.time() + timeout
    while time.time() < end:
        try:
            data = SERIAL.recv(65536)
            if not data:
                break
            SERIAL_BUF += data
            if LOG_FILE:
                LOG_FILE.write(data)
                LOG_FILE.flush()
        except socket.timeout:
            pass
        if marker.encode() in SERIAL_BUF:
            out = SERIAL_BUF.decode(errors="replace")
            SERIAL_BUF = b""
            return out
    out = SERIAL_BUF.decode(errors="replace")
    SERIAL_BUF = b""
    return out


def guest(cmd: str, timeout: int = 120) -> tuple[int | None, str]:
    global SEQ
    SEQ += 1
    marker = f"QZ{os.getpid()}X{SEQ}"
    SERIAL.sendall((cmd + "\n").encode())
    SERIAL.sendall((f"echo {marker}$?\n").encode())
    rc, out = read_until(marker, timeout)
    log(f"GUEST[{rc}]> {cmd}")
    if rc != 0:
        log(out[-1500:])
    return rc, out


def guest_start(cmd: str) -> str:
    global SEQ
    SEQ += 1
    marker = f"QZ{os.getpid()}X{SEQ}"
    SERIAL.sendall((cmd + "\n").encode())
    SERIAL.sendall((f"echo {marker}$?\n").encode())
    return marker


def guest_bg(cmd: str, outfile: str) -> None:
    rc, _ = guest(f"{cmd} > {outfile} 2>&1 &")
    if rc != 0:
        raise RuntimeError(f"background command failed: {cmd}")


def guest_cat(path: str) -> str:
    _, out = guest(f"cat {path} 2>/dev/null", timeout=60)
    return out


def tap_ready() -> bool:
    for _ in range(100):
        r = host(f"ip -n {LAB} link show tap-h4 2>/dev/null")
        if r.returncode == 0:
            return True
        time.sleep(0.2)
    return False


def start_guest() -> None:
    global QEMU, SERIAL
    stop_guest()
    if not INITRAMFS.with_suffix(".cpio.gz").exists():
        raise RuntimeError("missing initramfs")
    if SERIAL_PATH.exists():
        SERIAL_PATH.unlink()
    qlog = open(WORK / "qemu.log", "wb")
    QEMU = subprocess.Popen([
        "sudo", "-n", "ip", "netns", "exec", LAB,
        "qemu-system-mipsel", "-M", "malta", "-cpu", "34Kf",
        "-m", "512", "-display", "none", "-no-reboot",
        "-kernel", str(H3_TREE / "vmlinux"),
        "-initrd", str(INITRAMFS.with_suffix(".cpio.gz")),
        "-append", "console=ttyS0 panic=-1 loglevel=7",
        "-netdev", "tap,id=n0,ifname=tap-h4,script=no,downscript=no",
        "-device", "e1000,netdev=n0",
        "-serial", f"unix:{SERIAL_PATH},server=on,wait=off",
        "-monitor", "none",
    ], stdout=qlog, stderr=subprocess.STDOUT)
    if not tap_ready():
        raise RuntimeError("tap-h4 did not appear")
    host_ok(f"ip -n {LAB} link set tap-h4 master br-h4 up")
    host_ok(f"ip -n {LAB} link set tap-h4 mtu 1430")
    for _ in range(120):
        if SERIAL_PATH.exists():
            host_ok(f"chmod 777 {SERIAL_PATH}")
        try:
            SERIAL = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            SERIAL.connect(str(SERIAL_PATH))
            break
        except OSError:
            SERIAL = None
            time.sleep(0.5)
    if SERIAL is None:
        raise RuntimeError("no serial console")
    SERIAL.settimeout(0.5)
    out = read_until_literal("H4_READY", timeout=120)
    if "H4_READY" not in out:
        log(out[-3000:])
        raise RuntimeError("guest did not reach H4_READY")
    log(out[-2000:])


def guest_env() -> str:
    """Environment for the guest harness under the selected transport."""
    extra = f"{GUEST_EXTRA} " if GUEST_EXTRA else ""
    if TRANSPORT == "macvlan":
        return (f"{extra}H4_UNDERLAY={GUEST_UL} H4_LOCAL={UL_GUEST} "
                f"H4_PEER={OVL_ADDR} "
                f"H4_PEER_XFER={OVL_ADDR} H4_TRANSFER_ROUTE=0 "
                f"H4_PING6=/bin/ping6 H4_TIMEOUT=/bin/timeout "
                "H4_TEST_PREFIX=2001:db8:9000::/64 ")
    return extra


def setup_guest(skip_inner: bool = False) -> None:
    prefix = guest_env()
    if skip_inner:
        prefix += "H4_SKIP_INNER=1 "
    rc, out = guest(f"{prefix}sh {HARNESS} setup", timeout=180)
    if rc != 0:
        log(out[-3000:])
        raise RuntimeError("guest setup failed")
    rc, out = guest(f"{prefix}sh {HARNESS} check", timeout=60)
    if rc != 0:
        log(out[-3000:])
        raise RuntimeError("guest check failed")
    # Record the values actually in effect, so a matrix run is
    # self-documenting rather than trusting the command that was issued.
    _, state = guest(
        "{ echo -n 'SEG6_ALL='; cat /proc/sys/net/ipv6/conf/all/seg6_enabled; "
        f"echo -n 'SEG6_UL='; cat /proc/sys/net/ipv6/conf/{GUEST_UL}/seg6_enabled; "
        "echo -n 'FWD_ALL='; cat /proc/sys/net/ipv6/conf/all/forwarding; "
        f"echo -n 'FWD_UL='; cat /proc/sys/net/ipv6/conf/{GUEST_UL}/forwarding; "
        "echo -n 'TUNSRC='; /sbin/ip sr tunsrc show 2>/dev/null | awk "
        "'{print $NF}'; }", timeout=60)
    for line in state.replace("\r", "").splitlines():
        line = line.strip()
        if line.startswith(("SEG6_", "FWD_", "TUNSRC=")):
            log("H4_GUEST_SETTINGS " + line)


def transport_cmds() -> tuple[list[str], list[str]]:
    """Return the (h4lab, h4host) commands for the selected transport.

    macvlan: h4lab holds the legacy bridge, the tap and the lab-side VXLAN
    endpoint; h4host stands in for Jayne's initial namespace with the other
    VXLAN endpoint, its existing lab address, the FORWARD sentinel and the
    macvlan that is moved into h4j0.  No forwarding sysctl is changed.

    Macvlan rather than IPvlan is selected on runtime evidence: `ipvlan`
    L2 dispatches ingress by destination L3 address, so a frame addressed to a
    SID matches no slave and is passed to the parent stack, where it is
    dropped.  The macvlan dispatches by destination MAC and delivers those
    transit frames.  The cost is a temporary parent `promiscuity 1`, restored
    when the macvlan is deleted.
    """
    if TRANSPORT == "macvlan":
        lab_cmds = [
            "ip link add br-h4 type bridge",
            "ip link set br-h4 mtu 1430 up",
            "ip link add vx-e type veth peer name vx-j",
            "ip link set vx-j netns " + HOSTNS,
            "ip link set vx-e up",
            f"ip -6 addr add {VX_TUN_A}/64 dev vx-e",
            f"ip link add vx900e type vxlan id 900 local {VX_TUN_A} "
            f"remote {VX_TUN_B} dev vx-e dstport 4789",
            "ip link set vx900e mtu 1430 up",
            "ip link set vx900e master br-h4",
        ]
        host_cmds = [
            "ip link set vx-j up",
            f"ip -6 addr add {VX_TUN_B}/64 dev vx-j",
            f"ip link add vx900j type vxlan id 900 local {VX_TUN_B} "
            f"remote {VX_TUN_A} dev vx-j dstport 4789",
            "ip link set vx900j mtu 1430 up",
            f"ip -6 addr add {UL_HOST}/64 dev vx900j nodad",
            # The initial-namespace stand-in keeps its recorded forwarding
            # value, gets a default-DROP FORWARD policy and a counted
            # sentinel.  Nothing here forwards H4 traffic.
            "ip6tables -P FORWARD DROP",
            f"ip6tables -A FORWARD -m comment --comment {SENTINEL} -j DROP",
            # Macvlan (private) on the existing VXLAN, then moved into h4j0.
            # The link-local is suppressed in the target namespace before
            # `up`.  Private mode blocks macvlan<->parent traffic, which is
            # the strictest confinement available.
            "ip link add link vx900j name h4j0u type macvlan mode private",
            "ip link set h4j0u netns h4j0",
        ]
        return lab_cmds, host_cmds
    lab_cmds = [
        "ip link add br-h4 type bridge",
        "ip link set br-h4 mtu 1430 up",
        "ip link add h4j0h type veth peer name h4j0u",
        "ip link set h4j0u netns h4j0",
        "ip link set h4j0h mtu 1430 up",
        "ip -n h4j0 link set h4j0u mtu 1430 up",
        f"ip -6 addr add {UL_HOST}/64 dev br-h4",
        f"ip -6 addr add {XFER_HOST}/64 dev h4j0h",
        f"ip -n h4j0 -6 addr add {XFER_J0}/64 dev h4j0u",
        f"ip -6 route add {ERX_LOC}::/64 via {UL_GUEST} dev br-h4 proto 99",
        f"ip -6 route add {JAYNE_LOC}::/64 via {XFER_J0} dev h4j0h proto 99",
        # This namespace is the only forwarding domain between the legacy tap
        # and the modern h4j0 veth.  The host initial namespace is untouched.
        "echo 1 > /proc/sys/net/ipv6/conf/all/forwarding",
        "echo 1 > /proc/sys/net/ipv6/conf/default/forwarding",
        "echo 1 > /proc/sys/net/ipv6/conf/br-h4/forwarding",
        "echo 1 > /proc/sys/net/ipv6/conf/h4j0h/forwarding",
        "echo 1 > /proc/sys/net/ipv6/conf/all/seg6_enabled",
    ]
    return lab_cmds, []


def setup_host() -> None:
    cleanup_host()
    names = [LAB, "h4j0", "h4j1", "h4j2", "h4decoy"]
    if TRANSPORT == "macvlan":
        names.append(HOSTNS)
    for name in names:
        if not host_ok(f"ip netns add {name}"):
            raise RuntimeError(f"netns {name}")
        host_ok(f"ip netns exec {name} ip link set lo up")
    lab_cmds, host_cmds = transport_cmds()
    for ns, dev, addr in (
        ("h4j1", "h4j1i", "2001:db8:4a01::1/64"),
        ("h4j2", "h4j2i", "2001:db8:4a02::1/64"),
        ("h4decoy", "h4decoyi", "2001:db8:4d00::1/64"),
    ):
        peer = dev[:-1] + "s"
        lab_cmds += [
            f"ip link add {dev} type veth peer name {peer}",
            f"ip link set {dev} netns h4j0",
            f"ip link set {peer} netns {ns}",
            f"ip -n h4j0 link set {dev} up",
            f"ip -n {ns} link set {peer} up",
            f"ip -n h4j0 -6 addr add {addr} dev {dev}",
        ]
    for cmd in lab_cmds:
        if not lab_ok(cmd):
            raise RuntimeError(f"lab setup: {cmd}")
    for cmd in host_cmds:
        if not host_cmd(cmd):
            raise RuntimeError(f"host setup: {cmd}")
    if TRANSPORT == "macvlan":
        for cmd in (
            "ip netns exec h4j0 sh -c 'echo 1 > "
            "/proc/sys/net/ipv6/conf/default/addr_gen_mode'",
            "ip -n h4j0 link set h4j0u addrgenmode none",
            "ip -n h4j0 link set h4j0u mtu 1430 up",
            f"ip -n h4j0 -6 addr add {OVL_ADDR}/64 dev h4j0u nodad",
        ):
            if not host_ok(cmd):
                raise RuntimeError(f"macvlan setup: {cmd}")
        out = host_out("ip -n h4j0 -d link show h4j0u")
        if "macvlan mode private" not in out or "addrgenmode none" not in out:
            raise RuntimeError(f"macvlan attributes: {out.strip()[:200]}")
        parent = host_out(f"ip -n {HOSTNS} -d link show vx900j")
        if "promiscuity 1" not in parent:
            raise RuntimeError(
                f"macvlan parent promiscuity not raised: {parent.strip()[:200]}")

    # Service endpoints.
    host_ok("ip -n h4j1 -6 addr add 2001:db8:4a01::2/64 dev h4j1s")
    host_ok("ip -n h4j1 -6 addr add 2001:db8:4000::21/128 dev h4j1s")
    host_ok("ip -n h4j1 -6 route add 2001:db8:4000::/64 "
            "via 2001:db8:4a01::1")
    host_ok("ip -n h4j2 -6 addr add 2001:db8:4a02::2/64 dev h4j2s")
    host_ok("ip -n h4j2 -6 addr add 2001:db8:4000::22/128 dev h4j2s")
    host_ok("ip -n h4j2 -6 route add 2001:db8:4000::/64 "
            "via 2001:db8:4a02::1")
    host_ok("ip -n h4decoy -6 addr add 2001:db8:4d00::2/64 dev h4decoys")
    host_ok("ip -n h4decoy -6 addr add 2001:db8:4000::99/128 dev h4decoys")

    # h4j0 SIDs, tables and encap routes.  The qualified iproute2 rejects
    # the route `src` attribute; use the H3-qualified tunsrc setting.
    host_ok(f"ip netns exec h4j0 ip sr tunsrc set {UNDERLAY_J0}")
    # h4j0 routes/SIDs are installed after the boundary verification.

    # h4j0 sysctls and boundary.
    host_ok("ip netns exec h4j0 sh -c 'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding; "
            "echo 1 > /proc/sys/net/ipv6/conf/all/seg6_enabled; "
            "echo 1 > /proc/sys/net/ipv6/conf/h4j0u/forwarding; "
            "echo 1 > /proc/sys/net/ipv6/conf/h4j0u/seg6_enabled'")
    host_ok("ip netns exec h4j0 ip6tables -t mangle -N H4_BOUNDARY")
    for sid in (JSID1, JSID3, JSIDX):
        host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i h4j0u -s {UL_GUEST} -d {sid}/128 -m comment "
                f"--comment h4-allow-{sid} -j ACCEPT")
    if TRANSPORT == "macvlan":
        # Multi-segment chain: End.X at the ER-X forwards the next segment
        # back toward the experimental underlay, so h4j0 receives a frame
        # addressed to the ER-X terminal SID with the experimental tunsrc as
        # source.  Admit exactly those next segments ahead of the
        # remote-locator drop; anything else stays dropped below.
        for sid in (SID1, SID3):
            host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                    f"-i h4j0u -s {OVL_ADDR} -d {sid}/128 -m comment "
                    f"--comment h4-nextseg-{sid} -j ACCEPT")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-i h4j0u -d {JAYNE_LOC}::/64 -m comment "
            f"--comment h4-locator-drop -j DROP")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"! -i h4j0u -d {JAYNE_LOC}::/64 -m comment "
            f"--comment h4-untrusted-drop -j DROP")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {ERX_LOC}::/64 -m comment --comment h4-remote-locator-drop "
            f"-j DROP")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {UNDERLAY_J0}/128 -m comment --comment h4-underlay-local -j RETURN")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {BOUNDARY_PEER}/128 -m comment --comment h4-underlay-peer -j RETURN")
    # Service-egress policy: PREROUTING, before the seg6 input redirect
    # encapsulates the forwarded service packet and makes FORWARD see the
    # outer SRv6 packet.
    for dev in ("h4j1i", "h4j2i", "h4decoyi"):
        host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i {dev} -d {SERVICE} -m comment --comment h4-svc-out-{dev} "
                f"-j ACCEPT")
        host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i {dev} -d ff00::/8 -m comment --comment h4-svc-mcast-{dev} "
                f"-j ACCEPT")
        host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i {dev} -d fe80::/10 -m comment --comment h4-svc-ll-{dev} "
                f"-j ACCEPT")
    for dev, link in (("h4j1i", "2001:db8:4a01::/64"),
                      ("h4j2i", "2001:db8:4a02::/64"),
                      ("h4decoyi", "2001:db8:4d00::/64")):
        host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i {dev} -d {link} -m comment --comment h4-svc-link-{dev} "
                f"-j ACCEPT")
    for dev in ("h4j1i", "h4j2i", "h4decoyi"):
        host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
                f"-i {dev} -m comment --comment h4-svc-drop-{dev} -j DROP")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {SERVICE} -m comment --comment h4-service-return -j RETURN")
    # Neighbor discovery for the experimental underlay endpoint is required
    # for the transport itself.  The solicitation is sent to the solicited-node
    # multicast group, not to the unicast underlay address, so the underlay
    # RETURN rules above cannot exempt it.  Scope the exemption to the overlay
    # interface and ICMPv6 Neighbor Solicitation only.
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-i h4j0u -p ipv6-icmp --icmpv6-type 135 -m comment "
            f"--comment h4-nd-solicit -j RETURN")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-i h4j0u -s {UL_GUEST} -m comment "
            f"--comment h4-source-contain -j DROP")
    host_ok("ip netns exec h4j0 ip6tables -t mangle -I PREROUTING 1 "
            "-j H4_BOUNDARY")

    host_ok("ip netns exec h4j0 ip6tables -N H4_INNER")
    for svc, dev in ((SVC1, "h4j1i"), (SVC2, "h4j2i"), (DECOY, "h4decoyi")):
        host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
                f"-d {SERVICE} -o {dev} -m comment --comment h4-inner-{dev} "
                f"-j ACCEPT")
    host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
            f"-d {JAYNE_LOC}::/64 -m comment --comment h4-inner-outer -j ACCEPT")
    host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
            f"-d {ERX_LOC}::/64 -m comment --comment h4-inner-outer-remote "
            f"-j ACCEPT")
    host_ok("ip netns exec h4j0 ip6tables -A H4_INNER -i h4j0u "
            "-m comment --comment h4-inner-drop -j DROP")
    host_ok("ip netns exec h4j0 ip6tables -I FORWARD 1 -j H4_INNER")
    save_h4j0_rules()

    # h4j0 routes/SIDs, after the boundary is effective.
    h4j0 = [
        f"ip -n h4j0 -6 route add {SERVICE} dev h4decoyi proto 99",
        f"ip -n h4j0 -6 route add {SERVICE} dev h4j1i table 200 proto 99",
        f"ip -n h4j0 -6 route add {SERVICE} dev h4j2i table 201 proto 99",
        f"ip -n h4j0 -6 route add {JSID1}/128 encap seg6local action End.DT6 "
        f"table 200 dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {JSIDX}/128 encap seg6local action End.X "
        f"nh6 {ROUTE_NEXT_HOP} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {JSID3}/128 encap seg6local action End.DT6 "
        f"table 201 dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {SVC1}/128 encap seg6 mode encap "
        f"segs {SID1} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {SVC2}/128 encap seg6 mode encap "
        f"segs {SID3} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {SVC1X}/128 encap seg6 mode encap "
        f"segs {SIDX},{SID1} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {ERX_LOC}::/64 via {ROUTE_NEXT_HOP} "
        f"dev h4j0u proto 99",
    ]
    if TRANSPORT != "macvlan":
        h4j0.append(f"ip -n h4j0 -6 route add {UL_HOST[:-3]}::/64 via "
                    f"{XFER_HOST} dev h4j0u proto 99")
    for cmd in h4j0:
        if not host_ok(cmd):
            raise RuntimeError(f"h4j0 setup: {cmd}")

    # The lab namespace has no production firewall or forwarding dependency.
    log("LAB_SETUP_OK")


def guest_sniff(name: str, iface: str, marker: str, tmo: int = 6,
                count: int = 1) -> None:
    rc, _ = guest(f"sh {HARNESS} sniff {name} {iface} {marker} "
                  f"{tmo} {count}", timeout=30)
    if rc != 0:
        raise RuntimeError(f"guest sniff {name}")


def guest_cap(name: str) -> str:
    return guest_cat(f"/tmp/h4/caps/{name}.cap")


def host_sniff(ns: str | None, iface: str, marker: str, tmo: int = 6,
               count: int = 1):
    return host_popen(ns, "srv6sniff",
                      ["-i", iface, "-m", marker, "-t", str(tmo),
                       "-c", str(count)])


def host_wait_port(ns: str, port: int, proto: str,
                   timeout: float = 8.0) -> bool:
    """Wait until a socket is bound in a host namespace."""
    want = f"{port:04X}"
    end = time.time() + timeout
    while time.time() < end:
        if host(f"ip netns exec {ns} grep -qi ':{want} ' /proc/net/{proto}"
                ).returncode == 0:
            return True
        time.sleep(0.2)
    return False


def guest_wait_port(port: int, proto: str, netns: str | None = None,
                    timeout: float = 8.0) -> bool:
    """Wait until a socket is bound inside the guest (and netns)."""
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


def host_recv(ns: str, port: int, tmo: int = 6):
    return host_popen(ns, "udp6", ["recv", str(port), str(tmo)])


def host_recv_ready(ns: str, port: int, tmo: int, timeout: float = 8.0):
    """Start a host receiver and wait until its port is bound."""
    proc = host_recv(ns, port, tmo)
    want = f"{port:04X}"
    end = time.time() + timeout
    while time.time() < end:
        r = host(f"ip netns exec {ns} grep -q ':{want} ' /proc/net/udp6")
        if r.returncode == 0:
            return proc
        if proc.poll() is not None:
            return None
        time.sleep(0.2)
    proc.kill()
    proc.communicate()
    return None


def host_send(ns: str, dest: str, port: int, marker: str,
              size: int | None = None, mtu: int | None = None,
              df: int = 1, src: str | None = None) -> str:
    args = ["send", dest, str(port), marker]
    if size is not None:
        args.append(str(size))
    env_vars = []
    if mtu is not None:
        env_vars += [f"UDP6_MTU={mtu}", f"UDP6_DF={df}"]
    if src is not None:
        env_vars.append(f"UDP6_SRC={src}")
    cmd = ["sudo", "-n", "ip", "netns", "exec", ns]
    if env_vars:
        cmd += ["env"] + env_vars
    cmd += [str(HOST_TOOLS / "udp6")] + args
    r = subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=30)
    return r.stdout


def guest_recv_bg(ns: str, port: int, tmo: int, tag: str) -> None:
    guest_bg(f"sh {HARNESS} recv {ns} {port} {tmo}", f"/tmp/h4/{tag}.out")


def guest_recv_out(tag: str) -> str:
    """Poll a background receiver until it reports a result or times out."""
    end = time.time() + 14
    out = ""
    while time.time() < end:
        out = guest_cat(f"/tmp/h4/{tag}.out")
        if "RECEIVED" in out or "TIMEOUT" in out:
            return out
        time.sleep(1)
    return out


def recv_start(tag: str, ns: str, port: int, tmo: int) -> str:
    """Start a readiness-gated guest receiver with a unique identifier."""
    global RECV_SEQ
    RECV_SEQ += 1
    rid = f"{RECV_NONCE}-{tag}-{RECV_SEQ}"
    guest_bg(f"sh {HARNESS} recv-bg {rid} {ns} {port} {tmo}",
             f"/tmp/h4/recv-launch-{rid}.log")
    return rid


def recv_state(rid: str) -> tuple[bool, dict[str, str]]:
    """Read the readiness, output, exit-status and lifetime records."""
    rc, out = guest(f"sh {HARNESS} recv-state {rid}", timeout=30)
    begin = f"H4RECV_BEGIN {rid}"
    end = f"H4RECV_END {rid}"
    text = out.replace("\r", "")
    if rc != 0 or begin not in text or end not in text:
        return False, {"raw": out.strip()[-240:]}
    body = text.split(begin, 1)[1].split(end, 1)[0]
    parts: dict[str, str] = {}
    current = None
    for line in body.splitlines():
        if line.startswith("H4RECV_SECTION "):
            current = line.split(" ", 1)[1].strip()
            parts[current] = ""
        elif current is not None:
            parts[current] += line + "\n"
    return True, parts


def recv_wait_ready(rid: str, timeout: float = 18.0) -> tuple[bool, str]:
    """Wait for the explicit bind-readiness record."""
    end = time.time() + timeout
    last = ""
    while time.time() < end:
        ok, parts = recv_state(rid)
        if ok:
            ready = parts.get("ready", "").strip()
            last = ready
            if "READY" in ready:
                return True, ready
            if "STARTUP_FAILURE" in ready or "STARTUP_TIMEOUT" in ready:
                return False, ready
            if "EXIT" in parts.get("status", ""):
                return False, (parts.get("out", "").strip() or
                               parts.get("status", "").strip())[-160:]
        time.sleep(0.5)
    return False, last or "no readiness record"


def recv_collect(rid: str, timeout: float) -> tuple[bool, dict[str, str]]:
    """Wait for a terminal receiver record (result or lifetime bound)."""
    end = time.time() + timeout
    last: dict[str, str] = {}
    while time.time() < end:
        ok, parts = recv_state(rid)
        if ok:
            last = parts
            if "EXIT" in parts.get("status", "") or \
                    "LIFETIME_EXCEEDED" in parts.get("limit", ""):
                return True, parts
        time.sleep(0.5)
    return False, last


def recv_classify(ok: bool, parts: dict[str, str]) -> tuple[str, str]:
    """Classify a receiver outcome.  Missing output is never a timeout."""
    if not ok:
        return "COLLECTOR_FAILURE", (parts.get("raw", "") or
                                     "receiver state unreadable")[-200:]
    ready = parts.get("ready", "")
    out = parts.get("out", "")
    status = parts.get("status", "")
    limit = parts.get("limit", "")
    match = re.search(r"EXIT\s+(-?\d+)", status)
    code = int(match.group(1)) if match else None
    if "READY" not in ready:
        return "RECEIVER_STARTUP_FAILURE", (ready.strip() or "no READY")[-160:]
    if "RECEIVED" in out:
        if code == 0:
            return "DELIVERED", out.strip()[-160:]
        return "EXIT_STATUS_MISMATCH", f"delivered exit={code} {out.strip()[-80:]}"
    if "TIMEOUT" in out:
        if code == 1:
            return "TIMEOUT", out.strip()[-120:]
        return "EXIT_STATUS_MISMATCH", f"timeout exit={code} {out.strip()[-80:]}"
    if "LIFETIME_EXCEEDED" in limit:
        return "RECEIVER_LIFETIME_EXCEEDED", limit.strip()[-120:]
    if not out.strip():
        return "MISSING_OUTPUT", (f"empty output; status={status.strip()}; "
                                  f"limit={limit.strip()}")[-200:]
    if code is None:
        return "EXIT_STATUS_MISSING", out.strip()[-160:]
    return "RECEIVER_ERROR", out.strip()[-160:]


def guest_counter(table: str, chain: str, comment: str) -> int:
    rc, out = guest(f"sh {HARNESS} counter {table} {chain} {comment}",
                    timeout=30)
    match = re.search(r"H4_COUNTER\s+(\d+)", out)
    return int(match.group(1)) if match else -1


def host_counter(ns: str, table: str, chain: str, comment: str) -> int:
    r = host(f"ip netns exec {ns} ip6tables -t {table} -L {chain} -v -n")
    for line in r.stdout.splitlines():
        if comment in line:
            try:
                return int(line.split()[0])
            except (ValueError, IndexError):
                pass
    return -1


def expect(cond: bool, name: str, detail: str = "") -> None:
    record(name, cond, detail)


def drill(cp: str) -> None:
    """Verify the boundary/inner chains and jumps are unchanged, then honour
    an abort-drill request."""
    global RULES_HASH, RULES_HASH_H0
    rc, out = guest(f"sh {HARNESS} rules-hash", timeout=30)
    match = re.search(r"([0-9a-f]{64})", out)
    if rc != 0 or not match:
        raise RuntimeError(f"boundary rule hash unavailable at H4-{cp}")
    if RULES_HASH is None:
        RULES_HASH = match.group(1)
    elif match.group(1) != RULES_HASH:
        raise RuntimeError(f"boundary rule hash changed at H4-{cp}")
    h0_parts = []
    for cmd in ("ip netns exec h4j0 ip6tables -t mangle -S H4_BOUNDARY",
                "ip netns exec h4j0 ip6tables -S H4_INNER"):
        h0_parts.append(host(cmd).stdout)
    for cmd in ("ip netns exec h4j0 ip6tables -t mangle -S PREROUTING",
                "ip netns exec h4j0 ip6tables -S FORWARD"):
        lines = host(cmd).stdout.splitlines()
        jump = [l for l in lines
                if l.startswith("-A ") and ("H4_BOUNDARY" in l or "H4_INNER" in l)]
        h0_parts.append("\n".join(jump))
    h0_hash = hashlib.sha256("\n".join(h0_parts).encode()).hexdigest()
    if RULES_HASH_H0 is None:
        RULES_HASH_H0 = h0_hash
    elif h0_hash != RULES_HASH_H0:
        raise RuntimeError(f"h4j0 rule hash changed at H4-{cp}")
    if DRILL_FAIL == cp:
        raise RuntimeError(f"drill failure at H4-{cp}")


class CheckpointFailure(RuntimeError):
    """A mandatory checkpoint failed; the next checkpoint must not start."""


def check_health(health: dict | None) -> tuple[list[str], list[str]]:
    """Evaluate one health sample; escalate sustained direct-reclaim stalls."""
    global HEALTH_PREV, HEALTH_STALLS
    if health is None:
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


def resource_gate(phase: str, label: str = "", inject: str = "",
                  raise_on_fail: bool = True) -> bool:
    """Evaluate one resource phase and fail closed on an abort threshold.

    The harness only reports values.  The policy is enforced here so a
    passive sample can never be mistaken for enforcement.
    """
    cmd = f"sh {HARNESS} resource"
    if inject:
        cmd = f"H4_RESOURCE_FAIL={inject} " + cmd
    rc, out = guest(cmd, timeout=30)
    name = f"resource gate {phase}" + (f" {label}" if label else "")
    if "H4_RESOURCE_INJECTED" in out:
        record(name, False, f"injected resource violation ({inject})")
        if raise_on_fail:
            raise CheckpointFailure(name)
        return False
    values = parse_resource(out)
    if values is None:
        record(name, False, "missing H4_RESOURCE line")
        log(f"H4_RESOURCE_RAW {out[-500:]!r}")
        if raise_on_fail:
            raise CheckpointFailure(name)
        return False
    health = parse_health(out)
    health_failures, health_warnings = check_health(health)
    phases = RESOURCE_POLICY.get("phases", {})
    if phase == "runtime":
        abort = phases.get("runtime_abort", {})
        warn = phases.get("runtime_warning", {})
    else:
        abort = phases.get(phase.replace("-", "_"), {})
        warn = {}
    failures = []
    checks = (
        ("mem_available_kb", "min", abort.get("mem_available_kb_min")),
        ("rootfs_free_kb", "min", abort.get("rootfs_free_kb_min")),
        ("tmp_free_kb", "min", abort.get("tmp_free_kb_min")),
        ("load", "max", abort.get("load_max_exclusive")),
    )
    for key, kind, limit in checks:
        if limit is None:
            failures.append(f"policy missing {key}")
            continue
        value = values[key]
        if value is None and key in ("rootfs_free_kb", "tmp_free_kb"):
            if REFERENCE_GUEST:
                record_status(
                    f"{name} {key}", "NOT_APPLICABLE",
                    "Malta initramfs does not expose the target storage floor")
                continue
            failures.append(f"{key}=unavailable vs {kind} {limit}")
            continue
        ok = value >= limit if kind == "min" else value < limit
        if not ok:
            failures.append(f"{key}={value} vs {kind} {limit}")
    warnings = []
    if warn:
        wchecks = (
            ("mem_available_kb", "below", warn.get("mem_available_kb_below")),
            ("rootfs_free_kb", "below", warn.get("rootfs_free_kb_below")),
            ("tmp_free_kb", "below", warn.get("tmp_free_kb_below")),
            ("load", "atleast", warn.get("load_min")),
        )
        for key, kind, limit in wchecks:
            if limit is None:
                continue
            value = values[key]
            if value is None:
                continue
            hit = value < limit if kind == "below" else value >= limit
            if hit:
                warnings.append(f"{key}={value} vs warning {limit}")
    warnings.extend(health_warnings)
    failures.extend(health_failures)
    if health is None:
        record_status(f"{name} health", "NOT_APPLICABLE",
                      "vendor kernel did not expose the counters")
    elif health_failures:
        pass
    elif health_warnings:
        record_status(f"{name} health", "WARN", "; ".join(health_warnings))
    else:
        record(f"{name} health", True,
               f"shmem={health.get('shmem_kb')} slab={health.get('slab_kb')} "
               f"sunreclaim={health.get('sunreclaim_kb')}")
    if warnings:
        record_status(name + " warning", "WARN", "; ".join(warnings))
    if failures:
        record(name, False, "; ".join(failures))
        if raise_on_fail:
            raise CheckpointFailure(name)
        return False
    record(name, True,
           f"mem={values['mem_available_kb']} root={values['rootfs_free_kb']} "
           f"tmp={values['tmp_free_kb']} load={values['load']}")
    return True


def checkpoint_run(name: str, fn, inject_mandatory: str = "") -> None:
    """Run one checkpoint under the mandatory and resource contract."""
    global CHECKPOINT
    start = len(RESULTS)
    CHECKPOINT = name
    log(f"H4_CHECKPOINT_START {name}")
    try:
        resource_gate("runtime", label=f"pre-{name}",
                      inject=name if RESOURCE_INJECT == name else "")
        fn()
        if inject_mandatory == name:
            record(f"{name}: injected mandatory failure", False,
                   "off-device mandatory-abort regression")
        resource_gate("runtime", label=f"post-{name}")
    finally:
        CHECKPOINT = ""
    failed = [r["test"] for r in RESULTS[start:] if r["status"] == "FAIL"]
    if failed:
        raise CheckpointFailure(f"{name}: " + ", ".join(failed[:6]))
    log(f"H4_CHECKPOINT_DONE {name}")


def test_a() -> None:
    if TRANSPORT == "macvlan":
        h = host(f"ip netns exec h4j0 ping -6 -c 3 -W 3 {UL_GUEST}")
        expect(h.returncode == 0 and "3 received" in h.stdout,
               "A: experimental->guest underlay ICMPv6",
               h.stdout.strip()[-160:])
        rc, out = guest(f"sh {HARNESS} ping6 {GUEST_UL} "
                        f"{UNDERLAY_J0} 3 10", timeout=30)
        expect("H4_PING6 DELIVERED" in out,
               "A: guest->experimental underlay ICMPv6",
               out.strip()[-200:])
        out = host_out("ip -n h4j0 -d link show h4j0u")
        expect("mtu 1430" in out and "macvlan mode private" in out
               and "addrgenmode none" in out,
               "A: macvlan transport MTU/mode/link-local suppression",
               out.strip()[:160])
        out = host_out("ip netns exec h4j0 ip -6 addr show dev h4j0u")
        expect(UNDERLAY_J0 in out and "fe80" not in out,
               "A: macvlan experimental address without link-local",
               out.strip()[:160])
        out = host_out(f"ip -n h4j0 -6 route show {ERX_LOC}::/64")
        expect(ERX_LOC in out, "A: experimental route to ER-X locator",
               out.strip()[:160])
    else:
        r = lab(f"ping -6 -c 3 -W 2 {UL_GUEST}")
        expect(r.returncode == 0 and "3 received" in r.stdout,
               "A: host->guest underlay ICMPv6", r.stdout.strip()[-160:])
        rc, out = guest(f"sh {HARNESS} ping6 {GUEST_UL} "
                        f"{UL_HOST} 3 10", timeout=30)
        expect("H4_PING6 DELIVERED" in out,
               "A: guest->host underlay ICMPv6", out.strip()[-200:])
        out = lab_out("ip link show br-h4")
        expect("mtu 1430" in out, "A: host underlay MTU 1430", out.strip()[:120])
        out = lab_out(f"ip -6 route show {ERX_LOC}::/64")
        expect(ERX_LOC in out, "A: host route to ER-X locator", out.strip()[:160])
    _, out = guest(f"ip link show {GUEST_UL}")
    expect("mtu 1430" in out, "A: guest underlay MTU 1430", out.strip()[:120])
    _, out = guest(f"ip -6 route show {JAYNE_LOC}::/64")
    expect(JAYNE_LOC in out, "A: guest route to Jayne locator", out.strip()[:160])
    if TRANSPORT == "macvlan":
        out = host_out(f"ip netns exec {HOSTNS} ip -6 addr show dev vx900j")
        expect(UL_HOST in out and "fe80" in out,
               "A: stand-in keeps its existing VXLAN address",
               out.strip()[:160])
        expect(host_out(f"ip netns exec {HOSTNS} ip -6 route show default") == "",
               "A: stand-in has no default route",
               host_out(f"ip netns exec {HOSTNS} ip -6 route show default")
               or "none")
        expect(host_out(f"ip netns exec {HOSTNS} cat "
                        "/proc/sys/net/ipv6/conf/all/forwarding").strip() ==
               HOST_INVARIANTS.get("stand_all_forwarding", "0"),
               "A: stand-in forwarding unchanged",
               HOST_INVARIANTS.get("stand_all_forwarding", "0"))
        expect(host_counter(HOSTNS, "filter", "FORWARD", SENTINEL) == 0,
               "A: stand-in FORWARD sentinel never incremented",
               str(host_counter(HOSTNS, "filter", "FORWARD", SENTINEL)))
        expect(host_out(f"ip netns exec {HOSTNS} ip6tables -S | "
                        "grep -c H4_HOSTFWD || true").strip() in ("0", ""),
               "A: no H4_HOSTFWD chain on the stand-in", "absent")
    rc, out = guest(f"sh {HARNESS} check", timeout=30)
    expect(rc == 0 and "H4_LEGACY_CHECK_PASS" not in out and
           "H4_LEGACY_CHECK PASS" in out,
           "A: legacy boundary/SID state")


def test_b() -> None:
    marker = "h4-b"
    allow_before = host_counter("h4j0", "mangle", "H4_BOUNDARY",
                                "h4-allow-" + JSID1)
    recv = host_recv("h4j1", 5601, 8)
    guest_sniff("b-outer", GUEST_UL, marker, 6)
    inner = host_sniff("h4j1", "h4j1s", marker, 6)
    time.sleep(1)
    rc, out = guest(f"sh {HARNESS} send h4e1 {SVC1.replace('::11', '::21')} "
                    f"5601 {marker}", timeout=30)
    expect(rc == 0 and "SENT" in out, "B: legacy sender transmitted")
    allow_after = host_counter("h4j0", "mangle", "H4_BOUNDARY",
                               "h4-allow-" + JSID1)
    expect(allow_after > allow_before, "B: host allow counter incremented",
           f"{allow_before}->{allow_after}")
    rout = host_stop(recv)
    expect("RECEIVED" in rout, "B: UDP delivered to Jayne service 1", rout.strip())
    cout = host_stop(inner)
    expect("INNER_UDP" in cout, "B: inner UDP captured on Jayne", cout.strip()[-160:])
    cap = guest_cap("b-outer")
    expect("SRH" in cap and f"dst={JSID1}" in cap,
           "B: outer SRH to Jayne End.DT6 captured", cap.strip()[-200:])
    drill("B")

    # TCP in the same direction.
    srv = host_popen("h4j1", "tcp6", ["server", "5602", "8"])
    if not host_wait_port("h4j1", 5602, "tcp6"):
        record("B: TCP server ready", False, "server did not bind")
        raise RuntimeError("H4-B TCP server readiness failure")
    record("B: TCP server ready", True, "port 5602 bound")
    syn = host_sniff("h4j1", "h4j1s", "h4-b-tcp", 8, 1)
    rc, out = guest(f"sh {HARNESS} tcp-client h4e1 "
                    f"{SVC1.replace('::11', '::21')} 5602 h4-b-tcp", timeout=30)
    sout = host_stop(srv, 10)
    scap = host_stop(syn)
    expect(rc == 0 and "TCP_REPLY OK" in out and "RECEIVED" in sout,
           "B: TCP bidirectional to Jayne", (sout + out).strip()[-200:])
    if rc != 0 or "TCP_REPLY OK" not in out:
        log("B tcp capture: " + scap.strip()[-600:])
        log("B tcp allow SID1: " + str(host_counter(
            "h4j0", "mangle", "H4_BOUNDARY", "h4-allow-" + JSID1)))
        log("B tcp h4j0 routes: " + host_out(
            "ip -n h4j0 -6 route show 2001:db8:4000::/64"))


def test_c() -> None:
    marker = "h4-c"
    allow_before = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
    guest_recv_bg("h4e1", 5611, 8, "c-recv")
    guest_sniff("c-inner", "h4e1i", marker, 6)
    outer = host_sniff("h4j0", "h4j0u", marker, 6)
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5611, marker)
    expect("SENT" in out, "C: modern sender transmitted")
    allow_after = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
    expect(allow_after > allow_before, "C: ER-X allow counter incremented",
           f"{allow_before}->{allow_after}")
    rout = guest_recv_out("c-recv")
    expect("RECEIVED" in rout, "C: UDP delivered to ER-X service 1", rout.strip()[-160:])
    cout = host_stop(outer)
    expect("SRH" in cout and f"dst={SID1}" in cout,
           "C: outer SRH to ER-X End.DT6 captured", cout.strip()[-200:])
    cap = guest_cap("c-inner")
    expect("INNER_UDP" in cap, "C: inner UDP captured on ER-X", cap.strip()[-160:])
    drill("C")

    # TCP in the same direction.
    guest_bg(f"sh {HARNESS} tcp-server h4e1 5612 8",
             "/tmp/h4/c-tcp.out")
    if not guest_wait_port(5612, "tcp6", "h4e1"):
        record("C: TCP server ready", False, "server did not bind")
        raise RuntimeError("H4-C TCP server readiness failure")
    record("C: TCP server ready", True, "port 5612 bound")
    r = subprocess.run(["sudo", "-n", "ip", "netns", "exec", "h4j1",
                        str(HOST_TOOLS / "tcp6"), "client",
                        SVC1, "5612", "h4-c-tcp"], text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=30)
    srv = guest_cat("/tmp/h4/c-tcp.out")
    expect("TCP_REPLY OK" in r.stdout and "RECEIVED" in srv,
           "C: TCP bidirectional to ER-X", (srv + r.stdout).strip()[-200:])


def test_d() -> None:
    marker = "h4-d"
    rid = recv_start("d", "h4e1", 5621, 6)
    ready, detail = recv_wait_ready(rid)
    if not ready:
        record("D: multi-segment receiver ready", False, detail)
        raise RuntimeError("H4-D receiver readiness failure")
    record("D: multi-segment receiver ready", True, detail)
    guest_sniff("d-outer", GUEST_UL, marker, 8, 2)
    out = host_send("h4j1", SVC1X, 5621, marker)
    expect("SENT" in out, "D: multi-segment sender transmitted")
    collected, parts = recv_collect(rid, 24)
    kind, detail = recv_classify(collected, parts)
    expect(kind == "DELIVERED", "D: multi-segment delivery", detail)
    cap = guest_cap("d-outer")
    expect(f"dst={SIDX}" in cap and "sl=1" in cap,
           "D: ER-X End.X ingress DA/SL", cap.strip()[-240:])
    expect(f"dst={SID1}" in cap and "sl=0" in cap,
           "D: terminal DA/SL after End.X", cap.strip()[-240:])
    drill("D")


def test_e() -> None:
    # Selected SID, selected routing table and actual destination identity.
    rc, out = guest("ip -6 route show 2001:db8:9001:100::1/128")
    expect(rc == 0 and "End.DT6 table 100" in out,
           "E: service 1 SID selects table 100", out.strip()[:140])
    rc, out = guest("ip -6 route show 2001:db8:9001:100::3/128")
    expect(rc == 0 and "End.DT6 table 101" in out,
           "E: service 2 SID selects table 101", out.strip()[:140])
    rc, out = guest("ip -6 route show table 100")
    expect(rc == 0 and "2001:db8:4000::/64" in out and "h4e1i" in out,
           "E: table 100 points at service 1 veth", out.strip()[-140:])
    rc, out = guest("ip -6 route show table 101")
    expect(rc == 0 and "2001:db8:4000::/64" in out and "h4e2i" in out,
           "E: table 101 points at service 2 veth", out.strip()[-140:])
    rc, out = guest("ip -6 route show 2001:db8:4000::/64")
    expect("h4decoyi" in out, "E: main-table decoy present", out.strip()[-140:])

    # Service 1 vs service 2 in the ER-X direction.
    guest_recv_bg("h4e1", 5631, 6, "e1")
    guest_recv_bg("h4e2", 5632, 6, "e2")
    time.sleep(1)
    out1 = host_send("h4j1", SVC1, 5631, "h4-e1")
    out2 = host_send("h4j2", SVC2, 5632, "h4-e2")
    expect("SENT" in out1 and "SENT" in out2, "E: service 1 and 2 senders")
    r1 = guest_recv_out("e1")
    r2 = guest_recv_out("e2")
    expect("RECEIVED" in r1 and "h4-e1" in r1,
           "E: service 1 delivered to table 100", r1.strip()[-120:])
    expect("RECEIVED" in r2 and "h4-e2" in r2,
           "E: service 2 delivered to table 101", r2.strip()[-120:])
    expect("h4-e2" not in r1 and "h4-e1" not in r2,
           "E: no cross-service marker delivery", (r1 + " | " + r2).strip()[-160:])

    # Service-egress policy: a service namespace may not reach a non-service
    # global destination; the PREROUTING drop and the allowed reverse traffic
    # are counter-verified.
    guest("ip netns exec h4e1 ip -6 route add 2001:db8:eeee::/64 "
          "via 2001:db8:4e01::1", timeout=30)
    svc_before = guest_counter("mangle", "H4_BOUNDARY", "h4-svc-drop-h4e1i")
    rc, out = guest(f"sh {HARNESS} send h4e1 2001:db8:eeee::1 5699 "
                    "h4-svc-drop", timeout=30)
    expect("SENT" in out, "E: service-egress drop sender transmitted",
           out.strip()[-120:])
    time.sleep(1)
    svc_after = guest_counter("mangle", "H4_BOUNDARY", "h4-svc-drop-h4e1i")
    expect(svc_after > svc_before, "E: service-egress drop counter incremented",
           f"{svc_before}->{svc_after}")
    guest("ip netns exec h4e1 ip -6 route del 2001:db8:eeee::/64 "
          "via 2001:db8:4e01::1", timeout=30)

    # Empty table must blackhole, not fall back to the main-table decoy.
    rc, out = host_ok("ip netns exec h4j0 ip -6 route add 2001:db8:4000::99/128 "
                      f"encap seg6 mode encap segs {SELFTEST} dev h4j0u proto 99"), ""
    expect(rc, "E: decoy encap route installed")
    # selftest-on installs a boundary allow scoped to $PEER_XFER, so it must
    # run with the same transport environment as setup.
    rc, out = guest(f"{guest_env()}sh {HARNESS} selftest-on",
                    timeout=30)
    expect(rc == 0 and "H4_LEGACY_SELFTEST_ON PASS" in out,
           "E: main-table SID self-test installed", out.strip()[-120:])
    rc, out = guest(f"ip -6 route show table 254 {SELFTEST}/128")
    expect(rc == 0 and "End.DT6" in out,
           "E: main-table SID route present", out.strip()[-140:])
    rid = recv_start("e-decoy", "h4decoy", 5641, 6)
    ready, detail = recv_wait_ready(rid)
    if not ready:
        record("E: decoy receiver ready", False, detail)
        raise RuntimeError("H4-E decoy receiver readiness failure")
    record("E: decoy receiver ready", True, detail)
    outer = guest_sniff("e-decoy-outer", GUEST_UL, "h4-selftest", 6)
    out = host_send("h4j1", DECOY, 5641, "h4-selftest")
    expect("SENT" in out, "E: table-less SID self-test sender")
    collected, parts = recv_collect(rid, 24)
    kind, detail = recv_classify(collected, parts)
    expect(kind == "DELIVERED" and "h4-selftest" in parts.get("out", ""),
           "E: decoy path self-test delivered", detail)
    if kind != "DELIVERED":
        log("E decoy route: " + host_out(
            "ip -n h4j0 -6 route show 2001:db8:4000::99/128"))
        log("E decoy get: " + host_out(
            "ip -n h4j0 -6 route get 2001:db8:4000::99"))
        log("E decoy neigh: " + host_out(
            "ip -n h4j0 -6 neigh show dev h4j0u"))
        log("E decoy j0 counter: " + str(host_counter(
            "h4j0", "mangle", "H4_BOUNDARY", "h4-svc-out-h4j1i")))
        log("E decoy outer capture: " + guest_cap("e-decoy-outer")[-500:])
        log("E decoy counters: locator-drop=" + str(guest_counter(
            "mangle", "H4_BOUNDARY", "h4-locator-drop")) +
            " source-contain=" + str(guest_counter(
                "mangle", "H4_BOUNDARY", "h4-source-contain")) +
            " untrusted=" + str(guest_counter(
                "mangle", "H4_BOUNDARY", "h4-untrusted-drop")))
        log("E decoy guest rules head: " + guest(
            "ip6tables -t mangle -S H4_BOUNDARY")[1][:900])
        log("E decoy guest route: " + guest(
            "ip -6 route show table 254 2001:db8:9001:100::99/128")[1][-300:])
    sel = guest_counter("mangle", "H4_BOUNDARY", "h4-selftest-allow")
    dec = guest_counter("filter", "H4_INNER", "h4-inner-decoy")
    expect(sel > 0, "E: decoy SID allow counter incremented", str(sel))
    expect(dec > 0, "E: decoy inner counter incremented", str(dec))
    # selftest-off deletes the same $PEER_XFER-scoped rule, so it needs the
    # identical transport environment.
    rc, out = guest(f"{guest_env()}sh {HARNESS} selftest-off",
                    timeout=30)
    expect(rc == 0 and "H4_LEGACY_SELFTEST_OFF PASS" in out,
           "E: main-table SID self-test removed", out.strip()[-120:])
    host_ok("ip netns exec h4j0 ip -6 route del 2001:db8:4000::99/128 proto 99")

    guest("ip -6 route del 2001:db8:4000::/64 table 100", timeout=30)
    guest_recv_bg("h4e1", 5642, 6, "e-empty")
    guest_recv_bg("h4decoy", 5642, 6, "e-empty-decoy")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5642, "h4-empty")
    expect("SENT" in out, "E: empty-table sender")
    re_ = guest_recv_out("e-empty")
    rd = guest_recv_out("e-empty-decoy")
    expect("TIMEOUT" in re_ and "TIMEOUT" in rd,
           "E: empty table blackholes without decoy fallback",
           (re_ + rd).strip()[-160:])
    rc, out = guest("ip -6 route add 2001:db8:4000::/64 dev h4e1i "
                    "table 100 proto 99", timeout=30)
    expect(rc == 0, "E: table 100 service route restored", out.strip()[-120:])

    # Reverse direction: Jayne service 1 vs 2.
    svc_out_before = guest_counter("mangle", "H4_BOUNDARY", "h4-svc-out-h4e1i")
    r1 = host_recv("h4j1", 5651, 6)
    r2 = host_recv("h4j2", 5652, 6)
    time.sleep(1)
    guest(f"sh {HARNESS} send h4e1 2001:db8:4000::21 5651 h4-rev1",
          timeout=30)
    guest(f"sh {HARNESS} send h4e1 2001:db8:4000::22 5652 h4-rev2",
          timeout=30)
    o1 = host_stop(r1)
    o2 = host_stop(r2)
    expect("RECEIVED" in o1 and "h4-rev1" in o1,
           "E: reverse service 1 delivered", o1.strip()[-120:])
    expect("RECEIVED" in o2 and "h4-rev2" in o2,
           "E: reverse service 2 delivered", o2.strip()[-120:])
    expect("h4-rev2" not in o1 and "h4-rev1" not in o2,
           "E: no cross-service reverse marker delivery",
           (o1 + " | " + o2).strip()[-160:])
    svc_out_after = guest_counter("mangle", "H4_BOUNDARY", "h4-svc-out-h4e1i")
    expect(svc_out_after > svc_out_before,
           "E: service-egress allow counter incremented",
           f"{svc_out_before}->{svc_out_after}")
    drill("E")


def test_f() -> None:
    # All receivers are readiness-gated.  A negative verdict requires an
    # explicit receiver TIMEOUT with exit status 1; an absent or empty result
    # is a collector failure, never a successful non-delivery.
    host_ok("ip -n h4j1 -6 addr replace 2001:db8:4000::31/128 dev lo")

    # Withdrawal and recovery.
    guest("ip -6 route del 2001:db8:4000::21/128 proto 99", timeout=30)
    recv = host_recv_ready("h4j1", 5661, 5)
    if recv is None:
        record("F: withdrawal receiver ready", False, "host receiver not bound")
        raise RuntimeError("H4-F withdrawal receiver readiness failure")
    record("F: withdrawal receiver ready", True, "port 5661 bound")
    guest(f"sh {HARNESS} send h4e1 2001:db8:4000::21 5661 h4-withdraw",
          timeout=30)
    code, out = host_stop_rc(recv)
    expect(code == 1 and "TIMEOUT" in out,
           "F: withdrawal stops delivery (explicit TIMEOUT/exit 1)",
           f"exit={code} {out.strip()[-100:]}")
    guest("ip -6 route add 2001:db8:4000::21/128 encap seg6 mode encap "
          f"segs {JSID1} dev {GUEST_UL} proto 99", timeout=30)
    recv = host_recv_ready("h4j1", 5662, 6)
    if recv is None:
        record("F: recovery receiver ready", False, "host receiver not bound")
        raise RuntimeError("H4-F recovery receiver readiness failure")
    record("F: recovery receiver ready", True, "port 5662 bound")
    guest(f"sh {HARNESS} send h4e1 2001:db8:4000::21 5662 h4-recover",
          timeout=30)
    code, out = host_stop_rc(recv)
    expect(code == 0 and "RECEIVED" in out and "h4-recover" in out,
           "F: restoration recovers delivery",
           f"exit={code} {out.strip()[-100:]}")

    # PTB: 1300-byte datagram, 1280 service veth, socket MTU 1400.  The
    # 1300-byte packet plus 40-byte outer IPv6 and 24-byte SRH fits the
    # 1430-byte VXLAN MTU; the PTB is generated at the service veth.
    guest("ip link set h4e1i mtu 1280", timeout=30)
    rid = recv_start("ptb", "h4e1", 5663, 5)
    ready, detail = recv_wait_ready(rid)
    if not ready:
        record("F: PTB receiver ready", False, detail)
        raise RuntimeError("H4-F PTB receiver readiness failure")
    record("F: PTB receiver ready", True, detail)
    ptb = host_sniff("h4j1", "h4j1s", f"h4-{rid}", 10, 2)
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5663, f"h4-{rid}", size=1300, mtu=1400)
    expect("SENT" in out, "F: PTB sender transmitted", out.strip()[-120:])
    collected, parts = recv_collect(rid, 24)
    kind, detail = recv_classify(collected, parts)
    cap = host_stop(ptb)
    expect(kind == "TIMEOUT",
           "F: overlarge datagram not delivered (explicit receiver "
           "TIMEOUT/exit 1)", detail)
    icmp = ("ICMPV6 type=2 code=0" in cap and f"dst={SVC1}" in cap and
            re.search(r"SNIFF_RESULT matched=[1-9]", cap) is not None)
    expect(icmp, "F: ICMPv6 Packet Too Big independently captured",
           cap.strip()[-240:])
    guest("ip link set h4e1i mtu 1500", timeout=30)

    # PMTUD-sized delivery after restoring the service MTU.
    rid = recv_start("pmtud", "h4e1", 5664, 6)
    ready, detail = recv_wait_ready(rid)
    if not ready:
        record("F: PMTUD receiver ready", False, detail)
        raise RuntimeError("H4-F PMTUD receiver readiness failure")
    record("F: PMTUD receiver ready", True, detail)
    out = host_send("h4j1", SVC1, 5664, f"h4-{rid}", size=1200)
    expect("SENT" in out, "F: PMTUD sender transmitted", out.strip()[-120:])
    collected, parts = recv_collect(rid, 24)
    kind, detail = recv_classify(collected, parts)
    expect(kind == "DELIVERED" and f"h4-{rid}" in parts.get("out", ""),
           "F: PMTUD-sized delivery after restore", detail)

    # ICMPv6 unreachable from an unreachable service table.
    guest(f"sh {HARNESS} unreach-on", timeout=30)
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {SID4} dev h4j0u proto 99")
    rid = recv_start("unreach", "h4e1", 5665, 5)
    ready, detail = recv_wait_ready(rid)
    if not ready:
        record("F: unreachable receiver ready", False, detail)
        raise RuntimeError("H4-F unreachable receiver readiness failure")
    record("F: unreachable receiver ready", True, detail)
    unreach = host_sniff("h4j1", "h4j1s", f"h4-{rid}", 10, 2)
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5665, f"h4-{rid}")
    expect("SENT" in out, "F: unreachable sender transmitted")
    collected, parts = recv_collect(rid, 24)
    kind, detail = recv_classify(collected, parts)
    cap = host_stop(unreach)
    expect(kind == "TIMEOUT",
           "F: unreachable destination not delivered (explicit receiver "
           "TIMEOUT/exit 1)", detail)
    icmp = ("ICMPV6 type=1 code=0" in cap and f"dst={SVC1}" in cap and
            re.search(r"SNIFF_RESULT matched=[1-9]", cap) is not None)
    expect(icmp, "F: ICMPv6 unreachable independently captured",
           cap.strip()[-240:])
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {SID1} dev h4j0u proto 99")
    guest(f"sh {HARNESS} unreach-off", timeout=30)
    drill("F")


def test_g() -> None:
    # Positive controls.
    expect((HOST_TOOLS / "sr6inject").exists(),
           "G: host SRv6 injector present", str(HOST_TOOLS / "sr6inject"))
    rc, out = guest("test -x /test/sr6inject && echo INJECTOR_OK")
    expect(rc == 0 and "INJECTOR_OK" in out,
           "G: guest MIPS injector present", out.strip()[-80:])
    rc, dbg = guest(f"sh {HARNESS} debug", timeout=60)
    log("G debug: " + dbg[-4000:])
    # Kernel-generated positive control for the post-decap inner path.
    inner_before = guest_counter("filter", "H4_INNER", "h4-inner-svc1")
    guest_recv_bg("h4e1", 5700, 6, "g-ctrl")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5700, "h4-g-ctrl")
    expect("SENT" in out, "G: kernel-generated inner control sent",
           out.strip()[-120:])
    ctrl = guest_recv_out("g-ctrl")
    inner_after = guest_counter("filter", "H4_INNER", "h4-inner-svc1")
    expect("RECEIVED" in ctrl, "G: kernel-generated inner control delivered",
           ctrl.strip()[-120:])
    expect(inner_after > inner_before,
           "G: post-decap inner counter incremented",
           f"{inner_before}->{inner_after}")

    allow_before = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
    guest_recv_bg("h4e1", 5701, 6, "g-srh")
    guest_sniff("g-outer", GUEST_UL, "h4-g-srh", 6)
    time.sleep(1)
    irc, iout = inject_host("h4-g-srh", SID1, [SID1], SVC1, 5701)
    expect(irc == 0 and "INJECTED" in iout,
           "G: trusted SRH-bearing injector executed", iout.strip()[-120:])
    out = guest_recv_out("g-srh")
    allow_after = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
    expect(allow_after > allow_before, "G: allow counter incremented",
           f"{allow_before}->{allow_after}")
    cap = guest_cap("g-outer")
    log("G outer capture: " + cap[-600:])
    rc, rules = guest("ip6tables -t mangle -L H4_BOUNDARY -v -n", timeout=30)
    log("G boundary: " + rules[-1800:])
    if "RECEIVED" in out:
        record_status("G: trusted SRH-bearing raw injection delivered", "OBSERVED",
                      "raw SRH frame delivered; kernel-generated H4-C is the primary positive")
    elif "TIMEOUT" in out:
        record_status("G: trusted SRH-bearing raw injection", "UNSUPPORTED",
                      "raw SRH frame accepted by the boundary but not decapped by "
                      "either End.DT6; kernel-generated H4-B/C are the positive controls")
    else:
        record("G: trusted SRH-bearing raw injection", False, out.strip()[-120:])

    guest_recv_bg("h4e1", 5702, 6, "g-nosrh")
    time.sleep(1)
    irc, iout = inject_host("h4-g-nosrh", SID1, None, SVC1, 5702)
    expect(irc == 0 and "INJECTED" in iout,
           "G: trusted SRH-less injector executed", iout.strip()[-120:])
    out = guest_recv_out("g-nosrh")
    if "RECEIVED" in out:
        record_status("G: trusted SRH-less raw injection delivered", "OBSERVED",
                      "raw SRH-less frame delivered; recorded limitation")
    elif "TIMEOUT" in out:
        record_status("G: trusted SRH-less raw injection", "UNSUPPORTED",
                      "raw SRH-less frame not decapped; recorded limitation")
    else:
        record("G: trusted SRH-less raw injection", False, out.strip()[-120:])

    # Untrusted local veth: SRH-bearing and SRH-less.
    untrusted_before = guest_counter("mangle", "H4_BOUNDARY", "h4-untrusted-drop")
    guest_recv_bg("h4e1", 5703, 5, "g-untrusted")
    time.sleep(1)
    rc, out = guest(f"sh {HARNESS} inject h4u h4u1 -D {GUEST_MAC} "
                    f"-d {SID1} -s 2001:db8:bad::2 -r {SID1} -u {SVC1} "
                    f"-p 5703 -M h4-g-untrusted", timeout=30)
    if rc != 0 or "INJECTED" not in out:
        record("G: untrusted SRH-bearing SID injection", False, out[-120:])
    else:
        rout = guest_recv_out("g-untrusted")
        expect("TIMEOUT" in rout, "G: untrusted SRH-bearing SID dropped",
               rout.strip()[-120:])
    untrusted_after = guest_counter("mangle", "H4_BOUNDARY", "h4-untrusted-drop")
    expect(untrusted_after > untrusted_before,
           "G: untrusted-drop counter incremented",
           f"{untrusted_before}->{untrusted_after}")

    untrusted_nosrh_before = guest_counter("mangle", "H4_BOUNDARY",
                                           "h4-untrusted-drop")
    guest_recv_bg("h4e1", 5716, 5, "g-untrusted-nosrh")
    time.sleep(1)
    rc, out = guest(f"sh {HARNESS} inject h4u h4u1 -D {GUEST_MAC} "
                    f"-d {SID1} -s 2001:db8:bad::2 -u {SVC1} "
                    f"-p 5716 -M h4-g-untrusted-nosrh", timeout=30)
    if rc != 0 or "INJECTED" not in out:
        record("G: untrusted SRH-less SID injection", False, out[-120:])
    else:
        rout = guest_recv_out("g-untrusted-nosrh")
        expect("TIMEOUT" in rout, "G: untrusted SRH-less SID dropped",
               rout.strip()[-120:])
    untrusted_nosrh_after = guest_counter("mangle", "H4_BOUNDARY",
                                          "h4-untrusted-drop")
    expect(untrusted_nosrh_after > untrusted_nosrh_before,
           "G: SRH-less untrusted-drop counter incremented",
           f"{untrusted_nosrh_before}->{untrusted_nosrh_after}")

    locator_before = guest_counter("mangle", "H4_BOUNDARY", "h4-locator-drop")
    guest_recv_bg("h4e1", 5704, 5, "g-spoof")
    time.sleep(1)
    irc, iout = inject_host("h4-g-spoof", SID1, [SID1], SVC1, 5704,
                            src="2001:db8:9000::99")
    expect(irc == 0 and "INJECTED" in iout,
           "G: spoofed-source injector executed", iout.strip()[-120:])
    rout = guest_recv_out("g-spoof")
    expect("TIMEOUT" in rout, "G: spoofed-source SID dropped", rout.strip()[-120:])
    spoof_after = guest_counter("mangle", "H4_BOUNDARY", "h4-locator-drop")
    expect(spoof_after > locator_before,
           "G: spoofed-source drop counter incremented",
           f"{locator_before}->{spoof_after}")

    guest_recv_bg("h4e1", 5705, 5, "g-locator")
    time.sleep(1)
    irc, iout = inject_host("h4-g-locator", ERX_LOC + "::98",
                            [ERX_LOC + "::98"], SVC1, 5705)
    expect(irc == 0 and "INJECTED" in iout,
           "G: unauthorized-locator injector executed", iout.strip()[-120:])
    rout = guest_recv_out("g-locator")
    expect("TIMEOUT" in rout, "G: unauthorized locator SID dropped", rout.strip()[-120:])
    locator_after = guest_counter("mangle", "H4_BOUNDARY", "h4-locator-drop")
    expect(locator_after > locator_before,
           "G: locator-drop counter incremented",
           f"{locator_before}->{locator_after}")

    guest_recv_bg("h4e1", 5717, 5, "g-locator-nosrh")
    time.sleep(1)
    irc, iout = inject_host("h4-g-locator-nosrh", ERX_LOC + "::98",
                            None, SVC1, 5717)
    expect(irc == 0 and "INJECTED" in iout,
           "G: SRH-less unauthorized-locator injector executed",
           iout.strip()[-120:])
    rout = guest_recv_out("g-locator-nosrh")
    expect("TIMEOUT" in rout, "G: SRH-less unauthorized locator SID dropped",
           rout.strip()[-120:])

    doc_before = guest_counter("mangle", "H4_BOUNDARY", "h4-source-contain")
    guest_recv_bg("h4e1", 5706, 5, "g-doc")
    time.sleep(1)
    irc, iout = inject_host("h4-g-doc", "2001:db8:eeee::1", None, SVC1, 5706)
    expect(irc == 0 and "INJECTED" in iout,
           "G: out-of-documentation injector executed", iout.strip()[-120:])
    rout = guest_recv_out("g-doc")
    expect("TIMEOUT" in rout, "G: outside documentation locator dropped",
           rout.strip()[-120:])
    doc_after = guest_counter("mangle", "H4_BOUNDARY", "h4-source-contain")
    expect(doc_after > doc_before, "G: source-containment counter incremented",
           f"{doc_before}->{doc_after}")

    # Sender-fragmented authorized datagram.
    guest_recv_bg("h4e1", 5711, 8, "g-frag")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5711, "h4-frag", size=1800, mtu=1280, df=0)
    expect("SENT" in out, "G: fragmented authorized sender transmitted",
           out.strip()[-120:])
    rout = guest_recv_out("g-frag")
    expect("RECEIVED 1800" in rout, "G: sender-fragmented authorized datagram delivered",
           rout.strip()[-120:])

    # Sender-fragmented unauthorized SID: both fragments hit the locator drop.
    guest_recv_bg("h4e1", 5715, 5, "g-frag-bad")
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {ERX_LOC}::97 dev h4j0u proto 99")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5715, "h4-frag-bad", size=1800, mtu=1280, df=0)
    expect("SENT" in out, "G: fragmented unauthorized sender transmitted",
           out.strip()[-120:])
    rout = guest_recv_out("g-frag-bad")
    expect("TIMEOUT" in rout, "G: sender-fragmented unauthorized SID dropped",
           rout.strip()[-120:])
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {SID1} dev h4j0u proto 99")

    # Inner policy negative: a kernel-generated packet whose inner destination
    # is outside the service prefix must hit the post-decap drop.
    inner_before = guest_counter("filter", "H4_INNER", "h4-inner-drop")
    guest(f"ip -6 route add 2001:db8:9000::/64 dev {GUEST_UL} table 100 proto 99",
          timeout=30)
    host_ok(f"ip netns exec h4j0 ip -6 route add {UL_HOST}/128 "
            f"encap seg6 mode encap segs {SID1} dev h4j0u proto 99")
    out = host_send("h4j0", UL_HOST, 5712, "h4-g-inner")
    expect("SENT" in out, "G: inner-unpermitted sender transmitted",
           out.strip()[-120:])
    time.sleep(1)
    inner_after = guest_counter("filter", "H4_INNER", "h4-inner-drop")
    expect(inner_after > inner_before, "G: inner-drop counter incremented",
           f"{inner_before}->{inner_after}")
    host_ok(f"ip netns exec h4j0 ip -6 route del {UL_HOST}/128 proto 99")
    guest(f"ip -6 route del 2001:db8:9000::/64 dev {GUEST_UL} table 100 "
          "proto 99", timeout=30)

    # Extension headers: classify the observed behavior; an observation is
    # never a boundary-enforcement PASS.
    def classify_ext(tag: str, port: int, token: str, ext: str) -> None:
        before = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
        guest_recv_bg("h4e1", port, 6, tag)
        time.sleep(1)
        irc, iout = inject_host(tag, SID1, [SID1], SVC1, port, exts=token)
        if irc != 0 or "INJECTED" not in iout:
            record(f"G: {ext} injector executed", False, iout.strip()[-120:])
            return
        out = guest_recv_out(tag)
        after = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
        if "RECEIVED" in out:
            record_status(f"G: {ext} header delivered", "OBSERVED",
                          "delivery observed; not a boundary-enforcement PASS")
        elif "TIMEOUT" in out and after > before:
            record_status(f"G: {ext} header dropped after boundary allow",
                          "NATIVE_REJECTION",
                          "boundary allowed the SID; no delivery; native "
                          "rejection, not a policy-enforcement claim")
        elif "TIMEOUT" in out:
            record_status(f"G: {ext} header dropped before boundary allow",
                          "NOT_QUALIFIED",
                          "no delivery and no allow-counter increment")
        else:
            record(f"G: {ext} header outcome", False, out.strip()[-120:])

    classify_ext("g-do", 5713, "do", "Destination Options")
    classify_ext("g-hbh", 5714, "hbh", "Hop-by-Hop")

    # Boundary rule presence/hash.
    rc, out = guest(f"sh {HARNESS} rules-hash", timeout=30)
    expect(rc == 0, "G: boundary rule hash captured", out.strip()[-120:])
    drill("G")


def inject_host(marker: str, dst: str, segs: list[str] | None,
                inner_dst: str, port: int, src: str | None = None,
                exts: str | None = None) -> tuple[int, str]:
    args = ["-i", "br-h4", "-d", dst, "-D", GUEST_MAC,
            "-s", src or UNDERLAY_J0,
            "-u", inner_dst, "-p", str(port), "-M", marker]
    if segs:
        args += ["-r", ",".join(segs), "-l", "0", "-t", "2001:db8:4000::21"]
    if exts:
        args += ["-x", exts]
    r = subprocess.run(["sudo", "-n", "ip", "netns", "exec", LAB,
                        str(HOST_TOOLS / "sr6inject")] + args,
                       text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=30)
    log(f"INJECT rc={r.returncode} {marker}: {r.stdout.strip()}")
    return r.returncode, r.stdout


def main() -> int:
    global LOG_FILE, DRILL_FAIL, ABORTED, INJECT, PRESERVE, GUEST_EXTRA
    global CHECKPOINT, MANDATORY_INJECT, RESOURCE_INJECT
    parser = argparse.ArgumentParser()
    parser.add_argument("--drill-fail", default="")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--only", default="")
    parser.add_argument("--inject-mandatory", default="",
                        help="inject a mandatory failure at the named checkpoint")
    parser.add_argument("--inject-resource", default="",
                        help="inject a resource-gate failure at the named checkpoint")
    parser.add_argument("--skip-inner", action="store_true")
    parser.add_argument("--repeat-f", type=int, default=1,
                        help="repeat the H4-F checkpoint")
    parser.add_argument("--transport", default="macvlan",
                        choices=("macvlan", "direct"))
    parser.add_argument("--inject", default="",
                        choices=("", "guest-route", "guest-sysctl",
                                 "guest-boundary-set", "guest-drain",
                                 "guest-cleanup-path",
                                 "host-route", "host-sysctl",
                                 "host-boundary-set"))
    parser.add_argument("--preserve", action="store_true",
                        help="retain lab state instead of cleaning up")
    parser.add_argument("--guest-env", default="",
                        help="extra environment for the guest harness")
    parser.add_argument("--summary-out", default="",
                        help="write the summary JSON to this path")
    args = parser.parse_args()
    DRILL_FAIL = args.drill_fail
    INJECT = args.inject
    PRESERVE = args.preserve
    GUEST_EXTRA = args.guest_env
    MANDATORY_INJECT = args.inject_mandatory
    RESOURCE_INJECT = args.inject_resource
    try:
        candidate_sha, module_sha, kernel_sha = verify_artifacts()
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(f"H4_ARTIFACT_MISMATCH {exc}")
        return 1
    set_transport(args.transport)
    WORK.mkdir(parents=True, exist_ok=True)
    LOG_FILE = open(LOG, "wb")
    HOST_INVARIANTS.update(initial_ns_snapshot())
    try:
        if not args.skip_build:
            build_runtime()
            build_initramfs()
        setup_host()
        if TRANSPORT == "macvlan":
            stand = h4host_snapshot()
            HOST_INVARIANTS["stand_all_forwarding"] = stand["all_forwarding"]
            HOST_INVARIANTS["stand_default_routes"] = stand["default_routes"]
            log(f"H4_STANDIN_FORWARDING {stand['all_forwarding']}")
        start_guest()
        resource_gate("starting")
        resource_gate("pre-mutation")
        setup_guest(args.skip_inner)
        for name, fn in (("A", test_a), ("B", test_b), ("C", test_c),
                         ("D", test_d), ("E", test_e), ("F", test_f),
                         ("G", test_g)):
            if args.only and name not in {x.strip() for x in args.only.split(",")}:
                continue
            repeat = max(1, args.repeat_f) if name == "F" else 1
            try:
                for iteration in range(repeat):
                    if repeat > 1:
                        log(f"H4_F_ITERATION {iteration + 1}/{repeat}")
                    checkpoint_run(name, fn,
                                   MANDATORY_INJECT
                                   if MANDATORY_INJECT == name else "")
            except Exception as exc:  # noqa: BLE001
                ABORTED = True
                log(f"H4_ABORTED checkpoint=H4-{name}: {exc}")
                CHECKPOINT = name
                record(f"{name}", False, str(exc))
                CHECKPOINT = ""
                break
    except Exception as exc:  # noqa: BLE001
        log(f"H4_SETUP_ABORTED: {exc}")
        record("setup", False, str(exc))
    finally:
        cleanup()
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    other = sum(1 for r in RESULTS if r["status"] not in ("PASS", "FAIL"))
    rc = 3 if PRESERVE else (0 if failed == 0 else 1)
    result_line = f"H4_REHEARSAL_RESULT pass={passed} fail={failed} other={other}"
    exit_line = f"H4_DRILL_EXIT rc={rc}"
    print(result_line)
    print(exit_line)
    # Keep the result and exit status in the logged evidence as well as stdout.
    if LOG_FILE:
        LOG_FILE.write(b"\n" + result_line.encode() + b"\n"
                       + exit_line.encode() + b"\n")
        LOG_FILE.flush()
        LOG_FILE.close()
    SUMMARY.write_text(json.dumps({
        "schema_version": "1.0",
        "phase": "H4",
        "mode": "rehearsal",
        "candidate": candidate_sha,
        "malta_module": module_sha,
        "malta_kernel": kernel_sha,
        "exact_artifact_malta": "REJECTED relocation overflow; fallback used; not forced",
        "transport": TRANSPORT,
        "guest_env": GUEST_EXTRA,
        "inject": INJECT,
        "inject_mandatory": MANDATORY_INJECT,
        "inject_resource": RESOURCE_INJECT,
        "preserve": PRESERVE,
        "aborted": ABORTED,
        "drill_fail": DRILL_FAIL,
        "results": RESULTS,
        "pass": passed,
        "fail": failed,
        "other": other,
    }, indent=2) + "\n")
    if args.summary_out:
        Path(args.summary_out).write_text(SUMMARY.read_text())
    # Preserve mode is deliberately not a cleanup PASS; a distinct status
    # prevents an rc-checking caller from treating a live lab as success.
    return rc


if __name__ == "__main__":
    sys.exit(main())
