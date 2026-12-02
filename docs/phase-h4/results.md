# H4 results and gate status

Status: **OFF-DEVICE REHEARSAL PASS. PHYSICAL EXECUTION NOT AUTHORIZED. THE OWNER GATE IS
PREPARED — AWAITING OWNER.**

## 1. Evidence preservation

H2/H3 evidence is preserved and verified: the H3 manifest checker passes, the 20 physical
packet hashes match `SHA256SUMS`, the five checkpoints sum to 132 plus 19 teardown/invariant
checks = 151 with 0 fail/0 skip, the taint is `0x1001` (`P|O`, pre-existing H2 taint with the
module's own `O` sysfs taint), and execution HEAD `032f4899…` → evidence HEAD `e4dc4b8…` is
recorded in `manifests/h3/physical.json`. H3 was not repeated.

## 2. Discovery and design

Read-only discovery found that the unused ER-X ports have no path to Jayne (a virtio VM),
and that a new VLAN would require an Unraid virtual-network change. The existing isolated lab
VXLAN is the least invasive transport that exercises genuine external ER-X ingress/egress.
The two-endpoint, two-service-network topology, overlapping service prefixes, main-table
decoy, dedicated SID locators, boundary rules and rehearsal plan are in
[`topology.md`](topology.md) and [`security-boundary.md`](security-boundary.md). The H4-R1
transport reassessment is in [`transport-reassessment.md`](transport-reassessment.md).

## 3. Off-device rehearsal

- Exact vendor artifact probe on the `-UBNT` Malta kernel: **rejected** with
  `relocation overflow`; not forced; H3 Malta reference fallback used.
- **Two clean R2 macvlan/VXLAN full runs: 131 pass / 0 fail / 4 classified observations
  each; 12 repeated H4-F checkpoints: 184 pass / 0 fail (180 H4-F records plus 4
  teardown records).** The two pre-R2 hardened runs (98/0/4) remain preserved as history.
- Minimal reproduction: T0 SR-III-C connected positive control **5/0**; T1 minimal H4
  external ingress **7/0**; forwarding/seg6 probe **6/0**.
- Abort/preserve drill: **`H4_ABORTED checkpoint=H4-B`** with verified teardown
  ([`abort-drill.log`](../../manifests/h4/evidence/abort-drill.log)); the normal removal is
  covered by both clean runs.
- The original intermediate final-harness attempt remains preserved and classified as an
  H4-F negative-receiver/serial flake (**90 pass / 2 fail / 4 observations**; the PTB and
  unreachable ICMPv6 controls passed; the negative receiver files were empty). It is not
  counted as a PASS. The readiness/output residual is resolved: the receiver publishes
  READY only after bind, IDs are unique, lifetime is bounded, exit status is recorded and
  outcomes are classified explicitly; a negative PASS requires an explicit TIMEOUT/exit 1
  plus an independent ICMPv6 capture
  ([`rehearsal-flake.log`](../../manifests/h4/evidence/rehearsal-flake.log)).
- The delayed-start reproduction
  ([`rehearsal-flake-repro.log`](../../manifests/h4/evidence/rehearsal-flake-repro.log))
  reproduces the old signature: empty receiver file at the 14.4-14.5s poll, `TIMEOUT` about
  2.1s later, and passing ICMPv6 type 2/type 1 controls. It is a mechanism reproduction,
  not a qualification run.
- Root cause: the harness placed the service-egress policy in filter `FORWARD`, but the
  kernel's seg6 `ENCAP` lwtunnel input redirect encapsulates the forwarded packet before
  `FORWARD`; the catch-all dropped the outer packet. Corrected to mangle `PREROUTING` with
  ND/MLD/link-local allowances, and the post-decap inner chain is anchored on the real
  ingress. Details: [`root-cause.md`](root-cause.md).
- Observations (never counted as security PASS): two raw-injection tool limitations
  (`UNSUPPORTED`), one Destination Options native rejection, one Hop-by-Hop
  `NOT_QUALIFIED` case.
- Working: H4-A underlay, H4-B/C bidirectional UDP/TCP with outer SRH and inner capture,
  H4-D multi-segment, H4-E selected SID/table isolation and decoy, H4-F
  withdrawal/recovery/PTB/ICMPv6 unreachable with readiness-gated receivers, H4-G
  kernel-generated authorized-SID positive, inner policy, counter-backed negatives and
  fragmentation, normal module removal and verified teardown with host-namespace
  preservation.

The same Malta module passes the isolated H3 forwarding tests. The candidate is unchanged;
the exact artifact remains rejected by Malta and is never forced. Details:
[`rehearsal.md`](rehearsal.md).

## 4. Gate status

| Gate | Status |
|---|---|
| H4_SPEC | PASS |
| H4_DISCOVERY | PASS |
| H4_TRANSPORT | PREPARED — owner approval and single-peer confirmation pending |
| H4_HARNESS | **PASS** |
| H4_REHEARSAL | **PASS — two R2 runs + 12×H4-F** |
| H4_SECURITY | PREPARED — production-firewall and residual authorization required |
| H4_RUNBOOK | PREPARED — EXECUTABLE; physical execution awaiting authorization |
| H4_OWNER_GATE | **PREPARED — AWAITING OWNER** |
| H4_PHYSICAL | NOT EXECUTED |
| H4_DECISION | NOT REACHED |

No physical mutation was performed. No module was inserted. No production route, BGP,
Kubernetes, VXLAN, SADR, switch, Unraid or firmware change was made. No security waiver is
granted; the stock-core validator residual remains unwaived.

## 5. Next steps

1. Owner authorization per [`authorization-package.md`](authorization-package.md): the
   existing isolated lab VXLAN, the temporary ER-X boundary rules and forwarding, the
   temporary Jayne macvlan attach and the maintenance window.
2. Physical H4 execution under [`runbook.md`](runbook.md); stop at the H4 decision gate.
3. Do not proceed to H5. No merge, release, tag or binary publication is part of this phase.

This is not production readiness, hardware acceleration, general standards compliance,
compressed-SID support or multi-tenant VRF isolation.
