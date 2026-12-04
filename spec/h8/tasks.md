# H8 tasks — off-device IPv6-only service fabric

Status: **EXECUTING UNDER THE 2026-12-04 POST-H7-P ASSIGNMENT.**
Off-device only. No production cluster, public exposure or physical
ER-X mutation. The two sites share one host kernel; this is not a real
failure domain.

## Scope

Proceed from published HEAD `1857e4a`. Use the H6/H7 demonstrated
capabilities; do not repeat qualified physical matrices. The external
D2 recovery state is preserved and is not touched. The core fabric
increment must produce executable evidence; the Cilium attempt is
separate and may be BLOCKED by the environment.

## Tasks and gates

- **T1 spec** — requirements, design and this ledger. Gate: `/review`
  finds no blocking planning error in the topology, the export hop or
  the evidence claims.
- **T2 preconditions and core fabric** — verify the host kernel
  (`seg6`, `seg6local`, `vrf`, `CONFIG_NET_VRF`,
  `CONFIG_IPV6_SEG6_LWTUNNEL`), image presence and
  `net.vrf.strict_mode=1`; record the active kubectl context and the D2
  state read-only before any container starts.
  `scripts/h8/fabric_lab.py` builds the corrected topology:
  disjoint speaker-owned service prefixes, red/blue VRFs, an FRR
  cluster-speaker stand-in, the BGP-learned VRF-to-VPNv6 export with a
  named fallback, dynamic encapsulation, TCP/UDP delivery, paired
  export-policy positives/negatives, locator/service separation,
  withdrawal/restoration, bgpd restart, a live global-table service,
  MTU/PMTUD measurement, and the legacy-envelope participant. Evidence
  `manifests/h8/evidence/h8-fabric-lab.log`. The VRF network
  import-check must remain enabled; the speaker-withdrawal -> GWA VRF
  RIB route disappearance -> GWB VPNv6 route and encapsulation
  disappearance is a mandatory discriminating check (FAIL if any
  persist). `disable-connected-check`/`ebgp-multihop 2` are
  unconditional. Locators are reached by static underlay routes, never
  by a SID-exporting BGP `network` statement. Gate: every check records
  PASS/FAIL; no residual container/veth/VRF; the production Kubernetes
  context is never used; the export mechanism is recorded.
- **T3 Cilium attempt** — `scripts/h8/cilium_lab.py` (or a documented
  single-run attempt): disposable IPv6 kind cluster + Cilium BGP
  control plane + LoadBalancer IP pool + service advertisement to GWA.
  Evidence `manifests/h8/evidence/h8-cilium-lab.log`. Gate: either an
  executed advertisement/import PASS, or a precise BLOCKED record with
  the environment reason; the FRR stand-in is never reported as a
  Cilium PASS. Record the kubectl context before/after and remove the
  kind context.
- **T4 ER-X evaluation** — record the per-capability provenance table
  in `docs/phase-h8/capability-matrix.md`; the legacy-envelope
  container is emulation only; the physical ER-X is not contacted. Gate:
  no QEMU/host-container result is promoted to physical ER-X; the
  dynamic global-table service is not claimed as physically forwarded.
- **T5 results and publication** — `docs/phase-h8/README.md`,
  `results.md`, `capability-matrix.md`, `manifests/h8/verdicts.json`,
  `scripts/ci/check-h8-manifests.py`; register `docs/phase-h8` in
  `scripts/ci/check-docs.py`; add the manifest check to `make check`;
  update the docs index; run `make check`, package validation,
  documentation audit, publication audit and `/review` on the diff.
  Add a narrow H8 allowlist to `scripts/ci/check-publication.py` for
  the documented `10.0.0.1`–`10.0.0.5` lab router IDs and Docker bridge
  gateways if they appear, scoped to `scripts/h8/`, `docs/phase-h8/`,
  `manifests/h8/` and `spec/h8/`; mask management-plane IPv4 addresses
  in the evidence and record only that the management plane used IPv4. Gate:
  RC=0, no high-severity publication finding, no tag/release/merge.
  Publication order: commit locally, run the publication audit against
  the commit, amend locally if needed, push only a clean commit.

## Design decisions

1. **Disjoint ownership.** The service /64 belongs to the speaker; the
   gateway VRF has only the speaker transit subnet. This makes the BGP
   import and the withdrawal test meaningful.
2. **The new export hop is explicit.** The primary mechanism is
   `network` in the VRF address-family for the BGP-learned prefix; the
   fallback is a static route + `redistribute static`, recorded as a
   deviation. The lab must positively observe the prefix at GWB.
3. **Two models in parallel.** VRF red/blue VPNv6 is the isolation
   model; a live global-table service is the comparison and the
   ER-X-relevant model. The global-table service is not presented as
   tenant-isolated.
4. **Cluster speaker stand-in first.** The core lab uses FRR as the
   cluster BGP speaker to make the gateway behavior deterministic. The
   Cilium task is a separate representative integration attempt; its
   result is labelled independently.
5. **Locator/service split.** The BGP session is sourced from the
   underlay; the locator is withdrawn independently and the observed
   state is recorded.
6. **Paired controls.** Every negative check has a live positive
   counterpart: authorized prefix observed, red/blue positives, and a
   live global-table service.
7. **MTU.** Underlay 1500; the 64-byte overhead is an estimate and is
   measured; oversized DF payload must produce ICMPv6 PTB and no
   delivery; a fitting payload must deliver.
8. **ER-X as selective participant.** No VRF, no End.DT46; only
   classic global-table behaviors. The lab emulates the envelope; the
   physical H6/H7 evidence remains the authority. No physical mutation
   under D2.
9. **No IPv4/NAT64/DNS64 in the fabric data plane.** Management-plane
   IPv4 (image pulls/package installation) is permitted and recorded.
10. **No production Kubernetes.** The active kubectl context is
    recorded before/after; any Cilium cluster is a disposable kind
    cluster; no public service.

## Out of scope

Production Kubernetes/Cilium; public DNS/certificates; physical ER-X
mutation under D2; VRF on the legacy kernel; performance/scale/HA
qualification; kernel replacement; new FRR distribution; tag/release/
merge; security waiver.

## Evidence plan

| Evidence | Content |
|---|---|
| `h8-fabric-lab.log` | Core topology, preconditions, control plane, export hop, data plane, policy, isolation, withdrawal/restart, global-table, MTU/PMTUD, legacy envelope, cleanup |
| `h8-cilium-lab.log` | Cilium attempt or precise blocker; kubectl context before/after |
| `docs/phase-h8/results.md` | Separate verdicts, limitations, evidence index, assignment-item traceability |
| `docs/phase-h8/capability-matrix.md` | Fabric vs ER-X participant matrix with provenance |
| `manifests/h8/verdicts.json` | Machine-checked verdict/evidence map |
