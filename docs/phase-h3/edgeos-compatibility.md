# H3 EdgeOS compatibility record

Status: **PASS — physical and off-device.** The exact EdgeOS 3.0.1 `ip` binary was
extracted from the official firmware archive, exercised in the Malta 4.14.54 reference, and
then used for the physical H3 harness on the ER-X. The router's `/sbin/ip` matches the
extracted binary: `a60e853d…`, `ip utility, iproute2-ss171113`.

## Exact userland

| Item | Value |
|---|---|
| Firmware archive | `ER-e50.v3.0.1.5862409.tar` |
| Firmware SHA-256 | `e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d` |
| `ip` binary | `/sbin/ip` |
| `ip` SHA-256 | `a60e853dd0652bad0ed1557e90d89c904a196fac43993dcb4557a32e01142c15` |
| iproute2 identification | `ip utility, iproute2-ss171113` |
| Runtime | glibc 2.24 (`/lib/ld.so.1` → `mipsel-linux-gnu/ld-2.24.so`) |

The full harness printed `H3_IP_VERSION ip utility, iproute2-ss171113` from the extracted
binary inside the Malta guest. The static MIPS test tools are staged separately; the
harness does not depend on the EdgeOS `tcpdump`, `nc` or Python.

## Grammar and utilities exercised

| Capability | Result |
|---|---|
| `ip netns add/del/exec`, `ip -n NS` | exercised by the harness |
| `ip link add A type veth peer name B` | **accepted** (`H3_VETH_GRAMMAR=primary`) |
| `ip link add ... netns NS` | exercised |
| `ip -6 addr add ... nodad` | exercised |
| `ip -6 route add/replace/del/show/get` | exercised |
| `encap seg6 mode encap segs A,B` | exercised |
| `encap seg6local action End` | exercised |
| `encap seg6local action End.X nh6` | exercised |
| `encap seg6local action End.DT6 table N` | exercised |
| `ip -6 route show table N` | exercised |
| `ip -6 route ... from ADDR table N` | exercised |
| `ip sr tunsrc set/show` | exercised |
| `ping6 -c -W` | exercised |
| `timeout -t SECS PROG` | Malta BusyBox form exercised; physical EdgeOS lacks `timeout`, so the static Malta BusyBox applet was staged in `/tmp/h3/bin` as a userspace-only harness dependency. |
| `df`, `stat`, `awk`, `sed`, `grep`, `sort`, `head`, `tail`, `wc`, `tr`, `cut`, `date`, `readlink`, `rm`, `sleep`, `kill`, `dmesg`, `rmmod` | required by the harness |
| `cmp`/`cksum` | used for initial-namespace invariant comparison |
| `env` | **not required**; the harness uses `sh -c` assignments |

The SR-IV-B grammar fallback (`name A type veth peer name B`, `A type veth peer B`, and
kernel-auto-named `veth0/veth1` followed by rename) remains in the harness but was not used
on the exact EdgeOS binary. It changes only the userspace grammar, not the topology. The
SR-IV-B rejection was from the SR-III-C Malta reference image's static iproute2 build
(iproute2 6.1.0 with a broken veth peer parser), not the shipped EdgeOS `ss171113` binary;
the two records refer to different userland builds.

## Kernel-module dependencies

| Item | Record |
|---|---|
| `veth` | `CONFIG_VETH=m`; stock `veth.ko` is present in the firmware rootfs; the SR-IV baseline recorded it loaded; confirm at P0 |
| `dummy` | `CONFIG_DUMMY=m`; stock `dummy.ko` is present but **not loaded** and is not used |
| Additional modules | none introduced; the harness never calls `insmod` or `modprobe` |

The harness preflight requires `veth` to be present in `/proc/modules`, `/sys/module/veth`
or the kernel symbol table. It does not autoload it. If `veth` is not already loaded, H3 is
**BLOCKED**: loading the stock `veth.ko` is a separately authorized owner action, not a
silent fallback. The physical baseline records the pre-existing `veth` module and teardown
does not unload it.

The SID route anchor is the B2-qualified veth anchor. Loopback is disqualified by the 4.14
route promotion; `dummy` is not loaded.

Physical EdgeOS does not provide a `timeout` command and its BusyBox build lacks the
applet. The harness used the static Malta BusyBox `timeout` applet staged under `/tmp/h3/bin`
(SHA-256 `738509f9…`) as a **userspace-only** dependency; no kernel module was loaded.

## Limits

- This record proves grammar and utility compatibility in the Malta reference and the
  physical harness. It does not prove switch-driver interaction, hardware offload,
  performance, general standards compliance or production service coexistence.
- The Malta guest does not expose `df`; the harness skipped the storage-statistics check
  there. The physical run sets `H3_REQUIRE_STORAGE=1` and fails if storage statistics are
  unavailable.
- The exact EdgeOS routing daemons, firewall userland and management path are not exercised
  by the harness. The physical invariant capture records them read-only; the runbook's
  observer and comparison remain owner/operator steps.
