# H7 requirements — Dynamic SRv6 control-plane integration

Status: **OFF-DEVICE DEVELOPMENT; NO PHYSICAL FRR ACTIVATION, STARTUP SAVE OR
REBOOT.** The frozen kernel and H6-P2 package baseline are retained. H6-P and
H5 remain PARTIAL.

## Baseline

- Published H6 closure HEAD: `33daad5`.
- H6-P2 package: 0.1.8, source `bb7a170`; kernel module unchanged, 19,452
  bytes, SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.
- FRR baseline: 10.7.1 private runtime, `mgmtd`, `zebra`, `bgpd` and `staticd`
  shipped, `vtysh` management, no service units. The SR-IV-B runtime and the
  static table-based End.DT6 SID path are the starting evidence.
- Earlier evidence is preserved; no earlier execution is retroactively
  reclassified.

## Requirements

- **R1 — Freeze the kernel.** Do not modify the kernel/module to fit FRR
  assumptions. Userspace and integration changes only unless a separately
  authorized implementation change is approved.
- **R2 — Exact FRR runtime.** Establish and record the exact FRR 10.7.1 build,
  daemon set, memory footprint, runtime prefix, management interface and
  startup order. Reuse the SR-IV-B runtime instead of creating a competing
  distribution.
- **R3 — Capability truth.** Maintain a machine-readable kernel/FRR capability
  matrix. Distinguish supported, unsupported, silently ignored and
  unqualified behavior. A successful rtnetlink acknowledgment is not proof of
  realized dataplane behavior.
- **R4 — Ownership.** Native EdgeOS configuration, the reconciler, FRR zebra,
  FRR staticd, BGP, vendor routing processes and the VXLAN/EVPN/SADR components
  must have explicit ownership domains. No competing controller may install,
  replace or delete another domain's state. Static native SRv6 must work
  without FRR; native reconciliation must not remove FRR-managed state.
- **R5 — Progression.** Execute H7-A management/static SID reproduction,
  H7-B native/FRR coexistence, H7-C BGP locator reachability, H7-D BGP SRv6
  service signaling, H7-E multi-service isolation and H7-F failure/lifecycle
  behavior. Each claimed service requires actual packet delivery; do not fake
  VRF support or substitute manually installed routes while claiming dynamic
  service provisioning.
- **R6 — Security and rate limiting.** Protection and limiting must apply
  before an FRR-managed SID becomes reachable. Reachability must be withdrawn
  before the corresponding protection is removed. Preserve the H6 security
  envelope and the stock-core validator residual.
- **R7 — Boot and persistence.** Reboot qualification remains a separate
  owner-authorized gate. Do not save experimental startup configuration or
  reboot the production router under this assignment.
- **R8 — Evidence and publication.** Produce reproducible tooling, sanitized
  evidence, separate verdicts and a minimum physical H7 plan. Run `make
  check`, package validation and the publication audit; commit and push
  without force to draft PR #1.

## Non-goals

No physical FRR activation, replacement of vendor routing processes,
production startup save, production reboot, kernel replacement, security
waiver, merge, tag, release, H5 saturation or public SID exposure.
