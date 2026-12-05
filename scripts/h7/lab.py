#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 disposable lab orchestration.

Builds the Malta 4.14.54 reference guest and drives FRR 10.7.1 in
containers on a private host bridge.  Everything runs in disposable
environments; no physical hardware, production configuration or vendor
routing process is touched.

Subcommands:
  build                     build the Malta runtime (no scenario)
  malta --scenario FILE     build + boot a scenario, print the log path
  h7b                       run the H7-B ownership qualification
  h7c                       run the H7-C locator reachability qualification
  cleanup                   remove the lab bridge, tap and containers
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / ".work" / "h7"
EVIDENCE = REPO / "manifests" / "h7" / "evidence"
IMAGE = os.environ.get("H7_FRR_IMAGE", "evpn-frr-lab:10.7.1")
KERNEL = REPO / ".work" / "sr-iii-b" / "linux-malta" / "vmlinux"
BRIDGE_A = "br-h7a"
BRIDGE_B = "br-h7b"

PASS = "PASS"
FAIL = "FAIL"


def sh(cmd, *, check=True, capture=True, timeout=None):
    r = subprocess.run(cmd, shell=isinstance(cmd, str), text=True,
                       capture_output=capture, timeout=timeout)
    if check and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n"
                         f"stdout: {r.stdout}\nstderr: {r.stderr}")
    return r


def sudo(cmd, **kw):
    return sh(["sudo", *cmd], **kw)


def build_runtime(scenario: Path | None, out: Path) -> Path:
    env = dict(os.environ, OUT=str(out),
               SCENARIO=str(scenario) if scenario else "")
    r = subprocess.run(["bash", str(REPO / "scripts" / "h7" / "build-runtime.sh")],
                       env=env, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise SystemExit(f"runtime build failed: {r.stderr}")
    return Path(str(out) + ".cpio.gz")


def boot_malta(initrd: Path, log: Path, *, tap: str | None = None,
               timeout: int = 300, bridge: str = BRIDGE_A) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    if log.exists():
        log.unlink()
    cmd = ["qemu-system-mipsel", "-M", "malta", "-cpu", "34Kf", "-m", "512",
           "-display", "none", "-no-reboot", "-kernel", str(KERNEL),
           "-initrd", str(initrd),
           "-append", "console=ttyS0 panic=-1 loglevel=7",
           "-serial", f"file:{log}", "-monitor", "none"]
    if tap:
        cmd += ["-netdev", f"tap,id=n0,ifname={tap},script=no,downscript=no",
                "-device", "e1000,netdev=n0"]
    try:
        r = subprocess.run(cmd, timeout=timeout, capture_output=True, text=True)
        return r.returncode
    except subprocess.TimeoutExpired:
        return 124


def wait_log(log: Path, pattern: str, timeout: float = 120) -> bool:
    rx = re.compile(pattern, re.M)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if log.exists() and rx.search(log.read_text(errors="replace")):
            return True
        time.sleep(0.5)
    return False


def log_text(log: Path) -> str:
    return log.read_text(errors="replace")


# ---------------------------------------------------------------------------
# Containers
# ---------------------------------------------------------------------------

def bridge(name: str) -> None:
    sudo(["ip", "link", "add", name, "type", "bridge"], check=False)
    sudo(["ip", "link", "set", name, "up"])


def tap(name: str, br: str, owner: str) -> None:
    sudo(["ip", "tuntap", "add", "dev", name, "mode", "tap", "user", owner],
         check=False)
    sudo(["ip", "link", "set", name, "master", br], check=False)
    sudo(["ip", "link", "set", name, "up"], check=False)


class Container:
    def __init__(self, name: str, image: str = IMAGE):
        self.name = name
        self.image = image
        self.pid: int | None = None

    def start(self) -> "Container":
        sh(["docker", "rm", "-f", self.name], check=False)
        sh(["docker", "run", "-d", "--name", self.name, "--privileged",
            "--network=none", "--entrypoint", "sleep", self.image, "infinity"])
        self.pid = int(sh(["docker", "inspect", "-f", "{{.State.Pid}}",
                           self.name]).stdout.strip())
        return self

    def attach(self, ifname: str, br: str, address: str) -> None:
        assert self.pid
        host_end = ("vh-" + self.name[-8:] + "-" + ifname)[:15]
        sudo(["ip", "link", "add", host_end, "type", "veth",
              "peer", "name", ifname, "netns", str(self.pid)])
        sudo(["ip", "link", "set", host_end, "master", br])
        sudo(["ip", "link", "set", host_end, "up"])
        sudo(["nsenter", "-t", str(self.pid), "-n", "ip", "link",
              "set", ifname, "up"])
        sudo(["nsenter", "-t", str(self.pid), "-n", "ip", "-6", "addr",
              "add", address, "dev", ifname])

    def sh(self, script: str, *, check: bool = True) -> str:
        r = sh(["docker", "exec", self.name, "sh", "-c", script],
               check=check)
        return r.stdout

    def ns(self, script: str, *, check: bool = True) -> str:
        assert self.pid
        r = sudo(["nsenter", "-t", str(self.pid), "-n", "sh", "-c", script],
                 check=check)
        return r.stdout

    def file(self, path: str, content: str) -> None:
        self.sh(f"mkdir -p {os.path.dirname(path)} && cat > {path} <<'EOF'\n"
                f"{content}\nEOF")

    def vtysh(self, *cmds: str) -> str:
        args = " ".join(f"-c {line!r}" for line in cmds)
        return self.sh(f"vtysh {args} 2>&1", check=False)

    def start_frr(self, *, bgpd: bool = False, extra: str = "") -> None:
        conf = f"""frr version 10.7.1
frr defaults traditional
hostname {self.name}
service integrated-vtysh-config
log file /var/log/frr/frr.log
{extra}
"""
        self.sh("mkdir -p /run/frr /var/log/frr /etc/frr")
        self.file("/etc/frr/frr.conf", conf)
        self.file("/etc/frr/vtysh.conf", "service integrated-vtysh-config\n")
        self.file("/etc/frr/zebra.conf", f"hostname {self.name}\n")
        self.file("/etc/frr/staticd.conf", "")
        self.file("/etc/frr/bgpd.conf", "")
        daemons = ["mgmtd", "zebra", "staticd"] + (["bgpd"] if bgpd else [])
        for d in daemons:
            self.sh(f"/usr/lib/frr/{d} -d -i /run/frr/{d}.pid "
                    f"-z /run/frr/zserv.api -u root -g root "
                    f"-f /etc/frr/{d}.conf 2>/dev/null || true")
            time.sleep(0.6)
        time.sleep(1)

    def stop(self) -> None:
        sh(["docker", "rm", "-f", self.name], check=False)


def cleanup() -> None:
    for name in ("h7r1", "h7r2", "h7r3"):
        sh(["docker", "rm", "-f", name], check=False)
    for br in (BRIDGE_A, BRIDGE_B):
        sudo(["ip", "link", "set", br, "down"], check=False)
        sudo(["ip", "link", "del", br], check=False)
    for t in ("tap-h7r1",):
        sudo(["ip", "link", "del", t], check=False)


def prepare_segment(br: str) -> None:
    bridge(br)


# ---------------------------------------------------------------------------
# Scenario runners
# ---------------------------------------------------------------------------

def run_malta_scenario(script: Path, log: Path, *, tap: str | None = None,
                       timeout: int = 300) -> tuple[int, str]:
    runtime = WORK / "malta-h7"
    initrd = build_runtime(script, runtime)
    rc = boot_malta(initrd, log, tap=tap, timeout=timeout)
    return rc, log_text(log)


def scenario(name: str) -> Path:
    return REPO / "scripts" / "h7" / "scenarios" / name


def h7b() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    log = WORK / "h7b.log"
    rc, text = run_malta_scenario(scenario("h7b-ownership.sh"), log,
                                  timeout=420)
    out = EVIDENCE / "h7b-ownership.log"
    out.write_text(text)
    return 0 if "H7B_RESULT fail=0" in text else 1


def h7c() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    cleanup()
    prepare_segment(BRIDGE_A)
    prepare_segment(BRIDGE_B)
    tap("tap-h7r1", BRIDGE_A, os.environ.get("USER", "vadim"))

    r2 = Container("h7r2").start()
    r2.attach("eth0", BRIDGE_A, "2001:db8:1::2/64")
    r2.attach("eth1", BRIDGE_B, "2001:db8:2::1/64")
    r3 = Container("h7r3").start()
    r3.attach("eth0", BRIDGE_B, "2001:db8:2::2/64")

    for r in (r2, r3):
        r.start_frr(bgpd=True)
        r.sh("sysctl -w net.ipv6.conf.all.forwarding=1 "
             "net.ipv6.conf.all.seg6_enabled=1 >/dev/null")

    # R2: transit/relay. R3: locator originator and egress service endpoint.
    r2.sh("ip -6 route replace 2001:db8:200::/48 dev lo")
    r2.vtysh(
        "configure terminal", "router bgp 65002", "bgp router-id 10.0.0.2",
        "no bgp ebgp-requires-policy", "no bgp default ipv4-unicast",
        "neighbor 2001:db8:1::1 remote-as 65001",
        "neighbor 2001:db8:1::1 timers 3 9",
        "neighbor 2001:db8:2::2 remote-as 65003",
        "address-family ipv6 unicast",
        "neighbor 2001:db8:1::1 activate",
        "neighbor 2001:db8:2::2 activate",
        "network 2001:db8:200::/48", "exit-address-family", "end")
    r3.sh("ip -6 route replace 2001:db8:300::/48 dev lo")
    r3.sh("sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1")
    r3.sh("ip link add vrf300 type vrf table 300; ip link set vrf300 up")
    r3.sh("ip link add svc0 type dummy; ip link set svc0 up; "
          "ip link set svc0 master vrf300")
    r3.sh("ip -6 addr add 2001:db8:bb::10/64 dev svc0")
    r3.sh("ip -6 route replace 2001:db8:300::1/128 encap seg6local "
          "action End.DT46 vrftable 300 dev vrf300")
    r3.sh("ip -6 route replace 2001:db8:bb::/64 dev svc0 table 300")
    r3.file("/tmp/recv.py", """
import socket, time
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, 25, b'vrf300')\ns.bind((\"2001:db8:bb::10\", 4789))
with open("/tmp/recv.log", "a", buffering=1) as f:
    f.write("RECEIVER_START %d\\n" % time.time())
    while True:
        d, a = s.recvfrom(2048)
        f.write("RX %s from %s at %d\\n" % (d.decode(errors="replace"), a[0], time.time()))
""")
    r3.sh("nohup python3 /tmp/recv.py >/dev/null 2>&1 &")
    r3.vtysh(
        "configure terminal", "router bgp 65003", "bgp router-id 10.0.0.3",
        "no bgp ebgp-requires-policy", "no bgp default ipv4-unicast",
        "neighbor 2001:db8:2::1 remote-as 65002",
        "address-family ipv6 unicast", "neighbor 2001:db8:2::1 activate",
        "network 2001:db8:300::/48", "exit-address-family", "end")

    # Timed withdrawal and restoration on the originator.
    r3.sh("(sleep 80; vtysh -c 'configure terminal' -c 'router bgp 65003' "
          "-c 'address-family ipv6 unicast' "
          "-c 'no network 2001:db8:300::/48' -c 'exit-address-family' "
          "-c 'end' >/dev/null 2>&1; sleep 40; "
          "vtysh -c 'configure terminal' -c 'router bgp 65003' "
          "-c 'address-family ipv6 unicast' "
          "-c 'network 2001:db8:300::/48' -c 'exit-address-family' "
          "-c 'end' >/dev/null 2>&1) >/dev/null 2>&1 &")

    log = WORK / "h7c.log"
    rc, text = run_malta_scenario(scenario("h7c-locator.sh"), log,
                                  tap="tap-h7r1", timeout=520)
    recv = r3.sh("cat /tmp/recv.log 2>/dev/null", check=False)
    sid = r3.sh("ip -6 route show 2001:db8:300::1/128", check=False)
    summary = r2.vtysh("show bgp ipv6 unicast summary")
    evidence = EVIDENCE / "h7c-locator.log"
    evidence.write_text(
        text + "\n=== R3 receiver log ===\n" + recv +
        "\n=== R3 egress SID ===\n" + sid +
        "\n=== R2 BGP summary ===\n" + summary)
    ok = ("H7C_RESULT fail=0" in text and "RX H7C-D1" in recv
          and "RX H7C-D3" in recv and "RX H7C-D4" in recv)
    cleanup()
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "malta", "h7b", "h7c",
                                        "cleanup"])
    ap.add_argument("--scenario")
    ap.add_argument("--log")
    ap.add_argument("--tap")
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if args.command == "build":
        print(build_runtime(None, WORK / "malta-h7"))
        return 0
    if args.command == "malta":
        if not args.scenario:
            ap.error("malta needs --scenario")
        log = Path(args.log or WORK / "manual.log")
        rc, _ = run_malta_scenario(Path(args.scenario), log, tap=args.tap,
                                   timeout=args.timeout)
        print(f"rc={rc} log={log}")
        return 0
    if args.command == "h7b":
        return h7b()
    if args.command == "h7c":
        return h7c()
    if args.command == "cleanup":
        cleanup()
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
