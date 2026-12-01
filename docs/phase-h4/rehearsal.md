# H4 off-device rehearsal

Status: **PASS — OFF-DEVICE. PHYSICAL EXECUTION NOT AUTHORIZED. THE OWNER GATE IS
PREPARED — AWAITING OWNER.**

Two clean final-harness runs pass at 92/0/4; one intermediate final-harness attempt is
preserved and classified as an H4-F negative-receiver/serial flake (90/2/4; the PTB and
unreachable ICMPv6 controls passed; the negative receiver files were empty). The flake is
not counted as a PASS; the negative-receiver readiness/output is a residual harness
hardening item before physical execution.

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
  boundary chains, setup/cleanup/debug/helpers.
- `test/h4/h4-init`: Malta init, EdgeOS runtime extraction, IPv6/netfilter/SRv6 modules,
  serial shell.
- `scripts/h4/run-rehearsal.py`: runtime/initramfs build, lab namespaces, QEMU serial
  control, H4-A..H4-G, counters, teardown and normal removal.
- `scripts/h4/run-minimal.py`: isolated minimal reproduction (T0/T1).
- `--only` and `--skip-inner` debug modes.

## 5. Executed results

| Run | Result | Evidence |
|---|---|---|
| Full rehearsal, clean run 1 | **92 pass / 0 fail / 4 observations** | [`evidence/rehearsal.log`](../../manifests/h4/evidence/rehearsal.log) |
| Full rehearsal, clean run 2 | **92 pass / 0 fail / 4 observations** | [`evidence/rehearsal-repeat.log`](../../manifests/h4/evidence/rehearsal-repeat.log) |
| Abort/preserve drill | **`H4_ABORTED checkpoint=H4-B`; verified teardown** | [`evidence/abort-drill.log`](../../manifests/h4/evidence/abort-drill.log) |
| Intermediate final-harness attempt (classified flake) | **90 pass / 2 fail / 4 observations**; the PTB/unreach ICMPv6 controls passed; the negative receiver files were empty | [`evidence/rehearsal-flake.log`](../../manifests/h4/evidence/rehearsal-flake.log) |

Working:

- H4-A underlay ICMPv6, neighbour discovery, MTU 1430 and locator routes.
- H4-B/H4-C bidirectional UDP and TCP with outer SRH and inner capture.
- H4-D multi-segment End.X delivery and DA/SL transitions.
- H4-E selected SID/table, service 1/2 isolation, main-table decoy, empty table,
  withdrawal and reverse delivery.
- H4-F withdrawal/recovery, PMTUD/PTB and ICMPv6 unreachable.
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

The off-device H4 rehearsal passes with all mandatory assertions green and is repeatable
from a freshly initialized lab. The candidate is unchanged; the exact artifact remains
rejected by Malta and is never forced. The stock-core validator residual remains unwaived.
No physical execution is authorized and no security waiver is claimed.

## 7. Required before physical execution

1. Owner authorization of the existing isolated lab VXLAN, the temporary ER-X boundary
   rules, the temporary Jayne host forwarding allowance and the maintenance window.
2. Physical H4 execution under [`runbook.md`](runbook.md); stop at the H4 decision gate.
3. Do not proceed to H5.
