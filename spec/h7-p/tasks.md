# H7-P — physical dynamic service qualification and rolling baseline

Status: **EXECUTING UNDER THE 2026-12-04 ASSIGNMENT.** The assignment is
the standing physical-development authorization for this rolling baseline;
it explicitly supersedes the older "re-baseline with the owner" wording for
this legitimate production change. Historical documents keep their
historical meaning.

## Scope and constraints

Proceed from published HEAD `e4116824479b8c11c927b4ad924c4b019f9aaffc`.
Accept the executed off-device results within their recorded scopes:
modern RFC 9252 43/43, legacy transport 49/49, Option C 17/17, lifecycle
23/23. Preserve all historical physical and off-device evidence.

No kernel replacement, firmware change, deliberate reboot, startup save,
permanent production deployment, vendor-routing replacement, security
waiver, merge, tag or release. Do not revert the legacyless transaction.

The production configuration is now
`de58ca9955423d733c7d5a84f8f80f1c73751e66191c6bab4947fc681089a2cc`.
The new baseline is accepted only after the read-only compatibility check
in T1; an unexplained or consequential conflict stops execution.

## Requirements

- **R1 baseline** — capture firmware/kernel, committed and saved config,
  legacyless delta, interfaces, IPv4/IPv6 routing, BGP, VXLAN, SADR/policy
  routing, DNS/connectivity, firewall, packages, resources and residual
  experiment state. Accept only if compatible with the experiment.
- **R2 lock** — one shared exclusive physical mutation lock covering
  baseline capture, execution, teardown and restoration verification.
  Reuse existing mechanisms where suitable. Because no single existing
  lock spans every project, the harness holds the union of the real locks
  in a documented order on both endpoints, and publishes the canonical
  path/protocol for the other projects to adopt. It does not treat a
  project-local lock as exclusive by itself.
- **R3 lifecycle** — validate the guard/watchdog on the ER-X, measure
  resources at pre-staging, post-staging, before each daemon start, after
  each readiness, after config replay, after BGP establishment, steady
  state and teardown. Derive a per-daemon admission budget. Keep
  sequential startup, readiness checks, management checks and independent
  observation. The local restoration path must not depend on SSH or FRR.
- **R4 receive** — execute the receive matrix with the exact qualified
  module (SHA-256 `25488f45…a32`, 19,452 bytes) and measure the minimum
  `all`/ingress `seg6_enabled` settings for transit, route-driven
  encapsulation, End, End.X, classic End.DT6 and native SRH receive.
  Protection first; restore exact sysctl values.
- **R5 Option C** — establish the exact kernel/FRR build used by the 17/17
  off-device result and confirm whether it exercised the frozen legacy
  dataplane. Qualify on the ER-X: dynamic service SID allocation, classic
  End.DT6 table-main installation, protection/limiter before activation,
  synthetic prefix advertisement with the Prefix-SID attribute and the
  SRv6 sub-TLV actually emitted, dynamic peer encapsulation, UDP and TCP
  delivery, reverse import where supported, withdrawal/non-delivery,
  restoration, bgpd restart and full withdrawal. No manually installed
  remote encapsulation. If the global-table path does not carry the L3
  Service TLV (type 5), record the exact attribute/TLV observed and do not
  claim type 5.
- **R6 security** — table-main termination is a security property.
  Qualify explicit service-prefix authorization with BGP import/export
  prefix filters (not a SID-export route-map, which suppressed
  advertisements in the off-device build), inner containment,
  unauthorized/decoy rejection, no main-table fallback, native/FRR locator
  separation, limiter coverage, protection before advertisement and
  withdrawal before protection removal. If containment cannot be proven,
  stop activation and correct off-device.
- **R7 legacy** — targeted physical qualification of transparent IPv6
  transit, full-length End, End.X, dynamic locator participation and
  transport between modern PEs. Bounded low-rate workloads only.
- **R8 runtime** — reuse one `edgeos-frr-runtime` package and compatible
  artifacts; separate pathspaces and mutation ownership; verify identity
  and EVPN compatibility; honor the runtime lifecycle lock/package
  transaction marker; prepare combined off-device coexistence; do not
  activate both physically without demonstrated resource/ownership
  readiness.
- **R9 regressions** — only capabilities affected by the baseline change.
  Keep historical, current-baseline and new-implementation evidence
  distinct.
- **R10 release** — prepare a candidate scope with capabilities, explicit
  security/performance limitations, supported firmware/hardware, shared
  runtime requirements and install/withdraw/recovery. No per-VRF dynamic
  VPN claim on the legacy router. Keep reboot persistence and the
  stock-core residual explicit.
- **R11 publication** — make check, package validation, publication audit,
  applicable CI, commit and push without force to draft PR #1.

## Design decisions

1. **Baseline acceptance.** The legacyless delta is one `WANv6_LOCAL`
   rule (TCP 80/443 to one WAN host); the exact provider address is not
   committed. It does not touch the SRv6 control plane, the underlay,
   routing or the module namespace. The old `92aaf640…` baseline remains
   historical. The assignment is the authorization; compatibility is a
   technical verdict, not a second approval gate.
2. **Lock set.** The canonical host lock is
   `/run/edgeos-physical-mutation.lock` (new, documented for all
   projects). The lifecycle also holds, in order:
   `/run/sadr-qualification.lock` (SADR qualification),
   the router's `/run/edgeos-srv6.lock` (native reconciler, held by a
   persistent `flock` over the controller SSH connection) and, when
   present, `/root.dev/ixd1-rollback/rollback.lock` (EVPN D1). The EVPN
   runtime lifecycle lock/package marker is checked and must be free.
   Conflict exits before any mutation. An owner record (project, host,
   boot id, pid, start, purpose, TTL) accompanies the host lock; the
   `flock` itself is authoritative and releases on process death. A
   `status` command reports the owner and a `--force-release` is allowed
   only after the owner record is expired and the live holder is absent.
   T2 publishes the adoption contract and requests adoption from the
   sibling projects; non-adoption is recorded, not assumed away.
3. **Drift detection.** Every harness records the baseline SHA-256, boot
   id, underlay identity and a read-only fingerprint at start; each
   mutation checkpoint re-reads them. A mismatch stops traffic, withdraws
   experiment state, preserves the external configuration and reports.
4. **Receive matrix.** Measure all four `(all, ingress)` combinations.
   Assert the security-relevant 0/0 block and the 1/1 positive; 0/1 and
   1/0 are recorded as measured module behavior, with the verdict rule
   stated (delivery in 1/0 proves the module is not gated by `all`;
   no delivery proves it is).
5. **Option C ordering.** Start FRR with the locator and isolated peer but
   no synthetic network; install the locator-wide default-drop/limiter
   boundary with a reserved placeholder SID; verify the actual SID is
   blocked before registration; add the synthetic network and wait for
   dynamic allocation; re-plan/re-verify the boundary with the allocated
   SID; then force a soft-out so the peer installs the encapsulation only
   after protection. The boundary controller gains an explicit
   same-domain `install --replace-owned` (or `refresh`) path so a
   dynamically allocated/reallocated SID can be registered without
   weakening fail-closed withdrawal. The service namespace is
   global-table only; no VPN/VRF isolation is claimed.
6. **Reverse direction.** The isolated peer advertises its own synthetic
   service prefix and SID; the ER-X imports it through an explicit
   prefix-list and forwards a bounded UDP/TCP probe back. If FRR does not
   install it, record NOT SUPPORTED rather than substituting a manual
   route.
7. **Legacy transport.** Reuse the qualified module and the modern
   positive-control topology; insert the ER-X as the transit/endpoint
   node with bounded probes. Do not repeat H5 saturation.
8. **Coexistence.** Prepare the combined H7+EVPN off-device lab with
   separate pathspaces and the shared runtime lifecycle marker; physical
   simultaneous activation is a gate measured against the observed
   memory budget.
9. **Historical residuals.** H7-E multi-service isolation and the H7-F
   residuals (unsupported SID attributes, locator loss, stale
   control-plane state) remain explicitly out of scope; they are not
   silently closed by this campaign.

## Tasks and verification gates

- **T1 baseline** — read-only capture; compatibility verdict; new
  manifest `manifests/h7/baseline-20261204.json`; docs. Gate: hash and
  boot identity match, legacyless delta is the recorded firewall rule, no
  unexplained conflict.
- **T2 lock** — `scripts/h7/physical_lock.sh` + helper + tests;
  `docs/phase-h7/physical-mutation-lock.md`; `make check` runs the test;
  adoption request sent to edgeos-vxlan/edgeos-evpn, edgeos-ipv6-sadr and
  legacyless with the exact path/protocol and recorded response. Gate:
  conflict exits before mutation; release after normal/failed/killed
  holder; no descendant inheritance; union locks acquired in order.
- **T3 receive** — update the baseline gate; fix the case-C expectation;
  execute the matrix; evidence
  `manifests/h7/evidence/h7p-seg6-receive-matrix.log`; restore exact
  values. Gate: 0/0 no delivery, 1/1 delivery, no residual state, config
  hash unchanged.
- **T4 lifecycle** — `scripts/h7/physical_lifecycle.py` + guard/watchdog;
  evidence with per-daemon metrics and admission budget. Gate: all
  readiness checks pass, management stays reachable, watchdog releases
  the instance without SSH, teardown removes all state.
- **T5 Option C** — `scripts/h7/physical_option_c.py`; extend
  `frr_boundary.py` with the same-domain refresh path and tests; evidence
  for the twelve items and the security matrix. Gate: dynamic SID and
  peer encapsulation only, containment proven, no manual remote encap,
  full restoration.
- **T6 legacy** — `scripts/h7/physical_legacy.py`; evidence. Gate:
  bounded probes only, exact restoration.
- **T7 runtime** — verify package identity/EVPN compatibility; combined
  off-device coexistence evidence; honor the lifecycle lock/package
  marker. Gate: separate pathspaces, no shared socket/config, no second
  FRR copy.
- **T8 publish** — add `scripts/ci/check-h7-manifests.py` to
  `make check`; update capability/docs, release scope, run make check,
  package validation, publication audit, commit and push. Gate: RC=0 and
  no force push.

## Out of scope

Per-VRF dynamic VPN service on the ER-X (no VRF/End.DT46); H7-E
multi-service isolation; H7-F residuals (unsupported SID attributes,
locator loss, stale control-plane state); physical simultaneous H7+EVPN
activation without measured readiness; reboot persistence; stock-core
security waiver; merge/tag/release.
