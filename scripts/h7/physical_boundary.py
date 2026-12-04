#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7 physical validation of the FRR-domain protection boundary.

Bounded experiment on the ER-X: one temporary SID on the experimental
vxlan900 underlay, the H7 boundary installed through SSH, trusted vs
untrusted senders from the host, aggregate limit, withdraw fail-closed,
conflict detection, and full removal.  Every mutation is experiment-owned
and removed in ``finally``; the production configuration is never changed.

The previous attempt stopped before execution on two harness defects:
host-side address/route commands ran without root, and the router module
staging/load was not verified (``insmod`` errors were discarded and only a
``grep`` count was reported).  This version asserts the execution adapters
in a read-only preflight, runs host mutations through ``sudo -n``, stages
the module under a verified path, and records the module identity, the
``insmod`` exit status, presence and diagnostics independently.
"""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONTROLLER = REPO / "scripts" / "h7" / "frr_boundary.py"
MODULE = REPO / ".work" / "sr-iv-b" / "module-mips" / "srv6_core.ko"
MODULE_SHA = "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32"
MODULE_SIZE = 19452
UDP_TOOL = REPO / ".work" / "h4" / "tools" / "udp6"
BASELINE_CONFIG = (
    "92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd")
LOC = "2001:db8:9001:300::/64"
SID = "2001:db8:9001:300::1"
SVC = "2001:db8:5000::10"
TRUSTED = "fd42:900::2"
UNTRUSTED = "fd42:900::4"
WDIR = "/tmp/h7"
KO = f"{WDIR}/srv6_core.ko"
UDP = f"{WDIR}/udp6"
RXLOG = f"{WDIR}/rx.log"
SVC_PORT = 5555
CFG = f"{WDIR}/boundary.json"
STATE = "/tmp/h7-boundary-state.json"
RESULTS = []


def env():
    e = dict(os.environ)
    p = Path.home() / "edgeos-srv6-private" / "h4" / "physical.env"
    for line in p.read_text().splitlines():
        if line.startswith("export "):
            k, _, v = line[7:].partition("=")
            e[k] = v
    return e


E = env()
HOST = E["H4_ERX_HOST"]
USER = E.get("H4_ERX_USER", "ubnt")


def strip_banner(text: str) -> str:
    """Remove the EdgeOS login banner (stdout and stderr both carry it)."""
    if "__H7_BEGIN__" in text:
        text = text.split("__H7_BEGIN__", 1)[1]
    if "__H7_RC__=" in text:
        text, _, _ = text.rpartition("__H7_RC__=")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("http://") and "agree to be bound" in line:
            lines = lines[i + 1:]
            break
    return "\n".join(lines).strip("\n")


def ssh(cmd, check=True, timeout=60, sudo=True):
    # EdgeOS prints its login banner before command output.  Bound the payload
    # with markers so the banner never contaminates parsing.
    inner = (f"sudo -n sh -c {shlex.quote(cmd)}" if sudo else cmd)
    remote = f"echo __H7_BEGIN__; {inner}; echo __H7_RC__=$?"
    r = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
         "-o", "ControlMaster=no", "-o", "ControlPath=none",
         f"{USER}@{HOST}", remote], text=True,
        capture_output=True, timeout=timeout)
    rc = r.returncode
    payload = r.stdout
    if "__H7_RC__=" in payload:
        payload, _, tail = payload.rpartition("__H7_RC__=")
        try:
            rc = int(tail.strip().splitlines()[0])
        except (ValueError, IndexError):
            rc = r.returncode
    out = strip_banner(payload)
    err = strip_banner(r.stderr)
    if err:
        out = (out + "\n" + err).strip("\n")
    if check and rc != 0:
        raise SystemExit(f"ssh failed: {cmd}\n{out}")
    return rc, out


def host(cmd, check=True, timeout=30, sudo=True):
    full = (f"sudo -n sh -c {shlex.quote(cmd)}" if sudo else cmd)
    r = subprocess.run(full, shell=True, text=True, capture_output=True,
                       timeout=timeout,
                       executable="/bin/bash")
    if check and r.returncode != 0:
        raise SystemExit(f"host failed: {cmd}\n{r.stdout}\n{r.stderr}")
    return r.returncode, r.stdout + r.stderr


def numeric(out: str) -> list[str]:
    """Numeric output lines only (the SSH banner is already stripped)."""
    return [l.strip() for l in out.splitlines() if l.strip().isdigit()]


def check(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(("PASS: " if ok else "FAIL: ") + name + (f" ({detail})" if detail else ""))


def local_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> None:
    """Read-only adapter validation.  No router or host mutation here."""
    print("=== PREFLIGHT (read-only adapters) ===")
    # Local artifacts: the exact qualified module and the bounded UDP tool.
    if not MODULE.is_file():
        raise SystemExit(f"missing qualified module: {MODULE}")
    sha = local_sha(MODULE)
    size = MODULE.stat().st_size
    check("local module identity", sha == MODULE_SHA and size == MODULE_SIZE,
          f"sha256={sha} size={size}")
    check("local UDP tool is a MIPS executable",
          UDP_TOOL.is_file() and b"\x7fELF" in UDP_TOOL.read_bytes()[:4],
          str(UDP_TOOL.relative_to(REPO)))
    # Host privileges and underlay.
    host("true")
    _, uid = host("id -u")
    check("host mutations run as root", uid.strip() == "0", uid.strip())
    _, ul = host(f"ip -6 addr show dev {E['H4_JAYNE_UL']}")
    check("host underlay interface present", f"{TRUSTED}/64" in ul,
          E["H4_JAYNE_UL"])
    # Router adapter: root shell, kernel/module compatibility, clean baseline.
    rc, ident = ssh("id; uname -r; cat /proc/sys/kernel/modules_disabled")
    check("router root shell available", "uid=0(root)" in ident,
          ident.strip().replace("\n", " | "))
    check("router kernel matches the frozen 4.14.54-UBNT",
          "4.14.54-UBNT" in ident)
    check("module loading is not disabled",
          numeric(ident)[-1:] == ["0"], str(numeric(ident)))
    _, cfg = ssh("sha256sum /config/config.boot")
    check("production configuration at the expected baseline",
          BASELINE_CONFIG in cfg, cfg.strip())
    _, clean = ssh(
        "grep -c '^srv6_core' /proc/modules || true; "
        "ip -6 route show | grep -c 'seg6local\\|proto 99' || true; "
        "ip6tables -t mangle -S 2>/dev/null | grep -c H7-FRR || true; "
        "ip6tables -S 2>/dev/null | grep -c H7-FRR || true; "
        "ip6tables -t mangle -S 2>/dev/null | grep -c h7probe || true")
    counts = numeric(clean)
    check("no experiment state before mutation",
          counts == ["0", "0", "0", "0", "0"], str(counts))
    # Boundary controller validates the planned configuration read-only.
    plan = [sys.executable, str(CONTROLLER), "scan", "--config", CFG,
            "--ssh", HOST, "--ssh-user", USER, "--json"]
    cfg_path = Path(CFG)
    if not cfg_path.exists():
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(boundary_config(), indent=2) + "\n")
    pr = subprocess.run(plan, text=True, capture_output=True,
                        env=dict(os.environ, H7_FRR_STATE=STATE))
    check("boundary plan validates against router state",
          pr.returncode == 0 and '"ok": true' in pr.stdout,
          (pr.stdout + pr.stderr).strip()[-200:])


def boundary_config() -> dict:
    return {
        "domain": "erx-phys",
        "underlay": E["H4_ERX_UL"],
        "locator": LOC,
        "sids": [SID],
        "trust_sources": [f"{TRUSTED}/128"],
        "trust_interfaces": [],
        "service_prefixes": ["2001:db8:5000::/64"],
        "rate_limit": {"pps": 20, "burst": 8},
    }


def send(src, count=1, marker="pkt"):
    code = (f"import socket\n"
            f"s=socket.socket(socket.AF_INET6,socket.SOCK_DGRAM)\n"
            f"s.bind(('{src}',0))\n"
            f"for i in range({count}):\n"
            f" s.sendto(('{marker}-%d'%i).encode(),('{SVC}',{SVC_PORT}))\n")
    host(f"python3 - <<'PY'\n{code}PY", sudo=False)


def rxcount():
    _, out = ssh(f"cat {RXLOG} 2>/dev/null", check=False)
    return sum(1 for l in out.splitlines() if l.startswith("RECEIVED"))


def diag(label: str) -> None:
    """Record receiver state and boundary counters with each packet test."""
    _, out = ssh(
        f"echo SOCK; ss -lunp 2>/dev/null | grep ':{SVC_PORT} ' || true; "
        f"echo RX; cat {RXLOG} 2>/dev/null || true; "
        "echo MANGLE; ip6tables -t mangle -L PREROUTING -v -n 2>/dev/null; "
        "echo BOUNDARY; ip6tables -t mangle -L H7-FRR-BOUNDARY -v -n "
        "2>/dev/null; echo LIMIT; ip6tables -t mangle -L H7-FRR-LIMIT -v -n "
        "2>/dev/null; echo FILTER; ip6tables -L FORWARD -v -n 2>/dev/null",
        check=False)
    print(f"DIAG[{label}]:\n{out}")


def wait_module(present: bool, timeout: float = 5.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        _, out = ssh("grep -c '^srv6_core' /proc/modules || true")
        if (out.strip() == "1") == present:
            return True
        time.sleep(0.2)
    return False


def cleanup():
    # Host side first: remove experiment routes and the untrusted address.
    host(f"ip -6 route del {LOC} 2>/dev/null; "
         f"ip -6 route del 2001:db8:5000::/64 2>/dev/null; "
         f"ip -6 addr del {UNTRUSTED}/64 dev {E['H4_JAYNE_UL']} 2>/dev/null",
         check=False)
    # Controller-owned protection first (refuses while the SID exists, so the
    # SID/route is removed below, then the controller is withdrawn again).
    subprocess.run([sys.executable, str(CONTROLLER), "withdraw", "--config",
                    CFG, "--ssh", HOST, "--ssh-user", USER, "--json"],
                   text=True, capture_output=True,
                   env=dict(os.environ, H7_FRR_STATE=STATE))
    ssh(f"ip -6 route del {SID}/128 2>/dev/null; "
        f"ip -6 route del 2001:db8:9001:300::9/128 2>/dev/null; "
        f"ip -6 route del 2001:db8:5000::/64 table 300 2>/dev/null; "
        f"ip link del h7svc0 2>/dev/null; "
        f"pkill -x udp6 2>/dev/null; "
        f"rmmod srv6_core 2>/dev/null; "
        f"rm -rf {WDIR}", check=False)
    subprocess.run([sys.executable, str(CONTROLLER), "withdraw", "--config",
                    CFG, "--ssh", HOST, "--ssh-user", USER, "--json"],
                   text=True, capture_output=True,
                   env=dict(os.environ, H7_FRR_STATE=STATE))
    ssh("ip6tables -t mangle -D PREROUTING -m comment --comment "
        "h7-frr-owned -j H7-FRR-BOUNDARY 2>/dev/null; "
        "ip6tables -D FORWARD -m comment --comment h7-frr-owned "
        "-j H7-FRR-INNER 2>/dev/null; "
        "ip6tables -t mangle -F H7-FRR-BOUNDARY 2>/dev/null; "
        "ip6tables -t mangle -X H7-FRR-BOUNDARY 2>/dev/null; "
        "ip6tables -t mangle -F H7-FRR-LIMIT 2>/dev/null; "
        "ip6tables -t mangle -X H7-FRR-LIMIT 2>/dev/null; "
        "ip6tables -F H7-FRR-INNER 2>/dev/null; "
        "ip6tables -X H7-FRR-INNER 2>/dev/null; "
        "rmmod srv6_core 2>/dev/null", check=False)
    Path(STATE).unlink(missing_ok=True)
    Path("/tmp/h7phys-cfg.json").unlink(missing_ok=True)
    host(f"ip -6 addr show dev {E['H4_JAYNE_UL']} | grep -q {UNTRUSTED} && "
         f"ip -6 addr del {UNTRUSTED}/64 dev {E['H4_JAYNE_UL']}", check=False)
    # Restore the SRv6 ingress sysctls captured before mutation.
    ssh("if [ -f /tmp/h7-seg6-prior ]; then "
        " while read -r path value; do echo \"$value\" > \"$path\"; done "
        " < /tmp/h7-seg6-prior; fi; rm -f /tmp/h7-seg6-prior",
        check=False)


def main() -> int:
    cfg = boundary_config()
    Path(WDIR).mkdir(parents=True, exist_ok=True)
    Path(CFG).write_text(json.dumps(cfg, indent=2) + "\n")
    preflight()
    try:
        # Stage the module and the bounded receiver into the experiment dir.
        subprocess.run(["scp", "-q", str(MODULE),
                        f"{USER}@{HOST}:/tmp/h7srv6_core.ko"], check=True)
        subprocess.run(["scp", "-q", str(UDP_TOOL),
                        f"{USER}@{HOST}:/tmp/h7udp6.upload"], check=True)
        ssh(f"mkdir -p {WDIR}; chmod 700 {WDIR}; "
            f"mv /tmp/h7srv6_core.ko {KO}; mv /tmp/h7udp6.upload {UDP}")
        _, staged = ssh(f"sha256sum {KO}; stat -c %s {KO}; chmod +x {UDP}")
        check("staged module identity",
              MODULE_SHA in staged and str(MODULE_SIZE) in staged,
              staged.strip())
        # SRv6 local processing needs seg6_enabled on the ingress interface
        # (and the all/default knob on this kernel build); capture the prior
        # values for exact restoration.
        ssh("for p in /proc/sys/net/ipv6/conf/all/seg6_enabled "
            f"/proc/sys/net/ipv6/conf/{E['H4_ERX_UL']}/seg6_enabled; do "
            "[ -f \"$p\" ] && echo \"$p $(cat $p)\"; done "
            "> /tmp/h7-seg6-prior; echo 1 > "
            "/proc/sys/net/ipv6/conf/all/seg6_enabled; echo 1 > "
            f"/proc/sys/net/ipv6/conf/{E['H4_ERX_UL']}/seg6_enabled")
        rc, out = ssh(f"insmod {KO}", check=False)
        check("insmod exit status", rc == 0, f"rc={rc} {out.strip()}")
        loaded = wait_module(True)
        _, lsm = ssh("grep '^srv6_core' /proc/modules || true; "
                     "dmesg | tail -3")
        print("MODULE_DIAG:\n" + lsm.strip())
        check("qualified module present in /proc/modules", loaded,
              lsm.splitlines()[0] if lsm.splitlines() else "")
        # Install protection before any forwarding state exists: the SID is
        # not yet in the kernel when the boundary is verified.
        ctl = [sys.executable, str(CONTROLLER)]
        env2 = dict(os.environ, H7_FRR_STATE=STATE)
        inst = subprocess.run(ctl + ["install", "--config", CFG, "--ssh",
                                     HOST, "--ssh-user", USER, "--json"],
                              text=True, capture_output=True, env=env2)
        print("INSTALL:", inst.stdout.strip(), inst.stderr.strip())
        installed = '"ok": true' in inst.stdout
        check("physical boundary installs and verifies", installed)
        _, pre_sid = ssh(f"ip -6 route show {SID}/128", check=False)
        check("protection exists before the SID is installed",
              installed and pre_sid.strip() == "", pre_sid.strip())
        # A veth pair gives the End.DT6 service table a peer device: the
        # decapsulated packet leaves h7svc0 and is delivered locally on the
        # service address assigned to h7svc1.  A dummy/lo anchor is rejected
        # or blackholed by this legacy dataplane.
        ssh("ip link del h7svc0 2>/dev/null; "
            "ip link add h7svc0 type veth peer name h7svc1; "
            "ip link set h7svc0 up; ip link set h7svc1 up; "
            f"ip -6 addr replace {SVC}/128 dev h7svc1; "
            f"ip -6 route replace {SID}/128 encap seg6local action End.DT6 "
            "table 300 dev h7svc0; "
            "ip -6 route replace 2001:db8:5000::/64 dev h7svc0 table 300")
        _, sidline = ssh(f"ip -6 route show {SID}/128")
        check("SID installed with the expected action",
              "End.DT6" in sidline and "table 300" in sidline,
              sidline.strip())
        ssh(f"pkill -x udp6 2>/dev/null; "
            f"nohup {UDP} recv {SVC_PORT} 90 >{RXLOG} 2>&1 &")
        # Host: experiment routes.  The untrusted source address is added
        # only for its own test: on this kernel the encapsulated packet's
        # outer source follows address selection, so leaving both addresses
        # present would make the trusted test use the untrusted address.
        host(f"ip -6 route replace {LOC} via {E['H4_ERX_UL_ADDR']} "
             f"src {TRUSTED} dev {E['H4_JAYNE_UL']}")
        # Pin the outer source: with both the trusted and untrusted addresses
        # on the same prefix, source selection could otherwise choose the
        # untrusted address and the boundary would correctly drop the packet.
        host("ip -6 route replace 2001:db8:5000::/64 encap seg6 mode encap "
             f"segs {SID} src {TRUSTED} dev {E['H4_JAYNE_UL']}")
        if installed:
            send(TRUSTED, marker="trusted")
            time.sleep(2)
            r1 = rxcount()
            diag("trusted")
            check("trusted source delivered on hardware", r1 >= 1, f"rx={r1}")
            host(f"ip -6 addr replace {UNTRUSTED}/64 nodad "
                 f"dev {E['H4_JAYNE_UL']}")
            send(UNTRUSTED, marker="untrusted")
            time.sleep(2)
            r2 = rxcount()
            check("untrusted source contained on hardware", r2 == r1,
                  f"rx={r2}")
            host(f"ip -6 addr del {UNTRUSTED}/64 "
                 f"dev {E['H4_JAYNE_UL']}")
            send(TRUSTED, count=40, marker="burst")
            time.sleep(3)
            r3 = rxcount()
            diag("burst")
            check("aggregate limiter enforced on hardware", r3 - r2 < 40,
                  f"rx_delta={r3 - r2}")
            wd = subprocess.run(ctl + ["withdraw", "--config", CFG, "--ssh",
                                       HOST, "--ssh-user", USER, "--json"],
                                text=True, capture_output=True, env=env2)
            check("withdraw refused while SID installed",
                  '"ok": false' in wd.stdout)
            ssh(f"ip -6 route replace 2001:db8:9001:300::9/128 "
                "encap seg6local action End.DT6 table 300 dev lo "
                "2>/dev/null || true")
            scan = subprocess.run(ctl + ["scan", "--config", CFG, "--ssh",
                                         HOST, "--ssh-user", USER, "--json"],
                                  text=True, capture_output=True, env=env2)
            check("conflict scan reports unregistered hardware state",
                  "unregistered-frr-state" in scan.stdout)
    finally:
        cleanup()
    # Restoration checks after cleanup.
    _, cfg_hash = ssh("sha256sum /config/config.boot", check=False)
    check("production config hash unchanged",
          BASELINE_CONFIG in cfg_hash, cfg_hash.strip())
    _, left = ssh("ip -6 route show | grep -c 'proto 99\\|seg6local'",
                  check=False)
    check("no experimental forwarding remains", left.strip() in ("0", ""),
          left.strip())
    _, chains = ssh("ip6tables -t mangle -S | grep -c H7-FRR; "
                    "ip6tables -S | grep -c H7-FRR", check=False)
    check("no experiment chains remain",
          all(x.strip() in ("0", "") for x in chains.splitlines()),
          chains.replace("\n", ","))
    _, mod = ssh("grep -c '^srv6_core' /proc/modules || true", check=False)
    check("qualified module unloaded", mod.strip() == "0", mod.strip())
    _, files = ssh(f"ls -d {WDIR} {KO} {UDP} {RXLOG} 2>/dev/null",
                   check=False)
    check("experiment files removed", files.strip() == "", files.strip())
    bad = [n for n, ok in RESULTS if not ok]
    print(f"H9PHYS_RESULT pass={len(RESULTS) - len(bad)} fail={len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
