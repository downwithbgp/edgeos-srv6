# H4 off-device rehearsal

Status: **PASS — OFF-DEVICE REHEARSAL.** The physical run was subsequently executed; the
H4 decision is **FAIL** at H4-A; see [`results.md`](results.md).

Two clean R2 macvlan/VXLAN full rehearsals pass at 131/0/4; the pre-R2 hardened runs
(98/0/4) remain recorded below. 12 repeated H4-F checkpoints pass at 184/0 (180 H4-F
records plus 4 teardown records). One intermediate final-harness attempt is preserved and classified as an H4-F
negative-receiver/serial flake (90/2/4; the PTB and unreachable ICMPv6 controls passed; the
negative receiver files were empty). The flake is not counted as a PASS. The
negative-receiver readiness/output residual is resolved: READY is published only after
bind, IDs are unique, lifetime is bounded, exit status is recorded and outcomes are
classified explicitly. A deliberately delayed-start reproduction confirms the old
missing-output mechanism.

## 1. Exact vendor artifact on Malta

The exact candidate is SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.

A separate Malta kernel was built from the H3 reference configuration with
`CONFIG_LOCALVERSION="-UBNT"` and `CONFIG_LOCALVERSION_AUTO=n`, giving the matching
vermagic. The exact artifact was then loaded with one ordinary `insmod`:

```
PROBE_KREL 4.14.54-UBNT
srv6_core: loading out-of-tree module taints kernel.
module srv6_core: relocation overflow
PROBE_SRV6_RC=1
insmod: can't insert '/lib/modules/srv6_core.ko': invalid module format
```

The loader rejected the artifact with `relocation overflow`. Loading was **not** forced.
The rehearsal uses the previously qualified H3 Malta reference build, exactly as H3
documented: kernel `1148b496…`, `ipv6.ko` `064011ff…`, module `5f934840…`. The physical
run, if ever authorized, must use the exact candidate. Evidence:
[`../../manifests/h4/evidence/exact-artifact-probe.log`](../../manifests/h4/evidence/exact-artifact-probe.log).

## 2. Minimal reproduction

`scripts/h4/run-minimal.py` runs QEMU and the lab bridges inside one disposable lab
namespace (`h4min`); the modern endpoints are separate disposable namespaces (`h4src`,
`h4svc`). The host initial namespace receives no experimental route, firewall, interface or
forwarding change.

| Stage | Configuration | Result |
|---|---|---|
| T0 | SR-III-C connected interoperability positive control (modern encap -> Malta End.DT6 -> modern receive, plus reverse) | **PASS 5/0** |
| T1 | Minimal H4, one End.DT6 SID, one service table, one workload, private Ethernet, no boundary policy | **PASS 7/0** |

Evidence: [`minimal-t0.log`](../../manifests/h4/evidence/minimal-t0.log),
[`minimal-t1.log`](../../manifests/h4/evidence/minimal-t1.log). The forwarding/seg6
inheritance probe is [`minimal-probe.log`](../../manifests/h4/evidence/minimal-probe.log)
(`6/0`).

## 3. Root cause

The original 37/27 failure was a **harness policy-placement defect**, not an SRv6
implementation defect. The kernel marks every seg6 `ENCAP` lwtunnel with
`LWTUNNEL_STATE_INPUT_REDIRECT`; a forwarded service packet is encapsulated by
`seg6_input()` before netfilter `FORWARD`. The harness's filter `FORWARD` service-egress
catch-all (`-i h4e1i -j DROP`) matched the already-encapsulated outer packet and dropped
it (119 bytes = 55 inner + 40 outer + 24 SRH). The same mechanism dropped the modern
direction at `-i h4j1i`. The corrected policy is in mangle `PREROUTING`, with ND/MLD and
link-local allowances, and the post-decap inner chain is anchored on the real ingress
(`eth0`/`h4j0u`), not the `h4a0` anchor. Full trace:
[`root-cause.md`](root-cause.md).

## 4. Harness

The H4 harness reuses the H3 Malta guest and the SR-III-C connected orchestration: QEMU
Malta 4.14.54 with the H3 reference module, the exact EdgeOS `ip` and `ip6tables` runtime,
and a host native 6.8 endpoint with namespaces. All lab state is inside disposable
namespaces (`h4lab`, `h4j0`, `h4j1`, `h4j2`, `h4decoy`); QEMU runs inside `h4lab`. The
host initial namespace is untouched.

Executed components:

- `test/h4/h4-legacy.sh`: namespaces, veths, SID anchor `h4a0`, service addresses on the
  service veths, main-table decoy, `End.DT6`/`End.X`, `tunsrc`, `seg6_enabled`, exact
  boundary chains, setup/cleanup/debug/helpers, and readiness-gated `recv-bg`/`recv-state`
  receiver records.
- `test/h4/h4-init`: Malta init, EdgeOS runtime extraction, IPv6/netfilter/SRv6 modules,
  serial shell.
- `scripts/h4/run-rehearsal.py`: runtime/initramfs build, lab namespaces, QEMU serial
  control, H4-A..H4-G, counters, teardown, normal removal, readiness/exit-status receiver
  collection and outcome classification.
- `scripts/h4/run-minimal.py`: isolated minimal reproduction (T0/T1).
- `--only`, `--skip-inner` and `--repeat-f` debug/repetition modes.

## 4a. H4-F negative-receiver hardening

The original flake was a readiness/collection race, not a dataplane failure: the harness
started the guest receiver in the background, slept one second and then polled a fixed
14-second window. A delayed receiver start could miss that window while the receiver later
timed out. The corrected mechanism:

- publishes `READY` only after the receiver's port appears in the target namespace's
  `/proc/net/udp6` socket table;
- uses a unique per-test identifier in the receiver file names, the UDP payload marker and
  the sniff marker;
- bounds the receiver lifetime with a watchdog and records `LIFETIME_EXCEEDED`;
- records the receiver's real exit status in a separate status file;
- classifies outcomes explicitly as `TIMEOUT`, `MISSING_OUTPUT`, `COLLECTOR_FAILURE`,
  `RECEIVER_STARTUP_FAILURE`, `RECEIVER_LIFETIME_EXCEEDED`, `DELIVERED` or
  `EXIT_STATUS_MISMATCH`;
- requires explicit `TIMEOUT` plus exit status 1 and an independent ICMPv6
  type/destination/marker capture for a negative PASS; missing output is never counted as
  successful non-delivery.

The delayed-start reproduction
([`rehearsal-flake-repro.log`](../../manifests/h4/evidence/rehearsal-flake-repro.log))
injects a 12-second receiver start delay. It reproduces the old signature: both negative
cases return an empty receiver file at the old 14.4-14.5-second poll, the receiver writes
`TIMEOUT` about 2.1 seconds later, and the independent ICMPv6 type 2/type 1 controls pass.
It is a mechanism reproduction, not a qualification run. The original intermediate flake
log remains preserved unchanged. The reproduction is reproducible from the tree with
`python3 scripts/h4/run-recv-delay-repro.py --delay 12`.

## 5. Executed results

| Run | Result | Evidence |
|---|---|---|
| Full rehearsal, R2 run 1 (macvlan/VXLAN) | **131 pass / 0 fail / 4 observations** | [`evidence/r2-qualify-full-1.log`](../../manifests/h4/evidence/r2-qualify-full-1.log) |
| Full rehearsal, R2 run 2 (macvlan/VXLAN) | **131 pass / 0 fail / 4 observations** | [`evidence/r2-qualify-full-2.log`](../../manifests/h4/evidence/r2-qualify-full-2.log) |
| Full rehearsal, pre-R2 hardened run 1 | **98 pass / 0 fail / 4 observations** | [`evidence/rehearsal-hardened.log`](../../manifests/h4/evidence/rehearsal-hardened.log) |
| Full rehearsal, pre-R2 hardened run 2 | **98 pass / 0 fail / 4 observations** | [`evidence/rehearsal-hardened-repeat.log`](../../manifests/h4/evidence/rehearsal-hardened-repeat.log) |
| Repeated H4-F checkpoints (12) | **184 pass / 0 fail / 0 other** (180 H4-F records plus 4 teardown); explicit TIMEOUT/exit 1 in every negative case | [`evidence/rehearsal-f-stress.log`](../../manifests/h4/evidence/rehearsal-f-stress.log) |
| Abort drill (R2) | **`H4_ABORTED checkpoint=H4-B`; verified teardown** | [`evidence/r2-drill-abort.log`](../../manifests/h4/evidence/r2-drill-abort.log) |
| Preserve-mode drill (R2) | exit 3; lab state retained and snapshotted | [`evidence/r2-drill-preserve.log`](../../manifests/h4/evidence/r2-drill-preserve.log), [snapshot](../../manifests/h4/evidence/r2-drill-preserve-state.snapshot.txt) |
| Failure drills (R2) | partial setup (before/after boundary), route-removal guest+host, sysctl-restoration guest+host, boundary-set mismatch guest+host, module-drain: all fail closed and retain the boundary | [`evidence/r2-drill-*`](../../manifests/h4/evidence/) |
| Abort drill (pre-R2) | **`H4_ABORTED checkpoint=H4-B`; verified teardown** | [`evidence/abort-drill.log`](../../manifests/h4/evidence/abort-drill.log) |
| Pre-hardening clean run 1 | 92 pass / 0 fail / 4 observations | [`evidence/rehearsal.log`](../../manifests/h4/evidence/rehearsal.log) |
| Pre-hardening clean run 2 | 92 pass / 0 fail / 4 observations | [`evidence/rehearsal-repeat.log`](../../manifests/h4/evidence/rehearsal-repeat.log) |
| Original intermediate attempt (classified flake) | 90 pass / 2 fail / 4 observations; the PTB/unreach ICMPv6 controls passed; the negative receiver files were empty | [`evidence/rehearsal-flake.log`](../../manifests/h4/evidence/rehearsal-flake.log) |
| Delayed-start reproduction | old poll empty; `TIMEOUT` about 2.1s later; ICMPv6 type 2/type 1 controls pass; mechanism reproduction only | [`evidence/rehearsal-flake-repro.log`](../../manifests/h4/evidence/rehearsal-flake-repro.log) |

Working:

- H4-A underlay ICMPv6, neighbour discovery, MTU 1430 and locator routes.
- H4-B/H4-C bidirectional UDP and TCP with outer SRH and inner capture.
- H4-D multi-segment End.X delivery and DA/SL transitions.
- H4-E selected SID/table, service 1/2 isolation, main-table decoy, empty table,
  withdrawal and reverse delivery.
- H4-F withdrawal/recovery, PMTUD/PTB and ICMPv6 unreachable with readiness-gated,
  exit-status-classified receivers.
- H4-G kernel-generated authorized-SID positive delivery, post-decap inner counter and
  inner drop, untrusted/spoofed/locator/documentation negatives with counters, and
  sender-fragmented authorized/unauthorized cases.
- Normal `rmmod`, verified guest teardown (sysctls, tunsrc, routes, links, namespaces),
  module absence and host-namespace preservation.

Classified observations (not PASSes):

- `UNSUPPORTED`: hand-built SRH-bearing and SRH-less raw injection frames are accepted by
  the legacy boundary but not decapsulated by the legacy End.DT6; the modern-side raw
  injection did not reach the modern End.DT6, so no modern raw-decap claim is made. The
  kernel-generated H4-B/H4-C/H4-D paths are the primary authorized-SID positive controls.
- `NATIVE_REJECTION`: the Destination Options frame is dropped after the boundary allow.
- `NOT_QUALIFIED`: the Hop-by-Hop frame is dropped before the boundary allow.

## 6. Assessment

The off-device H4 rehearsal passes with all mandatory assertions green under the hardened
receiver, and it is repeatable from a freshly initialized lab: two R2 full runs at
131/0/4 and 12 repeated H4-F checkpoints at 184/0 (180 H4-F records plus 4 teardown
records). The negative-receiver readiness/output residual is
resolved; the original flake remains preserved and is reproduced with a delayed start. The
candidate is unchanged; the exact artifact remains rejected by Malta and is never forced.
The stock-core validator residual remains unwaived. No physical execution is authorized and
no security waiver is claimed.

## 7. Required before physical execution

1. Owner authorization per [`authorization-package.md`](authorization-package.md): the
   existing isolated lab VXLAN, the temporary ER-X boundary rules and forwarding, the
   temporary Jayne macvlan attach and the maintenance window.
2. Physical H4 execution under [`runbook.md`](runbook.md); stop at the H4 decision gate.
3. Do not proceed to H5.
