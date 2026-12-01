# H3 physical execution runbook

Status: **PREPARED — NOT AUTHORIZED — NOT EXECUTED.** This document is not an
authorization. H3 physical execution requires a separate explicit owner decision, a renewed
recovery-readiness confirmation and an appropriate maintenance window. The rehearsal in
[`rehearsal.md`](rehearsal.md) is not physical qualification.

## Preflight status

The off-device preflight has been executed: the preserve-mode drill is **PASS** in Malta,
`make check`, the candidate identity manifest, the harness audit and the invariant-tooling
self-test are **PASS**. The fresh read-only production baseline, router kernel/`veth`
confirmation, concurrency, resources, storage and namespace/interface-name checks are
**BLOCKED** because they require owner-authorized router access. The owner authorization
gate is **AWAITING_OWNER_ACTION**. Do not start P0 mutation until those checks are complete.

## 1. Scope and boundary

One qualified insertion of the exact candidate, one harness run through H3-A to H3-E, one
normal removal. No firmware or bootloader change, no production route/RPDB/firewall/BGP
change, no FRR activation, no persistence, no forced module operation, no automatic retry.

The only experimental objects are four namespaces and their veth pairs, SID routes, service
tables and RAM-backed logs. The initial namespace is never configured for forwarding, SRv6
or tunnel source by the harness.

## 2. Roles and artifacts

| Role | Responsibility |
|---|---|
| Owner | Explicit authorization, maintenance window, physical presence, recovery readiness |
| Operator | Runs the staged commands and records every checkpoint |
| Independently connected observer | Confirms ordinary production connectivity throughout |
| Jayne | Private log, invariant and evidence storage outside Git |

| Artifact | Identity |
|---|---|
| Candidate | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`; 19,452 bytes; vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Firmware | EdgeOS 3.0.1 build 5862409, running image `v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT` |
| EdgeOS `ip` | iproute2 `ss171113`; SHA-256 `a60e853d…` |
| Tools | `udp6`, `tcp6`, `srv6sniff`, `rtnlprobe` built by [`../../scripts/h3/build-tools.sh`](../../scripts/h3/build-tools.sh) |
| Harness | [`../../test/h3/h3-forwarding.sh`](../../test/h3/h3-forwarding.sh) |
| Invariant capture | [`../../scripts/h3/capture-invariants.sh`](../../scripts/h3/capture-invariants.sh) |
| Invariant compare | [`../../scripts/h3/compare-invariants.py`](../../scripts/h3/compare-invariants.py) (run on Jayne) |

The candidate must not change. If the implementation changes, stop and reassess the
applicable H1/H2 qualification requirements.

## 3. P0 — pre-insertion gate

Confirm and record:

- exact firmware, kernel, candidate identity and H2 baseline PASS;
- independent wired recovery access, local power access, owner presence and the verified
  offline recovery package;
- an independently connected production observer and a maintenance window;
- no concurrent VXLAN, SADR, FRR or other qualification experiment;
- `MemAvailable` ≥ 96 MB, rootfs free ≥ 100 MB, `/tmp` free ≥ 64 MB, load average < 6;
- no unexpected `encap seg6`/`seg6local` route; no conflicting `h3*` namespace or interface;
- the stock `veth` module is present in the rootfs and is already loaded at P0; `dummy` is
  not loaded and will not be used;
- kernel taint baseline recorded independently of the module inventory.

If any item fails, stop. Do not load `veth` or `dummy` as a silent fallback. A missing
`veth` is **BLOCKED**; loading stock `veth.ko` is a separately authorized owner action.

Capture the read-only baseline on the router:

```
mkdir -p /tmp/h3/private/invariants
/tmp/h3/bin/capture-invariants.sh pre /tmp/h3/private/invariants/pre
```

Copy the private baseline to Jayne before continuing:

```
scp -r root@<router>:/tmp/h3/private/invariants/pre <jayne>:/private/h3/invariants/pre
```

Start continuous kernel-log collection to Jayne before insertion. Run this from Jayne (or
replace the second SSH target with a local `tee` path):

```
ssh root@<router> 'dmesg -w' | ssh <jayne> 'cat >> /private/h3/dmesg.log'
```

## 4. Staging

Stage only in RAM-backed `/tmp`:

- `/tmp/h3/srv6_core.ko` (mode `0600`);
- `/tmp/h3/bin/{udp6,tcp6,srv6sniff,rtnlprobe}` (mode `0755`);
- `/tmp/h3/h3-forwarding.sh` (mode `0755`);
- `/tmp/h3/bin/capture-invariants.sh` (mode `0755`);
- `/tmp/h3/private/invariants/`.

Verify before insertion:

```
sha256sum /tmp/h3/srv6_core.ko
stat -c '%s' /tmp/h3/srv6_core.ko
modinfo -F vermagic /tmp/h3/srv6_core.ko
sha256sum /tmp/h3/bin/udp6 /tmp/h3/bin/tcp6 /tmp/h3/bin/srv6sniff /tmp/h3/bin/rtnlprobe
```

The candidate hash and size must match the manifest exactly. Do not install the module under
`/lib/modules`; do not create `/etc/modules` or `/etc/modprobe.d` entries.

## 5. P1 — insertion gate

One normal insertion only:

```
insmod /tmp/h3/srv6_core.ko
```

Record the return status and verify:

- `srv6_core` is present in `/proc/modules` with refcount 0;
- `/sys/module/srv6_core/taint` and `/proc/sys/kernel/tainted` are recorded independently;
- no seg6/seg6local route appeared;
- `net.ipv6.conf.all.forwarding`, `seg6_enabled`, configuration hash, RPDB, links,
  addresses, firewall, BGP and VXLAN state are unchanged;
- the already-loaded `veth` module is unchanged.

Capture `p1` invariants:

```
/tmp/h3/bin/capture-invariants.sh p1 /tmp/h3/private/invariants/p1
```

If the capture prints `H3_INVARIANTS_INCOMPLETE`, stop; a missing or `UNAVAILABLE` firewall,
BGP, routing, link or sysctl source is not a PASS. Copy the capture to Jayne and compare
with `pre` using `compare-invariants.py`. If the comparison reports a change, stop before
the harness. The out-of-tree taint is expected and is reported separately; it is not an
invariant failure.

## 6. Harness execution

Run the harness from the router's initial namespace:

```
H3_IP=/sbin/ip \
H3_TOOLS=/tmp/h3/bin \
H3_LOG_DIR=/tmp/h3/logs \
H3_REQUIRE_STORAGE=1 \
H3_MAX_SECONDS=900 \
H3_CHECKPOINT_HOOK='/tmp/h3/bin/capture-invariants.sh "checkpoint-${H3_CHECKPOINT:-unknown}"' \
	sh /tmp/h3/h3-forwarding.sh
```

The harness checks its 900-second deadline at checkpoint boundaries and before each
capture/receiver start, and tears down the experimental namespaces on a normal checkpoint
failure. Do not impose an outer timeout shorter than the harness deadline; if one is used,
allow at least 60 seconds for teardown.

Expected output shape:

```
H3_A_RESULT PASS|FAIL pass=N fail=N
H3_B_RESULT ...
H3_C_RESULT ...
H3_D_RESULT ...
H3_E_RESULT ...
H3_TEARDOWN_RESULT PASS|FAIL
H3_COMPLETE | H3_ABORTED checkpoint=...
H3_OVERALL_RESULT pass=N fail=N skip=N
```

After each checkpoint, copy `/tmp/h3/private/invariants/checkpoint-H3-*` to Jayne and run:

```
python3 scripts/h3/compare-invariants.py <baseline> <checkpoint>
```

The comparator fails closed on a missing required file, an `UNAVAILABLE` source, an empty
required file or a changed invariant. If it reports a change, stop. The independent observer
confirms production connectivity after each checkpoint. If any checkpoint fails, the harness
aborts at that checkpoint; do not retry the physical experiment.

## 7. Runtime monitoring and abort policy

Continuously observe the kernel diagnostic stream, CPU/load, available memory, module
refcount, production BGP adjacency, production management reachability, independent
production connectivity and existing VXLAN state.

Abort immediately on:

- unexpected kernel `WARNING`, `BUG`, `Oops`, refcount, lockdep or use-after-free
  diagnostic;
- unexpected production route, RPDB, firewall or configuration change;
- production connectivity degradation;
- unexpected module references;
- resource exhaustion;
- any failed forwarding checkpoint;
- any namespace-isolation boundary violation.

Two modes are distinguished:

- **Normal checkpoint failure** without a kernel anomaly: the harness deletes the four
  experimental namespaces, preserves logs and does not remove the module. Stop.
- **Kernel anomaly or isolation violation:** the harness prints `H3_ABORT_MODE preserve` and
  does not delete namespaces or remove the module. Preserve state, capture the console and
  kernel log, and coordinate recovery with the owner. Namespace deletion exercises the
  module's netns-exit path; do not do it while the kernel is suspect.

No forced removal, no ABI bypass, no blind continuation after management-connectivity loss.

## 8. Removal and post-removal verification

Only after the harness reports teardown PASS and refcount 0:

1. Verify `H3_TEARDOWN_READY_FOR_RMMOD refs=0` (or `/proc/modules` field 3 is `0`), the
   four namespaces are absent, no `h3*` link exists in the initial namespace and
   `/var/run/netns` has no `h3*` entry.
2. Perform one normal removal:
   `rmmod srv6_core`.
3. Verify absence by `/proc/modules` and `/sys/module/srv6_core`, **not** by the `rmmod`
   exit status. This repository recorded BusyBox `rmmod` returning 0 while the module
   remained loaded.
4. If references remain, stop and coordinate recovery. Never force removal.

Capture `pre-removal` and `post` invariants; copy them to Jayne and compare with `pre`:

```
/tmp/h3/bin/capture-invariants.sh pre-removal /tmp/h3/private/invariants/pre-removal
# one rmmod here
/tmp/h3/bin/capture-invariants.sh post /tmp/h3/private/invariants/post
```

Verify config hash, RPDB, routes (allowing ordinary RA lifetime countdowns), firewall policy,
module set, links/addresses, BGP adjacency and VXLAN state. Document the expected persistent
kernel taint separately. Confirm independent production connectivity.

## 9. Cleanup and evidence

Before removing temporary files, copy `/tmp/h3/logs`, `/tmp/h3/private`, the kernel log and
the observer record to Jayne. Then remove `/tmp/h3` and verify absence. Verify no
`/etc/modules`, `/etc/modprobe.d` or `/lib/modules` persistence.

Publish only audited, publication-safe evidence to the development branch: hashes, statuses
and documentation-prefix packet decode lines. Do not publish production addresses, ASNs,
hostnames, serial numbers, credentials or raw kernel-log excerpts. Update draft PR #1; do not
merge, tag, release or publish binaries.

## 10. Bounds

Maximum harness duration 900 seconds. Bounded traffic: 13 UDP datagrams and one TCP
exchange. Two-second capture/receiver settle; six-second capture window (two matching
frames for ICMPv6 error cases); positive receive window eight seconds; negative receive
window four seconds; per-`ip` command bound ten seconds; module-reference drain bound thirty
seconds. No throughput, packet-rate or performance benchmarking.

## 11. Owner actions — awaiting owner action

- Explicit H3 authorization and a maintenance window, separate from H2.
- Renewed recovery-readiness confirmation and the verified offline recovery package.
- Owner presence, local power access and independent wired recovery access.
- An independently connected production observer.
- No concurrent VXLAN, SADR, FRR or other qualification experiment.
- Private evidence storage on Jayne and agreement on the publication-safe subset.

A documented procedure and a Malta rehearsal are not physical qualification. The H3
decision gate remains **NOT REACHED** until the physical execution and teardown evidence
exist.
