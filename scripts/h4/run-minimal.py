#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H4-R1 minimal external-ingress reproduction.

The disposable ``h4min`` lab namespace contains the two bridges, the QEMU
taps and the lab ends of the veths; ``h4src`` and ``h4svc`` are separate
disposable endpoint namespaces.
The host initial namespace is never modified (no route, firewall or forwarding
sysctl change).  QEMU itself runs inside ``h4min`` and its serial console is a
filesystem unix socket.

Stages:

  t0  SR-III-C connected interoperability positive control (known good):
      modern encap -> legacy End.DT6 -> modern receiver, plus the reverse.

  t1  Minimal H4 external ingress: one legacy endpoint, one End.DT6 SID, one
      service table and one receiver.  No boundary policy, no VXLAN.

The same uniquely identifiable datagram is captured at the modern egress, the
legacy ingress, the legacy service egress and the receiver.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / ".work" / "h4" / "minimal"
H3_TREE = REPO / ".work" / "sr-iii-b" / "linux-malta"
INITRAMFS = REPO / ".work" / "h4" / "malta-h4.cpio.gz"
HOST_TOOLS = REPO / ".work" / "h4" / "host-tools"

LAB = "h4min"
SRC = "h4src"
SVC = "h4svc"
SERIAL = WORK / "serial.sock"
LOG_FILE = None
RESULTS: list[dict] = []
SERIAL_SOCK = None
QEMU = None
BUF = b""
SEQ = 0

# Documentation stand-ins.
UL_GUEST = "2001:db8:9000::1"
UL_MODERN = "2001:db8:9000::2"
SID1 = "2001:db8:9001:100::1"
SERVICE = "2001:db8:4000::/64"
SVC1 = "2001:db8:4000::11"
SVC_UL = "2001:db8:4e01::1"
SVC_PEER = "2001:db8:4e01::2"

# SR-III-C positive-control stand-ins.
T0_LEGACY_UL = "2001:db8:aa::2"
T0_MODERN_UL = "2001:db8:aa::1"
T0_SID = "2001:db8:ffff::10"
T0_SID_MODERN = "2001:db8:ffff::20"
T0_SERVICE = "2001:db8:100::1"
T0_SERVICE_REV = "2001:db8:200::1"
T0_INNER_UL = "2001:db8:13::1/64"
T0_INNER_PEER = "2001:db8:13::2/64"


def log(msg: str) -> None:
    print(msg, flush=True)
    if LOG_FILE:
        LOG_FILE.write((msg + "\n").encode())


def record(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append({"test": name, "status": "PASS" if ok else "FAIL",
                    "detail": detail})
    log(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""))


def host(cmd: str, timeout: int = 60):
    return subprocess.run(["sudo", "-n", "sh", "-c", cmd], text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout)


def host_ok(cmd: str, timeout: int = 60) -> bool:
    r = host(cmd, timeout)
    if r.returncode != 0:
        log(f"CMD FAILED rc={r.returncode}: {cmd}\n{r.stdout}")
    return r.returncode == 0


def host_out(cmd: str, timeout: int = 60) -> str:
    return host(cmd, timeout).stdout


def ns(nsname: str, cmd: str, timeout: int = 60):
    return host(f"ip netns exec {nsname} {cmd}", timeout)


def ns_ok(nsname: str, cmd: str, timeout: int = 60) -> bool:
    r = ns(nsname, cmd, timeout)
    if r.returncode != 0:
        log(f"NS {nsname} FAILED rc={r.returncode}: {cmd}\n{r.stdout}")
    return r.returncode == 0


def ns_out(nsname: str, cmd: str, timeout: int = 60) -> str:
    return ns(nsname, cmd, timeout).stdout


# ---------------------------------------------------------------- lifecycle

def lab_cleanup() -> None:
    global QEMU
    if QEMU is not None:
        try:
            QEMU.terminate()
            QEMU.wait(timeout=10)
        except Exception:  # noqa: BLE001
            QEMU.kill()
        QEMU = None
    if SERIAL_SOCK is not None:
        try:
            SERIAL_SOCK.close()
        except OSError:
            pass
    for name in (SRC, SVC, LAB):
        host(f"ip netns del {name} 2>/dev/null || true")
    if SERIAL.exists():
        SERIAL.unlink()


def lab_setup() -> None:
    lab_cleanup()
    WORK.mkdir(parents=True, exist_ok=True)
    for name in (LAB, SRC, SVC):
        if not host_ok(f"ip netns add {name}"):
            raise RuntimeError(f"netns {name}")
        host_ok(f"ip netns exec {name} ip link set lo up")
    cmds = [
        f"ip -n {LAB} link add br0 type bridge",
        f"ip -n {LAB} link set br0 mtu 1430 up",
        f"ip -n {LAB} link add br1 type bridge",
        f"ip -n {LAB} link set br1 mtu 1430 up",
        f"ip -n {LAB} link add v0 type veth peer name v0h",
        f"ip -n {LAB} link set v0 master br0 up",
        f"ip -n {LAB} link set v0h netns {SRC}",
        f"ip -n {SRC} link set v0h mtu 1430 up",
        f"ip -n {LAB} link add s0 type veth peer name s0h",
        f"ip -n {LAB} link set s0 master br1 up",
        f"ip -n {LAB} link set s0h netns {SVC}",
        f"ip -n {SVC} link set s0h mtu 1430 up",
    ]
    for cmd in cmds:
        if not host_ok(cmd):
            raise RuntimeError(f"lab setup: {cmd}")


def start_guest() -> None:
    global QEMU, SERIAL_SOCK
    if not INITRAMFS.exists():
        raise RuntimeError(f"missing initramfs {INITRAMFS}")
    if SERIAL.exists():
        SERIAL.unlink()
    qlog = open(WORK / "qemu.log", "wb")
    QEMU = subprocess.Popen([
        "sudo", "-n", "ip", "netns", "exec", LAB,
        "qemu-system-mipsel", "-M", "malta", "-cpu", "34Kf",
        "-m", "512", "-display", "none", "-no-reboot",
        "-kernel", str(H3_TREE / "vmlinux"),
        "-initrd", str(INITRAMFS),
        "-append", "console=ttyS0 panic=-1 loglevel=6",
        "-netdev", "tap,id=n0,ifname=tap0,script=no,downscript=no",
        "-device", "e1000,netdev=n0",
        "-netdev", "tap,id=n1,ifname=tap1,script=no,downscript=no",
        "-device", "e1000,netdev=n1",
        "-serial", f"unix:{SERIAL},server=on,wait=off",
        "-monitor", "none",
    ], stdout=qlog, stderr=subprocess.STDOUT)
    if not wait_guest_links():
        raise RuntimeError("guest tap links did not appear")
    host_ok(f"ip -n {LAB} link set tap0 master br0 up")
    host_ok(f"ip -n {LAB} link set tap1 master br1 up")
    host_ok(f"ip -n {LAB} link set tap0 mtu 1430")
    host_ok(f"ip -n {LAB} link set tap1 mtu 1430")
    for _ in range(120):
        if SERIAL.exists():
            host_ok(f"chmod 777 {SERIAL}")
        try:
            SERIAL_SOCK = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            SERIAL_SOCK.connect(str(SERIAL))
            break
        except OSError:
            SERIAL_SOCK = None
            time.sleep(0.5)
    if SERIAL_SOCK is None:
        raise RuntimeError("no serial console")
    SERIAL_SOCK.settimeout(0.5)
    out = read_until_literal("H4_READY", timeout=120)
    if "H4_READY" not in out:
        log(out[-3000:])
        raise RuntimeError("guest did not reach H4_READY")
    log("GUEST READY")


def wait_guest_links() -> bool:
    for _ in range(100):
        r = host(f"ip -n {LAB} link show tap0 2>/dev/null && "
                 f"ip -n {LAB} link show tap1 2>/dev/null")
        if r.returncode == 0:
            return True
        time.sleep(0.2)
    return False


def read_until_literal(marker: str, timeout: int = 60) -> str:
    global BUF
    end = time.time() + timeout
    while time.time() < end:
        try:
            data = SERIAL_SOCK.recv(65536)
            if not data:
                break
            BUF += data
        except socket.timeout:
            pass
        if marker.encode() in BUF:
            out = BUF.decode(errors="replace")
            BUF = b""
            return out
    out = BUF.decode(errors="replace")
    BUF = b""
    return out


def guest(cmd: str, timeout: int = 60) -> tuple[int | None, str]:
    global SEQ
    SEQ += 1
    marker = f"QZ{os.getpid()}X{SEQ}"
    SERIAL_SOCK.sendall((cmd + "\n").encode())
    SERIAL_SOCK.sendall((f"echo {marker}$?\n").encode())
    end = time.time() + timeout
    rx = re.compile(re.escape(marker) + r"(\d+)")
    global BUF
    while time.time() < end:
        try:
            data = SERIAL_SOCK.recv(65536)
            if not data:
                break
            BUF += data
        except socket.timeout:
            pass
        m = rx.search(BUF.decode(errors="replace"))
        if m:
            out = BUF.decode(errors="replace")
            BUF = b""
            log(f"GUEST[{int(m.group(1))}]> {cmd}")
            if int(m.group(1)) != 0:
                log(out[-1200:])
            return int(m.group(1)), out
    out = BUF.decode(errors="replace")
    BUF = b""
    log(f"GUEST[timeout]> {cmd}")
    return None, out


def guest_ok(cmd: str, timeout: int = 60) -> bool:
    rc, _ = guest(cmd, timeout)
    return rc == 0


def guest_bg(cmd: str, outfile: str) -> None:
    if not guest_ok(f"{cmd} > {outfile} 2>&1 &"):
        raise RuntimeError(f"background command failed: {cmd}")


def guest_cat(path: str) -> str:
    _, out = guest(f"cat {path} 2>/dev/null")
    return out


# ------------------------------------------------------------------ helpers

def gaddr(dev: str, addr: str) -> None:
    if not guest_ok(f"ip -6 addr add {addr} dev {dev} nodad"):
        raise RuntimeError(f"guest addr {addr} {dev}")


def groute(args: str) -> None:
    if not guest_ok(f"ip -6 route add {args}"):
        raise RuntimeError(f"guest route {args}")


def set_guest_sysctl(path: str, value: str = "1") -> None:
    if not guest_ok(f"echo {value} > {path}"):
        raise RuntimeError(f"guest sysctl {path}")


def host_sniff(nsname: str, iface: str, marker: str, tmo: int = 8,
               count: int = 1):
    return subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", nsname,
         str(HOST_TOOLS / "srv6sniff"), "-i", iface, "-m", marker,
         "-t", str(tmo), "-c", str(count)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def host_recv(nsname: str, port: int, tmo: int = 6):
    return subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", nsname,
         str(HOST_TOOLS / "udp6"), "recv", str(port), str(tmo)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def host_send(nsname: str, dst: str, port: int, marker: str,
              src: str | None = None) -> str:
    cmd = ["sudo", "-n", "ip", "netns", "exec", nsname]
    if src:
        cmd += ["env", f"UDP6_SRC={src}"]
    cmd += [str(HOST_TOOLS / "udp6"), "send", dst, str(port), marker]
    r = subprocess.run(cmd, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=30)
    return r.stdout


HOST_TOOLS_GUEST = "/test"


def stop(proc, timeout: int = 12) -> str:
    try:
        return proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.communicate()[0]


def guest_counter(table: str, chain: str, comment: str) -> int:
    flag = f"-t {table}" if table else ""
    rc, out = guest(f"ip6tables {flag} -L {chain} -v -n")
    for line in out.splitlines():
        if comment in line:
            try:
                return int(line.split()[0])
            except (ValueError, IndexError):
                return -1
    return -1


def dump_trace(label: str, ifaces: list[str]) -> None:
    log(f"TRACE {label}")
    for nsname in (SRC, SVC):
        log(f"TRACE {nsname} routes:\n{ns_out(nsname, 'ip -6 route show table all')}")
        log(f"TRACE {nsname} neigh:\n{ns_out(nsname, 'ip -6 neigh show')}")
    log(f"TRACE lab links:\n{host_out(f'ip -n {LAB} -s link show')}")
    for dev in ifaces:
        log(f"TRACE guest {dev} stats:\n{guest_cat(f'/sys/class/net/{dev}/statistics/rx_packets')}"
            f"{guest_cat(f'/sys/class/net/{dev}/statistics/tx_packets')}")
    log(f"TRACE guest sysctls:\n{guest_cat('/proc/sys/net/ipv6/conf/all/forwarding')}"
        f"{guest_cat('/proc/sys/net/ipv6/conf/eth0/forwarding')}"
        f"{guest_cat('/proc/sys/net/ipv6/conf/eth1/forwarding')}"
        f"{guest_cat('/proc/sys/net/ipv6/conf/all/seg6_enabled')}"
        f"{guest_cat('/proc/sys/net/ipv6/conf/eth0/seg6_enabled')}")
    log(f"TRACE guest routes:\n{guest('ip -6 route show table all')[1]}")
    log(f"TRACE guest neigh:\n{guest('ip -6 neigh show')[1]}")


# ------------------------------------------------------------------- stages

def guest_base(forwarding_devices: list[str]) -> None:
    for dev in ("eth0", "eth1"):
        if not guest_ok(f"ip link set {dev} up"):
            raise RuntimeError(f"guest {dev} up")
        if not guest_ok(f"ip link set {dev} mtu 1430"):
            raise RuntimeError(f"guest {dev} mtu")
    set_guest_sysctl("/proc/sys/net/ipv6/conf/all/forwarding")
    set_guest_sysctl("/proc/sys/net/ipv6/conf/all/seg6_enabled")
    for dev in forwarding_devices:
        set_guest_sysctl(f"/proc/sys/net/ipv6/conf/{dev}/forwarding")
        set_guest_sysctl(f"/proc/sys/net/ipv6/conf/{dev}/seg6_enabled")


def probe_rules(sid: str, service: str) -> None:
    """Observation-only counters; no policy is enforced."""
    guest_ok(f"ip6tables -t mangle -N H4_PROBE")
    guest_ok(f"ip6tables -t mangle -A H4_PROBE -i eth0 -d {sid}/128 "
             f"-m comment --comment probe-outer -j ACCEPT")
    guest_ok(f"ip6tables -t mangle -I PREROUTING 1 -j H4_PROBE")
    guest_ok(f"ip6tables -N H4_PROBE_INNER")
    guest_ok(f"ip6tables -A H4_PROBE_INNER -i eth0 -d {service} "
             f"-m comment --comment probe-inner -j ACCEPT")
    guest_ok(f"ip6tables -I FORWARD 1 -j H4_PROBE_INNER")


def stage_t0() -> bool:
    guest_base(["eth0"])
    gaddr("eth0", T0_LEGACY_UL + "/64")
    gaddr("eth1", T0_INNER_UL)
    groute(f"{T0_SID}/128 encap seg6local action End.DT6 table 100 dev eth0")
    groute(f"{T0_SERVICE}/128 dev eth1 table 100")
    groute(f"{T0_SID_MODERN}/128 via {T0_MODERN_UL} dev eth0")
    groute(f"{T0_SERVICE_REV}/128 encap seg6 mode encap "
           f"segs {T0_SID_MODERN} dev eth0")
    probe_rules(T0_SID, T0_SERVICE)

    if not ns_ok(SRC, f"ip -6 addr add {T0_MODERN_UL}/64 dev v0h nodad"):
        return False
    ns_ok(SRC, f"ip -6 addr add {T0_SERVICE_REV}/128 dev v0h nodad")
    ns_ok(SRC, f"ip -6 route add {T0_SID}/128 via {T0_LEGACY_UL} dev v0h")
    ns_ok(SRC, f"ip -6 route add {T0_SERVICE}/128 encap seg6 mode encap "
               f"segs {T0_SID} dev v0h")
    ns_ok(SRC, f"ip -6 route add {T0_SID_MODERN}/128 encap seg6local "
               f"action End.DT6 table 200 dev v0h")
    ns_ok(SRC, f"ip -6 route add local {T0_SERVICE_REV}/128 dev v0h table 200")
    ns_ok(SRC, "echo 1 > /proc/sys/net/ipv6/conf/all/seg6_enabled")
    ns_ok(SVC, f"ip -6 addr add {T0_INNER_PEER} dev s0h nodad")
    ns_ok(SVC, f"ip -6 addr add {T0_SERVICE}/128 dev s0h nodad")

    marker = "h4-t0"
    outer = host_sniff(SRC, "v0h", marker)
    ingress = None
    recv = host_recv(SVC, 5801, 8)
    time.sleep(1)
    sent = host_send(SRC, T0_SERVICE, 5801, marker, src=T0_MODERN_UL)
    rout = stop(recv)
    cout = stop(outer)
    record("T0 modern sender transmitted", "SENT" in sent, sent.strip()[-120:])
    record("T0 modern->legacy End.DT6 delivery", "RECEIVED" in rout,
           rout.strip()[-160:])
    record("T0 outer SRH captured", "SRH" in cout and f"dst={T0_SID}" in cout,
           cout.strip()[-240:])
    log("T0 outer capture: " + cout.strip()[-600:])

    # Reverse: legacy encap -> modern End.DT6, local delivery in h4src.
    marker = "h4-t0r"
    recv = host_recv(SRC, 5802, 8)
    time.sleep(1)
    rc, sent = guest(f"/test/udp6 send {T0_SERVICE_REV} 5802 {marker}")
    rout = stop(recv)
    record("T0 legacy sender transmitted", rc == 0 and "SENT" in sent,
           sent.strip()[-120:])
    record("T0 legacy->modern End.DT6 delivery", "RECEIVED" in rout,
           rout.strip()[-160:])
    dump_trace("t0", ["eth0", "eth1"])
    return True


def stage_probe() -> bool:
    """Replay the full-harness sysctl order and inspect new-device defaults."""
    guest_ok("ip link set eth0 up")
    guest_ok("ip link set eth1 up")
    _, out = guest("echo P0 default=$(cat /proc/sys/net/ipv6/conf/default/forwarding) "
                   "all=$(cat /proc/sys/net/ipv6/conf/all/forwarding)")
    record("PROBE default/all before", "default=0" in out and "all=0" in out, out[-160:])
    set_guest_sysctl("/proc/sys/net/ipv6/conf/all/forwarding")
    set_guest_sysctl("/proc/sys/net/ipv6/conf/eth0/forwarding")
    set_guest_sysctl("/proc/sys/net/ipv6/conf/all/seg6_enabled")
    set_guest_sysctl("/proc/sys/net/ipv6/conf/eth0/seg6_enabled")
    _, out = guest("echo P1 default=$(cat /proc/sys/net/ipv6/conf/default/forwarding) "
                   "all=$(cat /proc/sys/net/ipv6/conf/all/forwarding) "
                   "eth0=$(cat /proc/sys/net/ipv6/conf/eth0/forwarding)")
    record("PROBE after all=1: default is 1", "default=1" in out, out[-160:])
    record("PROBE after all=1: eth0 is 1", "eth0=1" in out, out[-160:])
    ok = guest_ok("ip link add h4p0 type veth peer name h4p1")
    record("PROBE guest veth creation", ok)
    if ok:
        guest_ok("ip link set h4p0 up")
        guest_ok("ip link set h4p1 up")
        _, out = guest("echo P2 fwd=$(cat /proc/sys/net/ipv6/conf/h4p0/forwarding) "
                       "seg6=$(cat /proc/sys/net/ipv6/conf/h4p0/seg6_enabled)")
        record("PROBE new veth forwarding is 1", "fwd=1" in out, out[-160:])
        record("PROBE new veth seg6_enabled is 0", "seg6=0" in out, out[-160:])
        guest_ok("ip link del h4p0")
    return True


def stage_t1() -> bool:
    guest_base(["eth0", "eth1"])
    gaddr("eth0", UL_GUEST + "/64")
    gaddr("eth1", SVC_UL + "/64")
    groute(f"{SID1}/128 encap seg6local action End.DT6 table 100 dev eth0")
    groute(f"{SERVICE} dev eth1 table 100")
    probe_rules(SID1, SERVICE)

    if not ns_ok(SRC, f"ip -6 addr add {UL_MODERN}/64 dev v0h nodad"):
        return False
    ns_ok(SRC, f"ip -6 route add {SID1}/128 via {UL_GUEST} dev v0h")
    ns_ok(SRC, f"ip -6 route add {SERVICE} encap seg6 mode encap "
               f"segs {SID1} dev v0h")
    ns_ok(SRC, "echo 1 > /proc/sys/net/ipv6/conf/all/seg6_enabled")
    ns_ok(SVC, f"ip -6 addr add {SVC_PEER}/64 dev s0h nodad")
    ns_ok(SVC, f"ip -6 addr add {SVC1}/128 dev s0h nodad")

    marker = "h4-t1"
    outer = host_sniff(SRC, "v0h", marker)
    ingress = host_sniff(LAB, "tap0", marker)
    egress = host_sniff(SVC, "s0h", marker)
    recv = host_recv(SVC, 5811, 8)
    time.sleep(1)
    sent = host_send(SRC, SVC1, 5811, marker, src=UL_MODERN)
    rout = stop(recv)
    cout = stop(outer)
    cin = stop(ingress)
    ceg = stop(egress)
    record("T1 modern sender transmitted", "SENT" in sent, sent.strip()[-120:])
    record("T1 outer packet at modern egress", "SRH" in cout and f"dst={SID1}" in cout,
           cout.strip()[-240:])
    record("T1 outer packet at legacy ingress", "SRH" in cin,
           cin.strip()[-240:])
    record("T1 decapsulated packet at service egress", "INNER_UDP" in ceg,
           ceg.strip()[-240:])
    record("T1 UDP delivered to service workload", "RECEIVED" in rout,
           rout.strip()[-160:])
    pr = guest_counter("mangle", "H4_PROBE", "probe-outer")
    fw = guest_counter("", "H4_PROBE_INNER", "probe-inner")
    record("T1 legacy PREROUTING counter", pr > 0, str(pr))
    record("T1 legacy inner FORWARD counter", fw > 0, str(fw))
    log("T1 captures: outer=" + cout.strip()[-500:]
        + " ingress=" + cin.strip()[-400:]
        + " egress=" + ceg.strip()[-400:])
    dump_trace("t1", ["eth0", "eth1"])
    return True


def main() -> int:
    global LOG_FILE
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", default="t1", choices=("t0", "t1", "probe"))
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    LOG_FILE = open(WORK / f"{args.stage}.log", "wb")
    lab_setup()
    ok = False
    try:
        start_guest()
        if args.stage == "t0":
            ok = stage_t0()
        elif args.stage == "probe":
            ok = stage_probe()
        else:
            ok = stage_t1()
    except Exception as exc:  # noqa: BLE001
        log(f"MINIMAL_ABORTED: {exc}")
        record(args.stage, False, str(exc))
    finally:
        lab_cleanup()
    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    log(f"MINIMAL_RESULT stage={args.stage} pass={passed} fail={failed}")
    if LOG_FILE:
        LOG_FILE.close()
    (WORK / f"{args.stage}.json").write_text(json.dumps({
        "stage": args.stage, "results": RESULTS,
        "pass": passed, "fail": failed}, indent=2) + "\n")
    return 0 if ok and failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
