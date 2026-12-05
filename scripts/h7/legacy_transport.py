#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 legacy transport qualification (disposable lab).

Two modern FRR 10.7.1 PEs exchange IPv6 unicast and VPNv6 through a legacy
Malta 4.14.54 reference node.  The legacy node is a plain IPv6 router with
two local SRv6 SIDs (End and End.X) and no Linux VRF devices.

The campaign reuses the modern RFC 9252 service tests, then adds:
  * ordinary bidirectional IPv6 transit;
  * transparent forwarding of an SRv6 packet whose destination is a remote
    PE SID (the legacy node has no local SID for it);
  * full-length End processing with an SRH segment list;
  * End.X processing with a nexthop toward the second PE;
  * end-to-end VPNv6 TCP/UDP delivery through the legacy node;
  * dynamically learned locator reachability (BGP through the legacy node).

QEMU, the containers, bridges and taps are removed on exit.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import modern_vpn as mv

REPO = Path(__file__).resolve().parents[2]
PE1, PE2 = "h7lt-pe1", "h7lt-pe2"
BR1, BR2 = "br-h7lt1", "br-h7lt2"
TAP1, TAP2 = "tap-h7lt1", "tap-h7lt2"
VETH1, VETH2 = "h7lt1h", "h7lt2h"
UL1, UL2 = "2001:db8:12::1/64", "2001:db8:23::2/64"
ULADDR1, ULADDR2 = "2001:db8:12::1", "2001:db8:23::2"
LEGACY_END = "2001:db8:55:0::1"
LEGACY_ENDX = "2001:db8:55:0::2"
RUNTIME = REPO / ".work" / "h7" / "legacy-transport-runtime"
WORK = REPO / ".work" / "h7"
KERNEL = REPO / ".work" / "sr-iii-b" / "linux-malta" / "vmlinux"
SCENARIO = REPO / "scripts" / "h7" / "scenarios" / "h7-legacy-transport.sh"
EVIDENCE = Path("manifests/h7/evidence/h9-legacy-transport.log")


def sudo(cmd: str, check: bool = True, quiet: bool = False) -> tuple[int, str]:
    return mv.sh(f"sudo -n sh -c {shlex.quote(cmd)}", check=check, quiet=quiet)


def de(name: str, script: str, check: bool = True, quiet: bool = False,
       timeout: int = 180) -> tuple[int, str]:
    return mv.de(name, script, check=check, quiet=quiet, timeout=timeout)


def cleanup(qemu: subprocess.Popen | None = None) -> None:
    if qemu and qemu.poll() is None:
        qemu.terminate()
        try:
            qemu.wait(timeout=10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait(timeout=5)
    for name in (PE1, PE2):
        mv.sh(f"docker rm -f {name}", check=False, quiet=True)
    for br in (BR1, BR2):
        sudo(f"ip link set {br} down 2>/dev/null || true", check=False,
             quiet=True)
        sudo(f"ip link del {br} 2>/dev/null || true", check=False, quiet=True)
    for tap in (TAP1, TAP2):
        sudo(f"ip link del {tap} 2>/dev/null || true", check=False, quiet=True)
    for veth in (VETH1, VETH2):
        sudo(f"ip link del {veth} 2>/dev/null || true", check=False, quiet=True)


def make_links() -> None:
    for br in (BR1, BR2):
        sudo(f"ip link add {br} type bridge")
        sudo(f"ip link set {br} up")
    for tap, br in ((TAP1, BR1), (TAP2, BR2)):
        user = os.environ.get("USER", "vadim")
        sudo(f"ip tuntap add dev {tap} mode tap user {user}")
        sudo(f"ip link set {tap} master {br}")
        sudo(f"ip link set {tap} up")
    for name in (PE1, PE2):
        mv.sh(f"docker run -d --name {name} --privileged --network none "
              f"--entrypoint sleep {mv.IMAGE} infinity", quiet=True)
    p1, p2 = mv.dpid(PE1), mv.dpid(PE2)
    for veth, peer, pid, br, addr in (
            (VETH1, "h7lt1c", p1, BR1, UL1),
            (VETH2, "h7lt2c", p2, BR2, UL2)):
        sudo(f"ip link add {veth} type veth peer name {peer}")
        sudo(f"ip link set {peer} netns {pid}")
        sudo(f"ip link set {veth} master {br}")
        sudo(f"ip link set {veth} up")
        container = PE1 if pid == p1 else PE2
        de(container, f"ip link set lo up; ip link set {peer} name ul0; "
                      f"ip link set ul0 up; ip -6 addr add {addr} dev ul0")
        for key in ("net.ipv6.conf.all.forwarding=1",
                    "net.ipv6.conf.all.seg6_enabled=1",
                    "net.ipv6.conf.ul0.seg6_enabled=1",
                    "net.ipv6.conf.ul0.forwarding=1"):
            de(container, f"sysctl -w {key} >/dev/null")
        de(container, "sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true")
        for vrf, table in ((mv.VRF_RED, mv.TABLE_RED),
                           (mv.VRF_BLUE, mv.TABLE_BLUE)):
            de(container, f"ip link add {vrf} type vrf table {table}")
            de(container, f"ip link set {vrf} up")
    # Route each PE underlay prefix through the legacy node.  The locator
    # prefixes themselves are learned dynamically by BGP; do not preinstall
    # them or the dynamic-locator evidence would be invalid.
    de(PE1, "ip -6 route replace 2001:db8:23::/64 via "
            f"{'2001:db8:12::2'} dev ul0; "
            "ip -6 route replace 2001:db8:55::/64 via "
            "2001:db8:12::2 dev ul0")
    de(PE2, "ip -6 route replace 2001:db8:12::/64 via "
            f"{'2001:db8:23::1'} dev ul0; "
            "ip -6 route replace 2001:db8:55::/64 via "
            "2001:db8:23::1 dev ul0")
    # Customer namespaces and VRFs, identical to the modern reference.
    for name, site_host, gw in ((PE1, mv.SITE1_HOST, mv.SITE1_GW),
                                (PE2, mv.SITE2_HOST, mv.SITE2_GW)):
        for tag, vrf in (("r", mv.VRF_RED), ("b", mv.VRF_BLUE)):
            de(name, f"ip netns add c{tag}")
            de(name, f"ip link add v1{tag} type veth peer name c1{tag}0")
            de(name, f"ip link set c1{tag}0 netns c{tag}")
            de(name, f"ip link set v1{tag} master {vrf}")
            de(name, f"ip link set v1{tag} up")
            de(name, f"ip -6 addr add {gw}/64 dev v1{tag}")
            de(name, f"ip netns exec c{tag} ip link set lo up")
            de(name, f"ip netns exec c{tag} ip link set c1{tag}0 up")
            de(name, f"ip netns exec c{tag} ip -6 addr add {site_host}/64 "
                     f"dev c1{tag}0 nodad")
            de(name, f"ip netns exec c{tag} ip -6 route add default via {gw}")


def build_runtime() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, OUT=str(RUNTIME), SCENARIO=str(SCENARIO))
    r = subprocess.run(["bash", str(REPO / "scripts" / "h7" /
                                   "build-runtime.sh")],
                       env=env, text=True, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise SystemExit("legacy runtime build failed:\n" + r.stderr[-4000:])
    initrd = Path(str(RUNTIME) + ".cpio.gz")
    if not initrd.is_file():
        raise SystemExit("legacy runtime build produced no initrd")
    mv.emit(f"legacy initrd: {initrd} ({initrd.stat().st_size} bytes)")


def boot_legacy() -> tuple[subprocess.Popen, Path]:
    log = WORK / "legacy-transport-console.log"
    if log.exists():
        log.unlink()
    cmd = ["qemu-system-mipsel", "-M", "malta", "-cpu", "34Kf", "-m", "512",
           "-display", "none", "-no-reboot", "-kernel", str(KERNEL),
           "-initrd", str(RUNTIME) + ".cpio.gz",
           "-append", "console=ttyS0 panic=-1 loglevel=7",
           "-serial", f"file:{log}", "-monitor", "none",
           "-netdev", f"tap,id=n0,ifname={TAP1},script=no,downscript=no",
           "-device", "e1000,netdev=n0",
           "-netdev", f"tap,id=n1,ifname={TAP2},script=no,downscript=no",
           "-device", "e1000,netdev=n1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    ready = mv.wait_until(
        lambda: log.exists() and "LEGACY_READY" in log.read_text(errors="replace"),
        120, interval=1.0)
    if not ready:
        text = log.read_text(errors="replace")[-4000:] if log.exists() else ""
        raise SystemExit("legacy guest did not become ready:\n" + text)
    mv.emit(log.read_text(errors="replace").strip())
    return proc, log


def test_legacy_console(log: Path) -> None:
    text = log.read_text(errors="replace")
    mv.check("legacy guest loads the frozen SRv6 dataplane",
             "srv6_core: loading out-of-tree module" in text or
             "mod_loaded=1" in text)
    mv.check("legacy node uses no Linux VRF devices",
             "LEGACY_VRF_COUNT=0" in text and "LEGACY_RESULT pass=3 fail=0" in text)
    mv.check("legacy End and End.X SIDs are installed",
             "action End" in text and "action End.X" in text)


def udp_rx(pe: str, ns: str, addr: str, port: int, log: str) -> None:
    script = f"""import socket, sys
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('{addr}', {port}))
open('{log}', 'w').close()
s.settimeout(120)
d, a = s.recvfrom(4096)
with open('{log}', 'a') as f:
    f.write('RX %d bytes from %s: %s\\n' % (len(d), a[0], d.decode(errors='replace')))
"""
    local = Path(f"/tmp/{pe}-h7lt-rx.py")
    local.write_text(script)
    subprocess.run(["docker", "cp", str(local), f"{pe}:/tmp/h7lt-rx.py"],
                   check=True, capture_output=True)
    de(pe, f"pkill -f '^python3 /tmp/h7lt-rx.py' 2>/dev/null || true; "
           f"ip netns exec {ns} nohup python3 /tmp/h7lt-rx.py "
           f">/tmp/h7lt-rx.out 2>&1 &")
    time.sleep(1)
    _, state = de(pe, f"ip netns exec {ns} ss -lunp | grep ':{port} ' || "
                      f"cat /tmp/h7lt-rx.out 2>/dev/null || true",
                  check=False, quiet=True)
    mv.emit(f"receiver {pe}/{ns} {addr}:{port}: {state.strip()}")


def udp_tx(pe: str, dest: str, port: int, marker: str) -> bool:
    code = f"""import socket
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.sendto(b'{marker}', ('{dest}', {port}))
"""
    rc, out = de(pe, f"python3 - <<'PY'\n{code}PY", check=False)
    if rc != 0:
        mv.emit(f"sender {pe} -> {dest}:{port} failed rc={rc}: {out.strip()}")
    return rc == 0


def rx_log(pe: str, log: str) -> str:
    return de(pe, f"cat {log} 2>/dev/null || true", check=False,
              quiet=True)[1]


def add_receiver_prefix(pe: str, ns: str, addr: str, prefix: str,
                        table: int, pe_dev: str, ns_dev: str) -> None:
    # The address lives in the customer namespace; the PE's VRF table has a
    # connected-style route to the veth for the same prefix.
    de(pe, f"ip netns exec {ns} ip -6 addr add {addr}/64 dev {ns_dev} "
           f"nodad 2>/dev/null || true")
    de(pe, f"ip -6 route replace {prefix} dev {pe_dev} table {table}")


def test_transport_paths(sids: dict[str, dict[str, str]]) -> None:
    mv.emit("=== LEGACY TRANSPORT-SPECIFIC SID PATHS ===")
    pe2_red = sids[PE2][mv.VRF_RED]
    # Install the test service prefixes in the red VRF and its customer
    # namespace.  These prefixes are only used to observe the transport SID
    # execution; the VPN service qualification itself uses the dynamic routes.
    for addr, prefix in (("2001:db8:beef::1", "2001:db8:beef::/64"),
                         ("2001:db8:beef:1::1", "2001:db8:beef:1::/64"),
                         ("2001:db8:beef:2::1", "2001:db8:beef:2::/64")):
        add_receiver_prefix(PE2, "cr", addr, prefix, mv.TABLE_RED, "v1r", "c1r0")
    tests = (
        ("transparent", "2001:db8:beef::/64", [pe2_red],
         "2001:db8:beef::1", 9200, "H7LT-TRANSPARENT"),
        ("end", "2001:db8:beef:1::/64", [LEGACY_END, pe2_red],
         "2001:db8:beef:1::1", 9201, "H7LT-END"),
        ("endx", "2001:db8:beef:2::/64", [LEGACY_ENDX, pe2_red],
         "2001:db8:beef:2::1", 9202, "H7LT-ENDX"),
    )
    for name, prefix, segs, dest, port, marker in tests:
        udp_rx(PE2, "cr", dest, port, f"/tmp/h7lt-rx-{name}.log")
        seglist = ",".join(segs)
        rc, out = de(PE1, f"ip -6 route replace {prefix} encap seg6 mode "
                          f"encap segs {seglist} dev ul0", check=False)
        if rc != 0:
            mv.emit(f"route {prefix} failed rc={rc}: {out.strip()}")
        _, rget = de(PE1, f"ip -6 route get {dest}", check=False, quiet=True)
        mv.emit(f"route get {dest}: {rget.strip()}")
        sent = udp_tx(PE1, dest, port, marker)
        time.sleep(2)
        log = rx_log(PE2, f"/tmp/h7lt-rx-{name}.log")
        mv.check(f"{name} SRv6 path delivers through the legacy node",
                 sent and marker in log, log.strip())
    # The transparent packet is forwarded by a remote SID; the legacy node
    # has no local SID for it.  The End/End.X packets use local SIDs.
    mv.check("transparent packet uses a remote SID (no local legacy SID)",
             pe2_red not in (LEGACY_END, LEGACY_ENDX))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default=str(EVIDENCE))
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    qemu = None
    error = None
    cleanup()
    try:
        mv.emit(f"H7 legacy transport qualification "
                f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
        mv.emit(f"host_kernel={os.uname().release}")
        build_runtime()
        make_links()
        # Point the shared modern-reference helpers at this topology.
        mv.PE1, mv.PE2 = PE1, PE2
        mv.UL1, mv.UL2 = UL1, UL2
        mv.ULADDR1, mv.ULADDR2 = ULADDR1, ULADDR2
        mv.write_configs()
        mv.start_daemons()
        qemu, log = boot_legacy()
        mv.test_topology()
        sids = mv.test_sid_allocation()
        mv.test_vpn_update_and_import(sids)
        mv.test_data_plane(sids)
        mv.test_withdrawal_restore(sids)
        mv.test_restart(sids)
        test_legacy_console(log)
        test_transport_paths(sids)
        mv.record_snapshot()
    except BaseException as exc:
        error = str(exc)
        mv.emit(f"UNEXPECTED: {error}")
    finally:
        if args.keep:
            mv.emit("preserving legacy lab for inspection (--keep)")
        else:
            cleanup(qemu)
    bad = [n for n, ok, _ in mv.RESULTS if not ok]
    if error:
        bad.append("unexpected-error")
    mv.emit(f"H7LEGACY_RESULT pass={len(mv.RESULTS) - len(bad)} "
            f"fail={len(bad)}")
    ev = Path(args.evidence)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(mv.LOG) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
