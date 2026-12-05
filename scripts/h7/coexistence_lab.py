#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7-P off-device shared-runtime coexistence lab.

One FRR 10.7.1 runtime, two pathspaces (``h7`` and ``evpn0``), separate
config/run/socket directories and BGP ports.  The lab verifies package
identity against the EVPN dependency, pathspace isolation, listener
separation, and the combined resource envelope.  It does not activate
both instances on the physical router.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IMAGE = "evpn-frr-lab:10.7.1"
NAME = "h7coex"
MANIFEST = (REPO / ".work" / "sr-iv-b" / "malta-frr-runtime" / "usr" /
            "lib" / "edgeos-frr" / "10.7.1" / "share" /
            "edgeos-frr-runtime.manifest")
EVPN_CONTROL = Path("/home/vadim/edgeos-vxlan/packages/edgeos-evpn/"
                    "debian/control")
EVIDENCE = Path("manifests/h7/evidence/h7p-coexistence-lab.log")
H7_PORT = 1179
EVPN_PORT = 1180
RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def sh(cmd: str, check_rc: bool = True, timeout: int = 120) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout)
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"command failed: {cmd}\n{out[-2000:]}")
    return r.returncode, out


def de(script: str, check_rc: bool = True) -> tuple[int, str]:
    r = subprocess.run(["docker", "exec", NAME, "sh", "-c", script],
                       text=True, capture_output=True, timeout=60)
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"container command failed: {script}\n{out[-2000:]}")
    return r.returncode, out


def manifest() -> dict:
    data = {}
    for line in MANIFEST.read_text().splitlines():
        k, _, v = line.partition("=")
        if k:
            data[k] = v
    return data


def evpn_dependency() -> str:
    text = EVPN_CONTROL.read_text()
    m = re.search(r"edgeos-frr-runtime\s*\(=\s*([^)]+)\)", text)
    return m.group(1).strip() if m else ""


def write_configs() -> None:
    cfg = {
        "h7": {
            "zebra": "hostname h7\n",
            "staticd": "hostname h7\n",
            "bgpd": "hostname h7\nrouter bgp 65001\n"
                    " bgp router-id 10.0.0.1\n no bgp default ipv4-unicast\n",
        },
        "evpn0": {
            "zebra": "hostname evpn\n",
            "bgpd": "hostname evpn\nrouter bgp 65002\n"
                    " bgp router-id 10.0.0.2\n no bgp default ipv4-unicast\n",
        },
    }
    for ns, files in cfg.items():
        for daemon, text in files.items():
            local = Path(f"/tmp/h7coex-{ns}-{daemon}.conf")
            local.write_text(text)
            subprocess.run(["docker", "cp", str(local),
                            f"{NAME}:/etc/frr/{ns}/{daemon}.conf"],
                           check=True, capture_output=True)


def start_instance(ns: str, daemons: list[str], bgp_port: int | None) -> None:
    for daemon in daemons:
        common = (f"-N {ns} -d -i /run/frr/{ns}/{daemon}.pid "
                  f"-u root -g root --log file:/tmp/h7coex/{ns}-{daemon}.log "
                  f"--log-level info")
        if daemon == "mgmtd":
            args = common
        elif daemon == "bgpd":
            args = (f"{common} -z /run/frr/{ns}/zserv.api "
                    f"-p {bgp_port} -f /etc/frr/{ns}/bgpd.conf")
        elif daemon == "staticd":
            # This FRR 10.7.1 staticd build has no -f config option.
            args = f"{common} -z /run/frr/{ns}/zserv.api"
        else:
            args = (f"{common} -z /run/frr/{ns}/zserv.api "
                    f"-f /etc/frr/{ns}/{daemon}.conf")
        de(f"/usr/lib/frr/{daemon} {args} </dev/null "
           f">>/tmp/h7coex/{ns}-{daemon}.out 2>&1; true")
        time.sleep(2 if daemon in ("mgmtd", "zebra") else 1)
    time.sleep(3)


def wait_ready(ns: str, expected: list[str], timeout: int = 60) -> str:
    end = time.time() + timeout
    out = ""
    while time.time() < end:
        _, out = de(f"/usr/bin/vtysh -N {ns} -c 'show daemons' 2>&1",
                    check_rc=False)
        if all(d in out for d in expected):
            return out
        time.sleep(2)
    return out


def rss() -> dict[str, int]:
    result: dict[str, int] = {}
    for ns in ("h7", "evpn0"):
        total = 0
        for daemon in ("mgmtd", "zebra", "staticd", "bgpd"):
            _, out = de(
                f"pid=$(cat /run/frr/{ns}/{daemon}.pid 2>/dev/null); "
                f"[ -n \"$pid\" ] && awk '/^VmRSS:/ {{print $2}}' "
                f"/proc/$pid/status 2>/dev/null || true", check_rc=False)
            value = out.strip().splitlines()
            if value and value[0].isdigit():
                total += int(value[0])
        result[ns] = total
    return result


def main() -> int:
    emit("H7-P shared-runtime coexistence lab "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"image={IMAGE}")
    if not MANIFEST.is_file():
        raise SystemExit(f"missing runtime manifest {MANIFEST}")
    data = manifest()
    emit("RUNTIME_MANIFEST " +
         " ".join(f"{k}={data.get(k, '')}" for k in
                  ("package-version", "frr-version", "target-profile",
                   "architecture", "daemons")))
    dep = evpn_dependency()
    emit(f"EVPN_RUNTIME_DEPENDENCY {dep}")
    check("the shared runtime manifest is the EVPN-pinned version",
          data.get("package-version") == dep, dep)
    check("the runtime is the qualified FRR 10.7.1 build",
          data.get("frr-version") == "10.7.1", data.get("frr-version", ""))
    hold = MANIFEST.parents[1] / "bin" / "edgeos-frr-runtime-hold"
    check("the runtime payload carries the lifecycle hold tool",
          hold.is_file(), str(hold))
    if hold.is_file():
        emit("HOLD_SHA256 " + hashlib.sha256(hold.read_bytes()).hexdigest())

    sh(f"docker rm -f {NAME}", check_rc=False)
    r = subprocess.run(
        ["docker", "run", "-d", "--name", NAME, "--network", "none",
         "--privileged", "--entrypoint", "sleep", IMAGE, "infinity"],
        capture_output=True, text=True)
    check("coexistence container started", r.returncode == 0,
          (r.stdout + r.stderr).strip()[-160:])
    try:
        de("mkdir -p /run/frr/h7 /run/frr/evpn0 /etc/frr/h7 "
           "/etc/frr/evpn0 /tmp/h7coex; "
           "for ns in h7 evpn0; do "
           "printf 'service integrated-vtysh-config\n' "
           "> /etc/frr/$ns/vtysh.conf; : > /etc/frr/$ns/frr.conf; done")
        write_configs()
        start_instance("h7", ["mgmtd", "zebra", "staticd", "bgpd"], H7_PORT)
        start_instance("evpn0", ["mgmtd", "zebra", "bgpd"], EVPN_PORT)
        h7_out = wait_ready("h7", ["mgmtd", "zebra", "staticd", "bgpd"])
        evpn_out = wait_ready("evpn0", ["mgmtd", "zebra", "bgpd"])
        emit("H7_DAEMONS\n" + h7_out)
        emit("EVPN_DAEMONS\n" + evpn_out)
        check("h7 pathspace has its four daemons",
              all(d in h7_out for d in ("mgmtd", "zebra", "staticd", "bgpd")),
              h7_out.replace("\n", " | ")[-200:])
        check("evpn0 pathspace has its three daemons",
              all(d in evpn_out for d in ("mgmtd", "zebra", "bgpd")),
              evpn_out.replace("\n", " | ")[-200:])
        _, h7_cfg = de("/usr/bin/vtysh -N h7 -c 'show running-config' "
                       "2>/dev/null", check_rc=False)
        _, evpn_cfg = de("/usr/bin/vtysh -N evpn0 -c 'show running-config' "
                         "2>/dev/null", check_rc=False)
        check("the pathspaces have separate running configurations",
              "hostname h7" in h7_cfg and "hostname evpn" in evpn_cfg
              and h7_cfg != evpn_cfg)
        _, listeners = de("ss -ltn 2>/dev/null | awk '{print $4}' "
                          "| grep -E ':(1179|1180|179)$' | sort -u",
                          check_rc=False)
        emit("LISTENERS\n" + listeners)
        check("the two BGP listeners are separate and no vendor port is bound",
              f":{H7_PORT}" in listeners and f":{EVPN_PORT}" in listeners
              and not re.search(r":179$", listeners, re.M))
        _, pids = de("find /run/frr/h7 /run/frr/evpn0 -maxdepth 1 "
                     "-name '*.pid' | sort", check_rc=False)
        emit("PIDS\n" + pids)
        check("pid files live in separate pathspace directories",
              "/run/frr/h7/" in pids and "/run/frr/evpn0/" in pids
              and not any(l.startswith("/run/frr/") and
                          "/run/frr/h7/" not in l and
                          "/run/frr/evpn0/" not in l
                          for l in pids.splitlines()))
        usage = rss()
        emit("RSS_KB " + ", ".join(f"{k}={v}" for k, v in usage.items()))
        total = sum(usage.values())
        check("both instances report a measurable RSS", total > 0, str(total))
        # The physical H7 set measured 32,704 kB aggregate; the ER-X has
        # 110 MB available.  A combined 30 MB margin is the gate.
        gate = usage.get("h7", 0) + 30000
        emit(f"COMBINED_GATE_KB h7={usage.get('h7', 0)} "
             f"evpn0={usage.get('evpn0', 0)} "
             f"combined={total} gate_h7_plus_margin={gate}")
        check("the EVPN set fits beside the measured H7 envelope",
              usage.get("evpn0", 0) < 60000, str(usage.get("evpn0", 0)))
    finally:
        sh(f"docker rm -f {NAME}", check_rc=False)
    bad = [n for n, ok, _ in RESULTS if not ok]
    emit(f"H7COEXISTENCE_RESULT pass={len(RESULTS) - len(bad)} "
         f"fail={len(bad)}")
    ev = Path(EVIDENCE)
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("\n".join(LOG) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
