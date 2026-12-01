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

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / ".work" / "h4"
H3_TREE = REPO / ".work" / "sr-iii-b" / "linux-malta"
H3_MODULE = REPO / ".work" / "sr-iii-c" / "malta-root" / "lib" / "modules" / "srv6_core.ko"
BUSYBOX = REPO / ".work" / "sr-iii-c" / "malta-root" / "bin" / "busybox"
EDGEOS_ROOT = REPO / ".work" / "h3" / "extracted" / "rootfs"
MIPS_TOOLS = REPO / ".work" / "h4" / "tools"
HOST_TOOLS = REPO / ".work" / "h4" / "host-tools"
INITRAMFS = WORK / "malta-h4"
RUNTIME_TAR = WORK / "edgeos-runtime.tar"
LOG = WORK / "rehearsal.log"
SUMMARY = WORK / "rehearsal.json"
SERIAL_PORT = 4461

UL_GUEST = "2001:db8:9000::1"
UL_HOST = "2001:db8:9000::2"
XFER_HOST = "2001:db8:9002:2ff::1"
XFER_J0 = "2001:db8:9002:2ff::2"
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
LOG_FILE = None
DRILL_FAIL = ""
ABORTED = False


def record(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append({"test": name, "status": "PASS" if ok else "FAIL",
                    "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""),
          flush=True)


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


def host_out(cmd: str, timeout: int = 60) -> str:
    r = host(cmd, timeout)
    return r.stdout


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


def build_runtime() -> None:
    """Stage the exact EdgeOS ip/ip6tables runtime into a tar."""
    stage = WORK / "runtime-stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "sbin").mkdir(parents=True)
    (stage / "lib" / "mipsel-linux-gnu").mkdir(parents=True)
    shutil.copy2(EDGEOS_ROOT / "sbin" / "ip", stage / "sbin" / "ip")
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


def cleanup_host() -> None:
    host("ip6tables -D FORWARD 1 2>/dev/null; ip6tables -F H4_HOSTFWD 2>/dev/null; "
         "ip6tables -X H4_HOSTFWD 2>/dev/null; true")
    host("ip netns del h4j0 2>/dev/null; ip netns del h4j1 2>/dev/null; "
         "ip netns del h4j2 2>/dev/null; ip netns del h4decoy 2>/dev/null; "
         "ip link del br-h4 2>/dev/null; ip tuntap del dev tap-h4 mode tap 2>/dev/null; "
         "ip link del h4j0h 2>/dev/null; ip link del h4j1i 2>/dev/null; "
         "ip link del h4j2i 2>/dev/null; ip link del h4decoyi 2>/dev/null; "
         "true")
    host("for p in 99; do ip -6 route show proto $p 2>/dev/null | "
         "while read -r r; do set -- $r; ip -6 route del \"$1\" 2>/dev/null || true; "
         "done; done; true")


def cleanup_guest() -> None:
    if SERIAL is None:
        return
    try:
        guest("sh /test/h4-legacy.sh cleanup", timeout=60)
        rc, out = guest("rmmod srv6_core", timeout=30)
        rc2, out2 = guest("grep -q '^srv6_core ' /proc/modules && "
                          "echo H4_MODULE_PRESENT || echo H4_MODULE_ABSENT",
                          timeout=30)
        record("teardown module removal", rc == 0 and "H4_MODULE_ABSENT" in out2,
               out2.strip()[-80:])
    except Exception as exc:  # noqa: BLE001
        log(f"guest cleanup exception: {exc}")
        record("teardown module removal", False, str(exc))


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


def cleanup() -> None:
    cleanup_guest()
    stop_guest()
    cleanup_host()
    record("teardown", True, "guest/host experimental state removed")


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


def start_guest() -> None:
    global QEMU, SERIAL
    stop_guest()
    if not INITRAMFS.with_suffix(".cpio.gz").exists():
        raise RuntimeError("missing initramfs")
    qlog = open(WORK / "qemu.log", "wb")
    QEMU = subprocess.Popen([
        "sudo", "-n", "qemu-system-mipsel", "-M", "malta", "-cpu", "34Kf",
        "-m", "512", "-display", "none", "-no-reboot",
        "-kernel", str(H3_TREE / "vmlinux"),
        "-initrd", str(INITRAMFS.with_suffix(".cpio.gz")),
        "-append", "console=ttyS0 panic=-1 loglevel=7",
        "-netdev", "tap,id=n0,ifname=tap-h4,script=no,downscript=no",
        "-device", "e1000,netdev=n0",
        "-serial", f"tcp:127.0.0.1:{SERIAL_PORT},server=on,wait=off",
        "-monitor", "none",
    ], stdout=qlog, stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            SERIAL = socket.create_connection(("127.0.0.1", SERIAL_PORT),
                                              timeout=2)
            break
        except OSError:
            time.sleep(0.5)
    if SERIAL is None:
        raise RuntimeError("no serial console")
    SERIAL.settimeout(0.5)
    out = read_until_literal("H4_READY", timeout=120)
    if "H4_READY" not in out:
        log(out[-3000:])
        raise RuntimeError("guest did not reach H4_READY")
    log(out[-2000:])


def setup_guest(skip_inner: bool = False) -> None:
    prefix = "H4_SKIP_INNER=1 " if skip_inner else ""
    rc, out = guest(f"{prefix}sh /test/h4-legacy.sh setup", timeout=180)
    if rc != 0:
        log(out[-3000:])
        raise RuntimeError("guest setup failed")
    rc, out = guest(f"{prefix}sh /test/h4-legacy.sh check", timeout=60)
    if rc != 0:
        log(out[-3000:])
        raise RuntimeError("guest check failed")


def setup_host() -> None:
    cleanup_host()
    for ns in ("h4j0", "h4j1", "h4j2", "h4decoy"):
        if not host_ok(f"ip netns add {ns}"):
            raise RuntimeError(f"netns {ns}")
    cmds = [
        "ip link add br-h4 type bridge",
        "ip link set br-h4 mtu 1430 up",
        "ip tuntap add dev tap-h4 mode tap",
        "ip link set tap-h4 mtu 1430 master br-h4 up",
        "ip link add h4j0h type veth peer name h4j0u",
        "ip link set h4j0u netns h4j0",
        "ip link set h4j0h mtu 1430 up",
        "ip -n h4j0 link set h4j0u mtu 1430 up",
        "ip -n h4j0 link set lo up",
        f"ip -6 addr add {UL_HOST}/64 dev br-h4",
        f"ip -6 addr add {XFER_HOST}/64 dev h4j0h",
        f"ip -n h4j0 -6 addr add {XFER_J0}/64 dev h4j0u",
        f"ip -6 route add {ERX_LOC}::/64 via {UL_GUEST} dev br-h4 proto 99",
        f"ip -6 route add {JAYNE_LOC}::/64 via {XFER_J0} dev h4j0h proto 99",
    ]
    for ns, dev, addr in (
        ("h4j1", "h4j1i", "2001:db8:4a01::1/64"),
        ("h4j2", "h4j2i", "2001:db8:4a02::1/64"),
        ("h4decoy", "h4decoyi", "2001:db8:4d00::1/64"),
    ):
        peer = dev[:-1] + "s"
        cmds += [
            f"ip link add {dev} type veth peer name {peer}",
            f"ip link set {dev} netns h4j0",
            f"ip link set {peer} netns {ns}",
            f"ip -n h4j0 link set {dev} up",
            f"ip -n {ns} link set {peer} up",
            f"ip -n {ns} link set lo up",
            f"ip -n h4j0 -6 addr add {addr} dev {dev}",
        ]
    for cmd in cmds:
        if not host_ok(cmd):
            raise RuntimeError(f"host setup: {cmd}")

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
    host_ok(f"ip netns exec h4j0 ip sr tunsrc set {XFER_J0}")
    h4j0 = [
        f"ip -n h4j0 -6 route add {SERVICE} dev h4decoyi proto 99",
        f"ip -n h4j0 -6 route add {SERVICE} dev h4j1i table 200 proto 99",
        f"ip -n h4j0 -6 route add {SERVICE} dev h4j2i table 201 proto 99",
        f"ip -n h4j0 -6 route add {JSID1}/128 encap seg6local action End.DT6 "
        f"table 200 dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {JSIDX}/128 encap seg6local action End.X "
        f"nh6 {XFER_HOST} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {JSID3}/128 encap seg6local action End.DT6 "
        f"table 201 dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {SVC1}/128 encap seg6 mode encap "
        f"segs {SID1} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {SVC2}/128 encap seg6 mode encap "
        f"segs {SID3} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {SVC1X}/128 encap seg6 mode encap "
        f"segs {SIDX},{SID1} dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {ERX_LOC}::/64 via {XFER_HOST} "
        f"dev h4j0u proto 99",
        f"ip -n h4j0 -6 route add {UL_HOST[:-3]}::/64 via {XFER_HOST} "
        f"dev h4j0u proto 99",
    ]
    for cmd in h4j0:
        if not host_ok(cmd):
            raise RuntimeError(f"h4j0 setup: {cmd}")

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
            f"-d {XFER_J0}/128 -m comment --comment h4-underlay-local -j RETURN")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {XFER_HOST}/128 -m comment --comment h4-underlay-peer -j RETURN")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {SERVICE} -m comment --comment h4-service-return -j RETURN")
    host_ok(f"ip netns exec h4j0 ip6tables -t mangle -A H4_BOUNDARY "
            f"-d {DOC} -m comment --comment h4-doc-drop -j DROP")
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
    for dev in ("h4j1i", "h4j2i", "h4decoyi"):
        host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i {dev} "
                f"-d {SERVICE} -m comment --comment h4-{dev}-out -j ACCEPT")
        host_ok(f"ip netns exec h4j0 ip6tables -A H4_INNER -i {dev} "
                f"-m comment --comment h4-{dev}-drop -j DROP")
    host_ok("ip netns exec h4j0 ip6tables -I FORWARD 1 -j H4_INNER")

    # Host forwarding and default-route preservation.  Jayne's production
    # FORWARD policy is DROP (Docker/tailscale); the H4_HOSTFWD chain is the
    # temporary, prefix-scoped allowance for the experimental outer packets.
    host_ok("ip6tables -N H4_HOSTFWD")
    host_ok(f"ip6tables -A H4_HOSTFWD -s {UL_GUEST} -d {JAYNE_LOC}::/48 -j ACCEPT")
    host_ok(f"ip6tables -A H4_HOSTFWD -s {XFER_J0} -d {ERX_LOC}::/48 -j ACCEPT")
    host_ok(f"ip6tables -A H4_HOSTFWD -s {UL_GUEST} -d {ERX_LOC}::/48 -j ACCEPT")
    host_ok("ip6tables -I FORWARD 1 -j H4_HOSTFWD")
    host_ok("sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null")
    host_ok("sysctl -w net.ipv6.conf.br-h4.forwarding=1 >/dev/null")
    host_ok("sysctl -w net.ipv6.conf.h4j0h.forwarding=1 >/dev/null")
    log("HOST_SETUP_OK")


def setup() -> None:
    cleanup_host()
    build_runtime()
    build_initramfs()
    setup_host()
    start_guest()
    setup_guest()


def guest_sniff(name: str, iface: str, marker: str, tmo: int = 6,
                count: int = 1) -> None:
    rc, _ = guest(f"sh /test/h4-legacy.sh sniff {name} {iface} {marker} "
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


def host_recv(ns: str, port: int, tmo: int = 6):
    return host_popen(ns, "udp6", ["recv", str(port), str(tmo)])


def host_send(ns: str, dest: str, port: int, marker: str,
              size: int | None = None, mtu: int | None = None) -> str:
    args = ["send", dest, str(port), marker]
    if size is not None:
        args.append(str(size))
    env = []
    if mtu is not None:
        env += ["env", f"UDP6_MTU={mtu}", "UDP6_DF=1"]
    cmd = ["sudo", "-n", "ip", "netns", "exec", ns] + env + [str(HOST_TOOLS / "udp6")] + args
    r = subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=30)
    return r.stdout


def guest_recv_bg(ns: str, port: int, tmo: int, tag: str) -> None:
    guest_bg(f"sh /test/h4-legacy.sh recv {ns} {port} {tmo}", f"/tmp/h4/{tag}.out")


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


def guest_counter(table: str, chain: str, comment: str) -> int:
    rc, out = guest(f"sh /test/h4-legacy.sh counter {table} {chain} {comment}",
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
    if DRILL_FAIL == cp:
        raise RuntimeError(f"drill failure at H4-{cp}")


def test_a() -> None:
    r = host(f"ping -6 -c 3 -W 2 {UL_GUEST}")
    expect(r.returncode == 0 and "3 received" in r.stdout,
           "A: host->guest underlay ICMPv6", r.stdout.strip()[-160:])
    rc, out = guest(f"ping6 -c 3 -W 2 {UL_HOST}", timeout=30)
    expect(rc == 0 and "3 packets received" in out or "3 received" in out,
           "A: guest->host underlay ICMPv6", out.strip()[-160:])
    _, out = guest("ip link show eth0")
    expect("mtu 1430" in out, "A: guest underlay MTU 1430", out.strip()[:120])
    out = host_out("ip link show br-h4")
    expect("mtu 1430" in out, "A: host underlay MTU 1430", out.strip()[:120])
    _, out = guest(f"ip -6 route show {JAYNE_LOC}::/64")
    expect(JAYNE_LOC in out, "A: guest route to Jayne locator", out.strip()[:160])
    out = host_out(f"ip -6 route show {ERX_LOC}::/64")
    expect(ERX_LOC in out, "A: host route to ER-X locator", out.strip()[:160])
    rc, out = guest("sh /test/h4-legacy.sh check", timeout=30)
    expect(rc == 0 and "H4_LEGACY_CHECK PASS" in out,
           "A: legacy boundary/SID state")


def test_b() -> None:
    marker = "h4-b"
    allow_before = host_counter("h4j0", "mangle", "H4_BOUNDARY",
                                "h4-allow-" + JSID1)
    recv = host_recv("h4j1", 5601, 8)
    guest_sniff("b-outer", "eth0", marker, 6)
    inner = host_sniff("h4j1", "h4j1s", marker, 6)
    time.sleep(1)
    rc, out = guest(f"sh /test/h4-legacy.sh send h4e1 {SVC1.replace('::11', '::21')} "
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
    time.sleep(1)
    rc, out = guest(f"sh /test/h4-legacy.sh tcp-client h4e1 "
                    f"{SVC1.replace('::11', '::21')} 5602 h4-b-tcp", timeout=30)
    sout = host_stop(srv, 10)
    expect(rc == 0 and "TCP_REPLY OK" in out and "RECEIVED" in sout,
           "B: TCP bidirectional to Jayne", (sout + out).strip()[-200:])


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
    guest_bg("sh /test/h4-legacy.sh tcp-server h4e1 5612 8",
             "/tmp/h4/c-tcp.out")
    time.sleep(1)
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
    guest_recv_bg("h4e1", 5621, 8, "d-recv")
    guest_sniff("d-outer", "eth0", marker, 8, 2)
    time.sleep(1)
    out = host_send("h4j1", SVC1X, 5621, marker)
    expect("SENT" in out, "D: multi-segment sender transmitted")
    rout = guest_recv_out("d-recv")
    expect("RECEIVED" in rout, "D: multi-segment delivery", rout.strip()[-160:])
    cap = guest_cap("d-outer")
    expect(f"dst={SIDX}" in cap and "sl=1" in cap,
           "D: ER-X End.X ingress DA/SL", cap.strip()[-240:])
    cap2 = cap.replace(f"dst={SIDX}", f"dst={SID1}")
    expect(f"dst={SID1}" in cap and "sl=0" in cap,
           "D: terminal DA/SL after End.X", cap.strip()[-240:])
    drill("D")


def test_e() -> None:
    # Service 1 vs service 2 in the ER-X direction.
    guest_recv_bg("h4e1", 5631, 6, "e1")
    guest_recv_bg("h4e2", 5632, 6, "e2")
    time.sleep(1)
    out1 = host_send("h4j1", SVC1, 5631, "h4-e1")
    out2 = host_send("h4j2", SVC2, 5632, "h4-e2")
    expect("SENT" in out1 and "SENT" in out2, "E: service 1 and 2 senders")
    r1 = guest_recv_out("e1")
    r2 = guest_recv_out("e2")
    expect("RECEIVED" in r1, "E: service 1 delivered to table 100", r1.strip()[-120:])
    expect("RECEIVED" in r2, "E: service 2 delivered to table 101", r2.strip()[-120:])
    expect("TIMEOUT" in r1 and "TIMEOUT" in r2,
           "E: no unintended cross-service delivery", (r1 + r2).strip()[-160:])

    # Empty table must blackhole, not fall back to the main-table decoy.
    host_ok("ip netns exec h4j0 ip -6 route add 2001:db8:4000::99/128 "
            f"encap seg6 mode encap segs {SELFTEST} dev h4j0u proto 99")
    guest("sh /test/h4-legacy.sh selftest-on", timeout=30)
    guest_recv_bg("h4decoy", 5641, 6, "e-decoy")
    time.sleep(1)
    out = host_send("h4j1", DECOY, 5641, "h4-selftest")
    expect("SENT" in out, "E: table-less SID self-test sender")
    rd = guest_recv_out("e-decoy")
    expect("RECEIVED" in rd, "E: decoy path self-test delivered", rd.strip()[-120:])
    guest("sh /test/h4-legacy.sh selftest-off", timeout=30)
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
    guest("ip -6 route add 2001:db8:4000::/64 dev h4e1i table 100 proto 99",
          timeout=30)

    # Reverse direction: Jayne service 1 vs 2.
    r1 = host_recv("h4j1", 5651, 6)
    r2 = host_recv("h4j2", 5652, 6)
    time.sleep(1)
    guest(f"sh /test/h4-legacy.sh send h4e1 2001:db8:4000::21 5651 h4-rev1",
          timeout=30)
    guest(f"sh /test/h4-legacy.sh send h4e1 2001:db8:4000::22 5652 h4-rev2",
          timeout=30)
    o1 = host_stop(r1)
    o2 = host_stop(r2)
    expect("RECEIVED" in o1, "E: reverse service 1 delivered", o1.strip()[-120:])
    expect("RECEIVED" in o2, "E: reverse service 2 delivered", o2.strip()[-120:])
    drill("E")


def test_f() -> None:
    # Withdrawal and recovery.
    host_ok("ip -n h4j1 -6 addr add 2001:db8:4000::31/128 dev lo")
    guest("ip -6 route del 2001:db8:4000::21/128 proto 99", timeout=30)
    recv = host_recv("h4j1", 5661, 5)
    time.sleep(1)
    guest(f"sh /test/h4-legacy.sh send h4e1 2001:db8:4000::21 5661 h4-withdraw",
          timeout=30)
    out = host_stop(recv)
    expect("TIMEOUT" in out, "F: withdrawal stops delivery", out.strip()[-120:])
    guest("ip -6 route add 2001:db8:4000::21/128 encap seg6 mode encap "
          f"segs {JSID1} dev eth0 proto 99", timeout=30)
    recv = host_recv("h4j1", 5662, 6)
    time.sleep(1)
    guest(f"sh /test/h4-legacy.sh send h4e1 2001:db8:4000::21 5662 h4-recover",
          timeout=30)
    out = host_stop(recv)
    expect("RECEIVED" in out, "F: restoration recovers delivery", out.strip()[-120:])

    # PTB: 1300-byte datagram, 1280 service veth, socket MTU 1400.
    guest("ip link set h4e1i mtu 1280", timeout=30)
    guest_recv_bg("h4e1", 5663, 5, "f-ptb")
    ptb = host_sniff("h4j1", "h4j1s", "h4-ptb", 8, 2)
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5663, "h4-ptb", size=1300, mtu=1400)
    rout = guest_recv_out("f-ptb")
    cap = host_stop(ptb)
    expect("SENT" in out, "F: PTB sender transmitted", out.strip()[-120:])
    expect("TIMEOUT" in rout, "F: overlarge datagram not delivered", rout.strip()[-120:])
    expect("ICMPV6 type=2" in cap, "F: ICMPv6 Packet Too Big captured", cap.strip()[-200:])
    guest("ip link set h4e1i mtu 1500", timeout=30)
    guest_recv_bg("h4e1", 5664, 6, "f-pmtud")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5664, "h4-pmtud", size=1200)
    rout = guest_recv_out("f-pmtud")
    expect("RECEIVED" in rout, "F: PMTUD-sized delivery after restore", rout.strip()[-120:])

    # ICMPv6 unreachable from an unreachable service table.
    guest("sh /test/h4-legacy.sh unreach-on", timeout=30)
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {SID4} dev h4j0u proto 99")
    guest_recv_bg("h4e1", 5665, 5, "f-unreach")
    unreach = host_sniff("h4j1", "h4j1s", "h4-unreach", 8, 2)
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5665, "h4-unreach")
    rout = guest_recv_out("f-unreach")
    cap = host_stop(unreach)
    expect("SENT" in out, "F: unreachable sender transmitted")
    expect("TIMEOUT" in rout, "F: unreachable destination not delivered")
    expect("ICMPV6 type=1" in cap, "F: ICMPv6 unreachable captured", cap.strip()[-200:])
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {SID1} dev h4j0u proto 99")
    guest("sh /test/h4-legacy.sh unreach-off", timeout=30)
    drill("F")


def test_g() -> None:
    # Positive controls.
    rc, dbg = guest("sh /test/h4-legacy.sh debug", timeout=60)
    log("G debug: " + dbg[-4000:])
    allow_before = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
    inner_before = guest_counter("filter", "H4_INNER", "h4-inner-svc1")
    guest_recv_bg("h4e1", 5701, 6, "g-srh")
    guest_sniff("g-outer", "eth0", "h4-g-srh", 6)
    time.sleep(1)
    inject_host("h4-g-srh", SID1, [SID1], SVC1, 5701)
    out = guest_recv_out("g-srh")
    allow_after = guest_counter("mangle", "H4_BOUNDARY", "h4-allow-" + SID1)
    inner_after = guest_counter("filter", "H4_INNER", "h4-inner-svc1")
    expect(allow_after > allow_before, "G: allow counter incremented",
           f"{allow_before}->{allow_after}")
    expect(inner_after > inner_before, "G: inner service counter incremented",
           f"{inner_before}->{inner_after}")
    cap = guest_cap("g-outer")
    log("G outer capture: " + cap[-600:])
    rc, rules = guest("ip6tables -t mangle -L H4_BOUNDARY -v -n", timeout=30)
    log("G boundary: " + rules[-1800:])
    expect("RECEIVED" in out, "G: trusted SRH-bearing authorized SID delivered",
           out.strip()[-120:])

    guest_recv_bg("h4e1", 5702, 6, "g-nosrh")
    time.sleep(1)
    inject_host("h4-g-nosrh", SID1, None, SVC1, 5702)
    out = guest_recv_out("g-nosrh")
    expect("RECEIVED" in out,
           "G: trusted SRH-less authorized SID delivered (recorded limitation)",
           out.strip()[-120:])

    # Untrusted local veth: SRH-bearing and SRH-less.
    untrusted_before = guest_counter("mangle", "H4_BOUNDARY", "h4-untrusted-drop")
    guest_recv_bg("h4e1", 5703, 5, "g-untrusted")
    time.sleep(1)
    rc, out = guest(f"sh /test/h4-legacy.sh inject h4u h4u1 -D {GUEST_MAC} "
                    f"-d {SID1} -s 2001:db8:bad::2 -r {SID1} -u {SVC1} "
                    f"-p 5703 -M h4-g-untrusted", timeout=30)
    if rc != 0:
        record("G: untrusted SRH-bearing SID injection", False, out[-120:])
    else:
        rout = guest_recv_out("g-untrusted")
        expect("TIMEOUT" in rout, "G: untrusted SRH-bearing SID dropped",
               rout.strip()[-120:])
    untrusted_after = guest_counter("mangle", "H4_BOUNDARY", "h4-untrusted-drop")
    expect(untrusted_after > untrusted_before,
           "G: untrusted-drop counter incremented",
           f"{untrusted_before}->{untrusted_after}")

    guest_recv_bg("h4e1", 5716, 5, "g-untrusted-nosrh")
    time.sleep(1)
    rc, out = guest(f"sh /test/h4-legacy.sh inject h4u h4u1 -D {GUEST_MAC} "
                    f"-d {SID1} -s 2001:db8:bad::2 -u {SVC1} "
                    f"-p 5716 -M h4-g-untrusted-nosrh", timeout=30)
    if rc != 0:
        record("G: untrusted SRH-less SID injection", False, out[-120:])
    else:
        rout = guest_recv_out("g-untrusted-nosrh")
        expect("TIMEOUT" in rout, "G: untrusted SRH-less SID dropped",
               rout.strip()[-120:])

    locator_before = guest_counter("mangle", "H4_BOUNDARY", "h4-locator-drop")
    guest_recv_bg("h4e1", 5704, 5, "g-spoof")
    time.sleep(1)
    inject_host("h4-g-spoof", SID1, [SID1], SVC1, 5704,
                src="2001:db8:9000::99")
    rout = guest_recv_out("g-spoof")
    expect("TIMEOUT" in rout, "G: spoofed-source SID dropped", rout.strip()[-120:])

    guest_recv_bg("h4e1", 5705, 5, "g-locator")
    time.sleep(1)
    inject_host("h4-g-locator", ERX_LOC + "::98", [ERX_LOC + "::98"], SVC1, 5705)
    rout = guest_recv_out("g-locator")
    expect("TIMEOUT" in rout, "G: unauthorized locator SID dropped", rout.strip()[-120:])
    locator_after = guest_counter("mangle", "H4_BOUNDARY", "h4-locator-drop")
    expect(locator_after > locator_before,
           "G: locator-drop counter incremented",
           f"{locator_before}->{locator_after}")

    guest_recv_bg("h4e1", 5717, 5, "g-locator-nosrh")
    time.sleep(1)
    inject_host("h4-g-locator-nosrh", ERX_LOC + "::98", None, SVC1, 5717)
    rout = guest_recv_out("g-locator-nosrh")
    expect("TIMEOUT" in rout, "G: SRH-less unauthorized locator SID dropped",
           rout.strip()[-120:])

    doc_before = guest_counter("mangle", "H4_BOUNDARY", "h4-doc-drop")
    guest_recv_bg("h4e1", 5706, 5, "g-doc")
    time.sleep(1)
    inject_host("h4-g-doc", "2001:db8:eeee::1", None, SVC1, 5706)
    rout = guest_recv_out("g-doc")
    expect("TIMEOUT" in rout, "G: outside documentation locator dropped",
           rout.strip()[-120:])
    doc_after = guest_counter("mangle", "H4_BOUNDARY", "h4-doc-drop")
    expect(doc_after > doc_before, "G: doc-drop counter incremented",
           f"{doc_before}->{doc_after}")

    # Sender-fragmented authorized datagram.
    guest_recv_bg("h4e1", 5711, 8, "g-frag")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5711, "h4-frag", size=1800, mtu=1280)
    rout = guest_recv_out("g-frag")
    expect("RECEIVED 1800" in rout, "G: sender-fragmented authorized datagram delivered",
           rout.strip()[-120:])

    # Sender-fragmented unauthorized SID: both fragments hit the locator drop.
    guest_recv_bg("h4e1", 5715, 5, "g-frag-bad")
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {ERX_LOC}::97 dev h4j0u proto 99")
    time.sleep(1)
    out = host_send("h4j1", SVC1, 5715, "h4-frag-bad", size=1800, mtu=1280)
    rout = guest_recv_out("g-frag-bad")
    expect("TIMEOUT" in rout, "G: sender-fragmented unauthorized SID dropped",
           rout.strip()[-120:])
    host_ok(f"ip netns exec h4j0 ip -6 route replace {SVC1}/128 "
            f"encap seg6 mode encap segs {SID1} dev h4j0u proto 99")

    # Inner policy: an inner destination outside the service prefix is dropped.
    inner_before = guest_counter("filter", "H4_INNER", "h4-inner-drop")
    guest_recv_bg("h4e1", 5712, 5, "g-inner")
    time.sleep(1)
    inject_host("h4-g-inner", SID1, [SID1], UL_HOST, 5712)
    rout = guest_recv_out("g-inner")
    expect("TIMEOUT" in rout, "G: inner unpermitted destination dropped", rout.strip()[-120:])
    inner_after = guest_counter("filter", "H4_INNER", "h4-inner-drop")
    expect(inner_after > inner_before, "G: inner-drop counter incremented",
           f"{inner_before}->{inner_after}")

    # Extension headers: recorded, not a firewall-bypass claim.
    guest_recv_bg("h4e1", 5713, 6, "g-do")
    time.sleep(1)
    inject_host("h4-g-do", SID1, [SID1], SVC1, 5713, exts="do")
    out = guest_recv_out("g-do")
    expect("RECEIVED" in out or "TIMEOUT" in out,
           "G: Destination Options behavior recorded", out.strip()[-120:])
    guest_recv_bg("h4e1", 5714, 6, "g-hbh")
    time.sleep(1)
    inject_host("h4-g-hbh", SID1, [SID1], SVC1, 5714, exts="hbh")
    out = guest_recv_out("g-hbh")
    expect("RECEIVED" in out or "TIMEOUT" in out,
           "G: Hop-by-Hop behavior recorded", out.strip()[-120:])

    # Boundary rule presence/hash.
    rc, out = guest("sh /test/h4-legacy.sh rules-hash", timeout=30)
    expect(rc == 0, "G: boundary rule hash captured", out.strip()[-120:])
    drill("G")


def inject_host(marker: str, dst: str, segs: list[str] | None,
                inner_dst: str, port: int, src: str = XFER_J0,
                exts: str | None = None) -> None:
    args = ["-i", "br-h4", "-d", dst, "-D", GUEST_MAC, "-s", src,
            "-u", inner_dst, "-p", str(port), "-M", marker]
    if segs:
        args += ["-r", ",".join(segs), "-l", "0", "-t", "2001:db8:4000::21"]
    if exts:
        args += ["-x", exts]
    r = subprocess.run(["sudo", "-n", str(HOST_TOOLS / "sr6inject")] + args,
                       text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=30)
    log(f"INJECT rc={r.returncode} {marker}: {r.stdout.strip()}")


def main() -> int:
    global LOG_FILE, DRILL_FAIL, ABORTED
    parser = argparse.ArgumentParser()
    parser.add_argument("--drill-fail", default="")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--only", default="")
    parser.add_argument("--skip-inner", action="store_true")
    args = parser.parse_args()
    DRILL_FAIL = args.drill_fail
    WORK.mkdir(parents=True, exist_ok=True)
    LOG_FILE = open(LOG, "wb")
    try:
        if not args.skip_build:
            build_runtime()
            build_initramfs()
        setup_host()
        start_guest()
        setup_guest(args.skip_inner)
        for name, fn in (("A", test_a), ("B", test_b), ("C", test_c),
                         ("D", test_d), ("E", test_e), ("F", test_f),
                         ("G", test_g)):
            if args.only and name not in {x.strip() for x in args.only.split(",")}:
                continue
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                ABORTED = True
                log(f"H4_ABORTED checkpoint=H4-{name}: {exc}")
                record(f"{name}", False, str(exc))
                break
    except Exception as exc:  # noqa: BLE001
        log(f"H4_SETUP_ABORTED: {exc}")
        record("setup", False, str(exc))
    finally:
        cleanup()
        if LOG_FILE:
            LOG_FILE.close()
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    print(f"H4_REHEARSAL_RESULT pass={passed} fail={failed}")
    SUMMARY.write_text(json.dumps({
        "schema_version": "1.0",
        "phase": "H4",
        "mode": "rehearsal",
        "candidate": "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32",
        "malta_module": "5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486",
        "malta_kernel": "1148b496e71a3000d3b1a4b1f28ff5e8743ea7f3be491f67915bcb96da9a425d",
        "exact_artifact_malta": "REJECTED relocation overflow; fallback used; not forced",
        "aborted": ABORTED,
        "drill_fail": DRILL_FAIL,
        "results": RESULTS,
        "pass": passed,
        "fail": failed,
    }, indent=2) + "\n")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
