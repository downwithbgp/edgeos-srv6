#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H7-P off-device shared-FRR-runtime ownership and lifecycle lab.

The lab distinguishes two things that are easy to conflate:

* **Shared binary distribution** -- one ``edgeos-frr-runtime`` package and
  one versioned prefix/manifest are used by both consumers (the H7 SRv6
  extension and the EVPN extension).
* **Shared running daemon instances** -- the consumers do *not* share a
  daemon process, pathspace, generated configuration or BGP listener.  Each
  consumer has its own instance and must refuse duplicate activation.

It also exercises the runtime lifecycle contract:

* a shared consumer lock held for each active instance;
* an exclusive package lock blocked while any consumer is active;
* a package transaction marker that fails new consumers closed;
* ``--recover`` refusing while a consumer is active and removing only a
  stale marker when none is.

The container uses the image's x86 FRR 10.7.1 daemons behind the qualified
runtime layout; the runtime manifest is checked as the package identity.
No physical router is touched.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IMAGE = os.environ.get("H7_FRR_IMAGE", "evpn-frr-lab:10.7.1")
NAME = "h7own"
RUNTIME_SRC = (REPO / ".work" / "sr-iv-b" / "malta-frr-runtime" / "usr" /
               "lib" / "edgeos-frr" / "10.7.1")
MANIFEST_SRC = RUNTIME_SRC / "share" / "edgeos-frr-runtime.manifest"
HOLD_SRC = RUNTIME_SRC / "bin" / "edgeos-frr-runtime-hold"
EVPN_CONTROL = Path("/home/vadim/edgeos-vxlan/packages/edgeos-evpn/"
                    "debian/control")
EVIDENCE = Path("manifests/h7/evidence/h7p-runtime-ownership-lab.log")
RUNTIME = "/usr/lib/edgeos-frr"
PREFIX = f"{RUNTIME}/10.7.1"
CURRENT = f"{RUNTIME}/current"
RUNDIR = "/run/edgeos-frr"
LOCK = f"{RUNDIR}/.lifecycle.lock"
MARKER = f"{RUNDIR}/.lifecycle.package"
CONSUMERS = f"{RUNDIR}/.lifecycle.consumers"
H7_PORT, EVPN_PORT = 1179, 1180
H7_DAEMONS = ["mgmtd", "zebra", "staticd", "bgpd"]
EVPN_DAEMONS = ["mgmtd", "zebra", "bgpd"]
ERX_AVAILABLE_KB = 110092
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


def sh(cmd: str, check_rc: bool = True, timeout: int = 180) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n{out[-3000:]}")
    return r.returncode, out


def de(script: str, check_rc: bool = True, timeout: int = 120) -> tuple[int, str]:
    return sh(f"docker exec {NAME} sh -c {shlex.quote(script)}",
              check_rc=check_rc, timeout=timeout)


def manifest() -> dict:
    data: dict[str, str] = {}
    for line in MANIFEST_SRC.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        k, _, v = line.partition("=")
        if k:
            data[k] = v
    return data


def evpn_dependency() -> str:
    text = EVPN_CONTROL.read_text()
    m = re.search(r"edgeos-frr-runtime\s*\(=\s*([^)]+)\)", text)
    return m.group(1).strip() if m else ""


def setup_container() -> None:
    sh(f"docker rm -f {NAME}", check_rc=False)
    r = subprocess.run(
        ["docker", "run", "-d", "--name", NAME, "--network", "none",
         "--privileged", "--entrypoint", "sleep", IMAGE, "infinity"],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"cannot start container: {r.stdout}{r.stderr}")
    de(f"mkdir -p {PREFIX}/bin {PREFIX}/share {RUNDIR} "
       f"/etc/frr/h7 /etc/frr/evpn0 /tmp/h7own")
    for src, dst in ((MANIFEST_SRC, f"{PREFIX}/share/edgeos-frr-runtime.manifest"),
                     (HOLD_SRC, f"{PREFIX}/bin/edgeos-frr-runtime-hold")):
        subprocess.run(["docker", "cp", str(src), f"{NAME}:{dst}"], check=True,
                       capture_output=True)
    de(f"chmod 0755 {PREFIX}/bin/edgeos-frr-runtime-hold; "
       f"for d in mgmtd zebra bgpd staticd; do "
       f"ln -sf /usr/lib/frr/$d {PREFIX}/bin/$d; done; "
       f"ln -sf /usr/bin/vtysh {PREFIX}/bin/vtysh; "
       f"ln -sfn 10.7.1 {CURRENT}; "
       f"printf 'service integrated-vtysh-config\\n' > /etc/frr/h7/vtysh.conf; "
       f"printf 'service integrated-vtysh-config\\n' > /etc/frr/evpn0/vtysh.conf; "
       f": > /etc/frr/h7/frr.conf; : > /etc/frr/evpn0/frr.conf")


def write_configs() -> None:
    configs = {
        "h7": {
            "zebra": "hostname h7\nsegment-routing\n srv6\n  locators\n"
                     "   locator LOC\n    prefix 2001:db8:9001:a00::/64\n"
                     "   exit\n  exit\n exit\nexit\n",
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
    for ns, files in configs.items():
        for daemon, text in files.items():
            local = Path(f"/tmp/h7own-{ns}-{daemon}.conf")
            local.write_text(text)
            subprocess.run(["docker", "cp", str(local),
                            f"{NAME}:/etc/frr/{ns}/{daemon}.conf"],
                           check=True, capture_output=True)


def start_hold(ns: str, version: str, profile: str) -> tuple[int, str]:
    return de(
        f"nohup {CURRENT}/bin/edgeos-frr-runtime-hold --instance {ns} "
        f"--runtime-prefix {CURRENT} --expect-version {version} "
        f"--expect-profile {profile} -- sleep 600 "
        f">/tmp/h7own/hold-{ns}.log 2>&1 & echo $!", check_rc=False)


def wait_active(ns: str, timeout: float = 20) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        rc, _ = de(f"test -f {CONSUMERS}/{ns}.active/record", check_rc=False)
        if rc == 0:
            return True
        time.sleep(0.5)
    return False


def stop_holds() -> None:
    # Kill by the activation record PIDs, not by a pattern: a pkill -f
    # pattern would also match the docker-exec shell that carries it.
    de(f"for f in {CONSUMERS}/*/record; do "
       f"[ -f \"$f\" ] || continue; "
       f"pid=$(awk -F= '$1 == \"pid\" {{print $2}}' \"$f\"); "
       f"[ -n \"$pid\" ] && kill -TERM \"$pid\" 2>/dev/null || true; "
       f"done", check_rc=False)
    time.sleep(2)


def start_daemons(ns: str, daemons: list[str], port: int | None) -> None:
    for daemon in daemons:
        common = (f"-N {ns} -d -i {RUNDIR}/frr/{ns}/{daemon}.pid "
                  f"-u root -g root --log file:/tmp/h7own/{ns}-{daemon}.log "
                  f"--log-level info")
        if daemon == "mgmtd":
            args = common
        elif daemon == "bgpd":
            args = (f"{common} -z {RUNDIR}/frr/{ns}/zserv.api "
                    f"-p {port} -f /etc/frr/{ns}/bgpd.conf")
        elif daemon == "staticd":
            # This FRR 10.7.1 staticd build has no -f config option.
            args = f"{common} -z {RUNDIR}/frr/{ns}/zserv.api"
        else:
            args = (f"{common} -z {RUNDIR}/frr/{ns}/zserv.api "
                    f"-f /etc/frr/{ns}/{daemon}.conf")
        de(f"{CURRENT}/bin/{daemon} {args} </dev/null "
           f">>/tmp/h7own/{ns}-{daemon}.out 2>&1; true")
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


def stop_daemons(ns: str) -> None:
    de(f"for f in {RUNDIR}/frr/{ns}/*.pid; do "
       f"[ -f \"$f\" ] && kill -TERM $(cat \"$f\") 2>/dev/null || true; done; "
       f"sleep 1; rm -f {RUNDIR}/frr/{ns}/*.pid {RUNDIR}/frr/{ns}/*.vty "
       f"{RUNDIR}/frr/{ns}/zserv.api")


def rss(ns: str, daemons: list[str]) -> int:
    total = 0
    for daemon in daemons:
        _, out = de(
            f"pid=$(cat {RUNDIR}/frr/{ns}/{daemon}.pid 2>/dev/null); "
            f"[ -n \"$pid\" ] && awk '/^VmRSS:/ {{print $2}}' "
            f"/proc/$pid/status 2>/dev/null || true", check_rc=False)
        value = out.strip().splitlines()
        if value and value[0].isdigit():
            total += int(value[0])
    return total


def main() -> int:
    emit("H7-P shared-runtime ownership/lifecycle lab "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"image={IMAGE}")
    if not MANIFEST_SRC.is_file() or not HOLD_SRC.is_file():
        raise SystemExit("missing qualified runtime manifest or hold tool")
    data = manifest()
    dep = evpn_dependency()
    version = data.get("package-version", "")
    profile = data.get("target-profile", "")
    emit("RUNTIME_MANIFEST " +
         " ".join(f"{k}={data.get(k, '')}" for k in
                  ("package-version", "frr-version", "target-profile",
                   "runtime-prefix", "lifecycle-helper")))
    emit(f"EVPN_RUNTIME_DEPENDENCY {dep}")
    check("the runtime manifest is the EVPN-pinned version",
          version == dep, f"{version} vs {dep}")
    check("the runtime is the qualified FRR 10.7.1 build",
          data.get("frr-version") == "10.7.1", data.get("frr-version", ""))
    check("the runtime target profile is the ER-X profile",
          profile == "er-x-edgeos3.0.1-4.14.54-UBNT-mipsel", profile)

    setup_container()
    try:
        rc, resolved = de(f"readlink -f {CURRENT}", check_rc=False)
        check("the current runtime link resolves to one versioned prefix",
              rc == 0 and resolved.strip() == PREFIX, resolved.strip())
        rc, _ = de(f"test -x {CURRENT}/bin/edgeos-frr-runtime-hold",
                   check_rc=False)
        check("the runtime lifecycle hold tool is executable", rc == 0)

        start_hold("h7", version, profile)
        start_hold("evpn0", version, profile)
        h7_active = wait_active("h7")
        evpn_active = wait_active("evpn0")
        check("both consumer instances are active under the runtime lifecycle manager",
              h7_active and evpn_active)
        _, records = de(f"for f in {CONSUMERS}/*/record; do echo ===$f; "
                        f"cat \"$f\"; done", check_rc=False)
        emit("CONSUMER_RECORDS\n" + records)
        check("both records name the same runtime version and prefix",
              records.count(f"package-version={version}") == 2
              and records.count(f"runtime-prefix={PREFIX}") == 2)

        rc, _ = de(f"flock -n -x {LOCK} true", check_rc=False)
        check("the exclusive package lock is blocked while both consumers run",
              rc != 0)
        rc, out = de(f"{CURRENT}/bin/edgeos-frr-runtime-hold --instance h7 "
                     f"--runtime-prefix {CURRENT} -- true", check_rc=False)
        check("a duplicate h7 instance is refused (no shared daemon instance)",
              rc != 0 and "already active" in out, out.strip()[-160:])
        rc, out = de(f"{CURRENT}/bin/edgeos-frr-runtime-hold --recover",
                     check_rc=False)
        check("runtime recovery refuses while consumers are active",
              rc != 0 and "active" in out.lower(), out.strip()[-160:])

        write_configs()
        start_daemons("h7", H7_DAEMONS, H7_PORT)
        start_daemons("evpn0", EVPN_DAEMONS, EVPN_PORT)
        h7_out = wait_ready("h7", H7_DAEMONS)
        evpn_out = wait_ready("evpn0", EVPN_DAEMONS)
        emit("H7_DAEMONS\n" + h7_out)
        emit("EVPN_DAEMONS\n" + evpn_out)
        check("the h7 instance runs its four daemons",
              all(d in h7_out for d in H7_DAEMONS),
              h7_out.replace("\n", " | ")[-200:])
        check("the evpn0 instance runs its three daemons",
              all(d in evpn_out for d in EVPN_DAEMONS),
              evpn_out.replace("\n", " | ")[-200:])
        _, h7_cfg = de(f"/usr/bin/vtysh -N h7 -c 'show running-config' "
                       f"2>/dev/null", check_rc=False)
        _, evpn_cfg = de(f"/usr/bin/vtysh -N evpn0 -c 'show running-config' "
                         f"2>/dev/null", check_rc=False)
        check("the instances have separate generated configurations",
              "hostname h7" in h7_cfg and "hostname evpn" in evpn_cfg
              and h7_cfg != evpn_cfg)
        check("the h7 instance carries the SRv6 locator configuration",
              "segment-routing" in h7_cfg and "2001:db8:9001:a00::/64" in h7_cfg)
        _, listeners = de("ss -ltn 2>/dev/null | awk '{print $4}' "
                          "| grep -E ':(1179|1180|179)$' | sort -u",
                          check_rc=False)
        emit("LISTENERS\n" + listeners)
        check("the two BGP listeners are separate and no vendor port is bound",
              f":{H7_PORT}" in listeners and f":{EVPN_PORT}" in listeners
              and not re.search(r":179$", listeners, re.M))
        _, pids = de(f"find {RUNDIR}/frr/h7 {RUNDIR}/frr/evpn0 -maxdepth 1 "
                     f"-name '*.pid' | sort", check_rc=False)
        emit("PIDS\n" + pids)
        check("pid files live in separate pathspace directories",
              f"{RUNDIR}/frr/h7/" in pids and f"{RUNDIR}/frr/evpn0/" in pids)
        h7_rss = rss("h7", H7_DAEMONS)
        evpn_rss = rss("evpn0", EVPN_DAEMONS)
        combined = h7_rss + evpn_rss
        emit(f"RSS h7={h7_rss} evpn0={evpn_rss} combined={combined}")
        check("the combined instance set fits the measured ER-X envelope",
              combined > 0 and combined + 30720 <= ERX_AVAILABLE_KB,
              f"combined+30MB={combined + 30720} <= {ERX_AVAILABLE_KB}")

        # A package transaction marker must fail a new consumer closed.
        de(f"printf 'pid=999999\\n' > {MARKER}")
        rc, out = de(f"{CURRENT}/bin/edgeos-frr-runtime-hold --instance testpkg "
                     f"--runtime-prefix {CURRENT} -- true", check_rc=False)
        check("a package transaction marker fails a new consumer closed",
              rc != 0 and "package lifecycle operation" in out, out.strip()[-180:])
        rc, out = de(f"{CURRENT}/bin/edgeos-frr-runtime-hold --recover",
                     check_rc=False)
        check("recovery does not clear a marker while consumers are active",
              rc != 0 and "active" in out.lower(), out.strip()[-180:])
        de(f"rm -f {MARKER}")

        stop_daemons("h7")
        stop_daemons("evpn0")
        stop_holds()
        _, active_dirs = de(f"ls {CONSUMERS} 2>/dev/null || true",
                            check_rc=False)
        check("stopping the consumers releases the instance activation dirs",
              active_dirs.strip() == "", active_dirs.strip())
        rc, _ = de(f"flock -n -x {LOCK} true", check_rc=False)
        check("the exclusive package lock is available after all consumers stop",
              rc == 0)

        # Stale marker recovery when no consumer is active.
        de(f"printf 'pid=999999\\n' > {MARKER}")
        rc, out = de(f"{CURRENT}/bin/edgeos-frr-runtime-hold --instance stalechk "
                     f"--runtime-prefix {CURRENT} -- true", check_rc=False)
        check("a stale package marker blocks a new consumer",
              rc != 0 and "marker present" in out, out.strip()[-160:])
        rc, out = de(f"{CURRENT}/bin/edgeos-frr-runtime-hold --recover",
                     check_rc=False)
        check("recovery removes a stale marker when no consumer is active",
              rc == 0 and "removed stale package marker" in out, out.strip()[-160:])
        start_hold("stalechk", version, profile)
        ok = wait_active("stalechk")
        check("a consumer starts after stale-marker recovery", ok)
        stop_holds()
        rc, _ = de(f"flock -n -x {LOCK} true", check_rc=False)
        check("the lifecycle lock is free at the final teardown", rc == 0)
        _, residual = de(f"ss -ltn 2>/dev/null | grep -E ':(1179|1180)$' || true; "
                         f"ls {RUNDIR}/frr/h7/*.pid {RUNDIR}/frr/evpn0/*.pid "
                         f"2>/dev/null || true", check_rc=False)
        check("no consumer listener or pid remains at teardown",
              residual.strip() == "", residual.strip()[-160:])
    finally:
        sh(f"docker rm -f {NAME}", check_rc=False)
        local = Path("/tmp/h7own-h7-zebra.conf")
        for p in Path("/tmp").glob("h7own-*.conf"):
            p.unlink(missing_ok=True)
        local.unlink(missing_ok=True)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H7RUNTIME_OWNERSHIP_RESULT pass={passed} fail={failed}")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text("\n".join(LOG) + "\n")
    emit(f"EVIDENCE {EVIDENCE}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
