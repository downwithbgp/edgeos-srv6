#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""SR-III-C Malta forwarding and legacy/modern interoperability driver.

Topology:

    host netns hsrc --- br-aa/tap0 --- Malta eth0
    host netns hright -- br-13/tap1 --- Malta eth1

The Malta guest runs the standalone srv6_core.ko.  The host runs the modern
6.8 native SRv6 implementation, so the same paths exercise MIPS forwarding and
connected legacy/modern interoperability.

The guest is controlled over a TCP serial console.  Every host netns and
bridge/tap object created here is removed on exit.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(REPO, ".work", "sr-iii-c")
HOSTTOOLS = os.path.join(WORK, "host-tools")
MALTA_KERNEL = os.path.join(REPO, ".work", "sr-iii-b", "linux-malta", "vmlinux")
MALTA_INITRAMFS = os.path.join(WORK, "malta-root.cpio.gz")
LOG_PATH = os.path.join(WORK, "qemu-malta-forwarding.log")
SERIAL_PORT = 4460

SID_DT6 = "2001:db8:ffff::10"
SID_ENDX = "2001:db8:ffff::11"
SID_MODERN_DT6 = "2001:db8:ffff::20"
SID_HOST_RIGHT_DT6 = "2001:db8:ffff::12"
SERVICE = "2001:db8:100::1"
SERVICE_LEGACY = "2001:db8:200::1"
SERVICE_ENDX = "2001:db8:300::1"
SERVICE_NEG = "2001:db8:100::99"

results = []
qemu = None
log = None
serial = None
serial_buf = b""


def record(name, ok, detail=""):
    results.append({"test": name, "status": "PASS" if ok else "FAIL",
                    "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" ({detail})" if detail else ""))


def run(cmd, check=False, timeout=30):
    return subprocess.run(cmd, shell=True, check=check, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout)


def host(cmd, check=False, timeout=30):
    return run("sudo -n " + cmd, check=check, timeout=timeout)


def host_ok(cmd, timeout=30):
    r = host(cmd, timeout=timeout)
    if r.returncode != 0:
        print(f"HOST FAILED: {cmd}\n{r.stdout}")
    return r.returncode == 0


def cleanup():
    host("pkill -f 'qemu-system-mipsel.*sr-iii-c/malta-root' 2>/dev/null || true")
    for ns in ("hsrc", "hright"):
        host(f"ip netns del {ns} 2>/dev/null || true")
    for link in ("br-aa", "br-13", "veth-aa", "veth-13"):
        host(f"ip link del {link} 2>/dev/null || true")
    for tap in ("tap0", "tap1"):
        host(f"ip tuntap del dev {tap} mode tap 2>/dev/null || true")


def setup_host():
    cleanup()
    for ns in ("hsrc", "hright"):
        if not host_ok(f"ip netns add {ns}"):
            return False
    links = [
        ("br-aa", "tap0", "veth-aa", "veth-aa-h", "hsrc", "2001:db8:aa::1/64"),
        ("br-13", "tap1", "veth-13", "veth-13-h", "hright", "2001:db8:13::2/64"),
    ]
    for br, tap, veth, peer, ns, addr in links:
        for cmd in (
            f"ip link add {br} type bridge",
            f"ip link set {br} up",
            f"ip tuntap add dev {tap} mode tap",
            f"ip link set {tap} master {br}",
            f"ip link set {tap} up",
            f"ip link add {veth} type veth peer name {peer}",
            f"ip link set {veth} master {br}",
            f"ip link set {veth} up",
            f"ip link set {peer} netns {ns}",
            f"ip -n {ns} link set lo up",
            f"ip -n {ns} link set {peer} up",
            f"ip -n {ns} -6 addr add {addr} dev {peer}",
        ):
            if not host_ok(cmd):
                return False
    commands = [
        "ip -n hright -6 addr add 2001:db8:100::1/64 dev veth-13-h",
        "ip -n hright -6 addr add 2001:db8:300::1/128 dev lo",
        "ip -n hright -6 route add local 2001:db8:300::1/128 dev lo table 300",
        f"ip -n hsrc -6 route add {SID_DT6}/128 via 2001:db8:aa::2",
        f"ip -n hsrc -6 route add {SID_ENDX}/128 via 2001:db8:aa::2",
        f"ip -n hsrc -6 route add {SERVICE}/128 encap seg6 mode encap "
        f"segs {SID_DT6} dev veth-aa-h",
        f"ip -n hsrc -6 route add {SERVICE_ENDX}/128 encap seg6 mode encap "
        f"segs {SID_ENDX},{SID_HOST_RIGHT_DT6} dev veth-aa-h",
        "ip -n hright -6 route add 2001:db8:aa::/64 via 2001:db8:13::1",
        "ip -n hright -6 route add 2001:db8:201::/64 via 2001:db8:13::1",
        # Modern terminator for the legacy-encap direction.
        "ip -n hsrc -6 addr add 2001:db8:200::1/128 dev lo",
        "ip -n hsrc -6 route add local 2001:db8:200::1/128 dev lo table 200",
        f"ip -n hsrc -6 route add {SID_MODERN_DT6}/128 encap seg6local "
        f"action End.DT6 table 200 dev veth-aa-h",
        "ip -n hsrc -6 route add 2001:db8:201::/64 via 2001:db8:aa::2",
        # Modern End.X next-hop / End.DT6 terminator on the right.
        f"ip -n hright -6 route add {SID_HOST_RIGHT_DT6}/128 encap seg6local "
        f"action End.DT6 table 300 dev veth-13-h",
    ]
    for cmd in commands:
        if not host_ok(cmd):
            return False
    print("HOST_SETUP_OK")
    return True


def start_guest():
    global qemu, log, serial
    log = open(LOG_PATH, "wb")
    cmd = [
        "sudo", "-n", "qemu-system-mipsel", "-M", "malta", "-cpu", "34Kf",
        "-m", "512", "-display", "none", "-no-reboot",
        "-kernel", MALTA_KERNEL, "-initrd", MALTA_INITRAMFS,
        "-append", "console=ttyS0",
        "-netdev", "tap,id=n0,ifname=tap0,script=no,downscript=no",
        "-device", "e1000,netdev=n0",
        "-netdev", "tap,id=n1,ifname=tap1,script=no,downscript=no",
        "-device", "e1000,netdev=n1",
        "-serial", f"tcp:127.0.0.1:{SERIAL_PORT},server=on,wait=off",
        "-monitor", "none",
    ]
    qemu = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            serial = socket.create_connection(("127.0.0.1", SERIAL_PORT),
                                              timeout=2)
            break
        except OSError:
            time.sleep(0.5)
    if serial is None:
        print("NO_SERIAL")
        return False
    serial.settimeout(0.5)
    return True


def read_until(marker, timeout=120):
    global serial_buf
    end = time.time() + timeout
    while time.time() < end:
        try:
            data = serial.recv(65536)
            if not data:
                break
            serial_buf += data
            log.write(data)
            log.flush()
        except socket.timeout:
            pass
        if marker.encode() in serial_buf:
            out = serial_buf.decode(errors="replace")
            serial_buf = b""
            return out
    out = serial_buf.decode(errors="replace")
    serial_buf = b""
    return out


_seq = 0


def read_until_regex(pattern, timeout=60):
    global serial_buf
    end = time.time() + timeout
    rx = re.compile(pattern)
    while time.time() < end:
        try:
            data = serial.recv(65536)
            if not data:
                break
            serial_buf += data
            log.write(data)
            log.flush()
        except socket.timeout:
            pass
        match = rx.search(serial_buf.decode(errors="replace"))
        if match:
            out = serial_buf.decode(errors="replace")
            serial_buf = b""
            return match, out
    out = serial_buf.decode(errors="replace")
    serial_buf = b""
    return None, out


def guest(cmd, timeout=60):
    """Run a command, then a short separate echo of its status.

    Keeping the status echo on its own line avoids the guest console's
    physical line limit for long route commands and keeps the echoed status
    expression distinct from the expanded marker.
    """
    global _seq
    _seq += 1
    marker = f"QZ{os.getpid()}X{_seq}"
    serial.sendall((cmd + "\n").encode())
    serial.sendall((f"echo {marker}$?\n").encode())
    match, out = read_until_regex(re.escape(marker) + r"(\d+)", timeout)
    rc = int(match.group(1)) if match else None
    print(f"GUEST[{rc}]> {cmd}")
    if rc != 0 or "No such" in out or "not found" in out:
        print(out[-1200:])
    return rc, out


def guest_ok(cmd, timeout=60):
    rc, _ = guest(cmd, timeout)
    return rc == 0


def guest_setup():
    commands = [
        "ip link set eth0 up; ip link set eth1 up",
        f"ip -6 route add {SID_DT6}/128 encap seg6local action End.DT6 "
        f"table 100 dev eth0",
        f"ip -6 route add {SERVICE}/128 dev eth1 table 100",
        f"ip -6 route add {SID_ENDX}/128 encap seg6local action End.X "
        f"nh6 2001:db8:13::2 dev eth1",
        f"ip -6 route add {SERVICE_LEGACY}/128 encap seg6 mode encap "
        f"segs {SID_MODERN_DT6} dev eth0",
        f"ip -6 route add {SID_MODERN_DT6}/128 via 2001:db8:aa::1 dev eth0",
    ]
    for cmd in commands:
        if not guest_ok(cmd):
            return False
    if not guest_ok(f"ip -6 route show table 100", timeout=20):
        return False
    time.sleep(2)
    return True


def hsrc_udp_recv(port, timeout):
    return subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hsrc",
         os.path.join(HOSTTOOLS, "udp6"), "recv", str(port), str(timeout)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def hright_udp_recv(port, timeout):
    return subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hright",
         os.path.join(HOSTTOOLS, "udp6"), "recv", str(port), str(timeout)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def collect(proc, timeout=10):
    try:
        return proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.communicate()[0]


def test_modern_udp():
    marker = "mips-modern-udp"
    capo = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hsrc", "timeout", "7",
         os.path.join(HOSTTOOLS, "srv6sniff"), "-i", "veth-aa-h",
         "-m", marker, "-t", "6", "-c", "1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    capi = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hright", "timeout", "7",
         os.path.join(HOSTTOOLS, "srv6sniff"), "-i", "veth-13-h",
         "-m", marker, "-t", "6", "-c", "1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc = hright_udp_recv(5611, 6)
    time.sleep(0.5)
    r = host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE} 5611 "
             f"{marker}")
    out = collect(proc)
    cout = collect(capo)
    cin = collect(capi)
    print("CAPTURE_OUTER:\n" + cout)
    print("CAPTURE_INNER:\n" + cin)
    ok = (r.returncode == 0 and "RECEIVED" in out and "SRH" in cout
          and "INNER_UDP" in cin)
    record("modern_encap_mips_end_dt6_udp", ok, out.strip())


def test_modern_tcp():
    srv = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hright",
         os.path.join(HOSTTOOLS, "tcp6"), "server", "5612", "8"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(0.5)
    cli = host(f"ip netns exec hsrc {HOSTTOOLS}/tcp6 client {SERVICE} 5612 "
               f"mips-modern-tcp")
    sout = collect(srv)
    ok = cli.returncode == 0 and "TCP_REPLY OK" in cli.stdout and \
        "RECEIVED" in sout
    record("modern_encap_mips_end_dt6_tcp", ok,
           (sout + cli.stdout).strip())


def test_legacy_udp():
    proc = hsrc_udp_recv(5613, 6)
    time.sleep(0.5)
    rc, out = guest(f"/test/udp6 send {SERVICE_LEGACY} 5613 mips-legacy-udp",
                    timeout=30)
    rout = collect(proc)
    ok = rc == 0 and "RECEIVED" in rout
    record("mips_encap_modern_end_dt6_udp", ok, rout.strip())


def test_legacy_tcp():
    srv = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hsrc",
         os.path.join(HOSTTOOLS, "tcp6"), "server", "5614", "8"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(0.5)
    rc, out = guest(f"/test/tcp6 client {SERVICE_LEGACY} 5614 mips-legacy-tcp",
                    timeout=30)
    sout = collect(srv)
    ok = rc == 0 and "TCP_REPLY OK" in out and "RECEIVED" in sout
    record("mips_encap_modern_end_dt6_tcp", ok, (sout + out).strip())


def test_intermediate():
    # The first forwarded packet may be consumed by ND for the End.X next hop.
    guest("ping6 -c 1 -W 2 2001:db8:13::2", timeout=20)
    proc = hright_udp_recv(5615, 6)
    time.sleep(0.5)
    r = host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE_ENDX} 5615 "
             f"mips-endx-intermediate")
    out = collect(proc)
    if "RECEIVED" not in out:
        proc = hright_udp_recv(5616, 5)
        time.sleep(0.5)
        host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE_ENDX} 5616 "
             f"mips-endx-retry")
        out += collect(proc)
    ok = "RECEIVED" in out
    record("multi_segment_endx_delivery", ok, out.strip())


def test_withdrawal():
    ok = guest_ok(f"ip -6 route del {SERVICE}/128 table 100")
    proc = hright_udp_recv(5616, 3)
    time.sleep(0.5)
    host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE} 5616 "
         f"mips-withdrawn")
    out = collect(proc)
    down_ok = ok and "TIMEOUT" in out
    ok2 = guest_ok(f"ip -6 route add {SERVICE}/128 dev eth1 table 100")
    proc = hright_udp_recv(5617, 5)
    time.sleep(0.5)
    host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE} 5617 "
         f"mips-recovered")
    out2 = collect(proc)
    up_ok = ok2 and "RECEIVED" in out2
    record("route_withdrawal_and_recovery", down_ok and up_ok,
           f"withdrawn={down_ok} recovered={up_ok}")


def test_table_isolation():
    ok = guest_ok(f"ip -6 route add unreachable {SERVICE}/128")
    proc = hright_udp_recv(5618, 6)
    time.sleep(0.5)
    host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE} 5618 "
         f"mips-table-isolation")
    out = collect(proc)
    delivered = "RECEIVED" in out
    guest(f"ip -6 route del unreachable {SERVICE}/128")
    record("table_isolation_main_route_ignored", ok and delivered, out.strip())


def test_negative_icmp():
    host_ok(f"ip -n hsrc -6 route add {SERVICE_NEG}/128 encap seg6 mode encap "
            f"segs {SID_DT6} dev veth-aa-h")
    guest_ok(f"ip -6 route add unreachable {SERVICE_NEG}/128 table 100")
    cap = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hsrc", "timeout", "6",
         "tcpdump", "-n", "-l", "-i", "veth-aa-h", "-c", "1",
         "icmp6 and ip6[40] == 1"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(0.5)
    host(f"ip netns exec hsrc {HOSTTOOLS}/udp6 send {SERVICE_NEG} "
         f"5619 mips-negative")
    cout = collect(cap)
    seen = "ICMP6" in cout or "icmp6" in cout.lower()
    guest(f"ip -6 route del unreachable {SERVICE_NEG}/128 table 100")
    host(f"ip -n hsrc -6 route del {SERVICE_NEG}/128")
    record("negative_route_icmpv6_unreachable", seen, cout.strip())


def test_pmtud():
    if not guest_ok("ip link set eth1 mtu 1280"):
        record("pmtud_icmpv6_packet_too_big", False, "mtu set failed")
        return
    cap = subprocess.Popen(
        ["sudo", "-n", "ip", "netns", "exec", "hsrc", "timeout", "6",
         "tcpdump", "-n", "-l", "-i", "veth-aa-h", "-c", "1",
         "icmp6 and ip6[40] == 2"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(0.5)
    env = "UDP6_MTU=1400 UDP6_DF=1"
    host(f"ip netns exec hsrc env {env} {HOSTTOOLS}/udp6 send {SERVICE} "
         f"5620 mips-pmtud 1300")
    cout = collect(cap)
    seen = "ICMP6" in cout or "icmp6" in cout.lower()
    guest_ok("ip link set eth1 mtu 1500")
    record("pmtud_icmpv6_packet_too_big", seen, cout.strip())


def test_teardown():
    guest("rmmod srv6_core", timeout=20)
    _, mods = guest("cat /proc/modules", timeout=20)
    refused = "srv6_core" in mods
    for cmd in (
        f"ip -6 route del {SID_DT6}/128",
        f"ip -6 route del {SID_ENDX}/128",
        f"ip -6 route del {SERVICE}/128 table 100",
        f"ip -6 route del {SERVICE_LEGACY}/128",
    ):
        guest(cmd, timeout=20)
    guest("for i in 1 2 3 4 5; do rmmod srv6_core; "
          "grep -q srv6_core /proc/modules || break; sleep 1; done", timeout=30)
    _, mods2 = guest("cat /proc/modules", timeout=20)
    unloaded = "srv6_core" not in mods2
    guest("dmesg > /tmp/dmesg-final.txt", timeout=20)
    _, issues = guest("cat /tmp/dmesg-final.txt", timeout=20)
    clean = not any(x in issues for x in
                    ("BUG:", "Oops", "WARNING:", "KASAN",
                     "general protection", "refcount"))
    record("active_route_unload_refusal", refused)
    record("teardown_and_module_unload", unloaded and clean)


def main():
    if not setup_host():
        cleanup()
        return 1
    if not start_guest():
        cleanup()
        return 1
    boot = read_until("MALTA_SETUP_READY", 150)
    print("BOOT_TAIL", boot[-300:])
    time.sleep(1)
    if not guest_setup():
        print("GUEST_SETUP_FAILED")
        cleanup()
        return 1
    print("GUEST_SETUP_OK")
    for fn in (test_modern_udp, test_modern_tcp, test_legacy_udp,
               test_legacy_tcp, test_intermediate, test_withdrawal,
               test_table_isolation, test_negative_icmp, test_pmtud,
               test_teardown):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - report and continue
            record(fn.__name__, False, str(exc))
    guest("poweroff -f", timeout=20)
    try:
        qemu.wait(timeout=30)
    except subprocess.TimeoutExpired:
        qemu.kill()
    log.close()
    cleanup()
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = len(results) - passed
    print(f"SRIIIC_MALTA_FORWARDING_RESULT pass={passed} fail={failed}")
    with open(os.path.join(WORK, "malta-forwarding-results.json"), "w") as f:
        json.dump(results, f, indent=2)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
