# H8 requirements — IPv6-only distributed Kubernetes service fabric (off-device)

Status: **EXECUTING — OFF-DEVICE ONLY.** H8 begins the investigation of a
practical IPv6-only distributed Kubernetes service fabric using the SRv6
capabilities demonstrated in H6/H7. No production Kubernetes cluster is
modified, no experimental service is exposed publicly, and no physical
ER-X mutation is performed while the external D2 recovery state is
active. The two "sites" are two containers on one host kernel; this is
not a real failure domain and is stated as a limitation.

## Goal

Determine whether a two-site, IPv6-only service fabric can be built from
ordinary Kubernetes/Cilium IPv6 BGP service-prefix advertisements, a
site gateway that imports those prefixes and exports them into an SRv6
VPNv6 service, dynamic remote encapsulation, and inter-site IPv6
delivery — and which parts of the demonstrated ER-X capability envelope
can participate selectively.

## Prior evidence and H8 delta

H7 already qualified, off-device, the core two-PE RFC 9252 matrix
(43/43), the global-table Option C reference (17/17), the legacy Malta
transport (49/49) and the shared-runtime coexistence. H8's new delta is:

- an external cluster-speaker hop into a site-gateway VRF, and the
  re-export of that BGP-learned prefix into VPNv6 (not just a locally
  connected `redistribute connected`);
- explicit import/export prefix policy with a live decoy;
- red/blue VRF isolation with paired positive controls;
- locator/service separation with an observed failure and recovery;
- measured MTU/PMTUD behavior;
- a live global-table service as the main-table control;
- a capability-envelope evaluation of the ER-X as a selective
  participant;
- a representative Cilium BGP attempt (separate from the FRR stand-in).

## Requirements

- **R1 disposable topology** — Two disposable sites on the host kernel,
  each with a modern Linux gateway (VRF-capable, SRv6-capable), a
  cluster BGP speaker and customer/service hosts. IPv6-only data plane
  and cluster addressing. No production cluster, no public exposure, no
  persistent state.
- **R2 Cilium advertisement** — Exercise an ordinary IPv6 BGP
  service-prefix advertisement from Cilium (or a clearly labelled FRR
  stand-in if a representative cluster cannot be run), and import that
  prefix at the site gateway. A stand-in result is never reported as a
  Cilium PASS.
- **R3 export policy** — Use explicit BGP import/export prefix filters
  (not a permit-only SID-export route-map, which suppressed
  advertisements in this FRR build). A live decoy prefix must be
  present at the speaker and rejected at the gateway; the authorized
  prefix must be positively observed at the far gateway. The
  decoy-rejection control is scoped to the GWB VPNv6 import filter
  because the only export hook, `export vpn route-map`, suppressed
  advertisements in this FRR build unless a permit-all fallback was
  present; that fallback is not claimed.
- **R4 SRv6 service** — Advertise an SRv6 service SID for the imported
  service prefix, install the dynamic remote encapsulation at the far
  gateway, and deliver actual TCP and UDP across the sites. The primary
  export form is a VRF BGP RIB route with network import-check enabled
  plus `export vpn`; a static-route fallback is a recorded deviation
  and cannot satisfy R5's discriminating withdrawal check.
- **R5 withdrawal/recovery** — Withdraw the service prefix and prove
  non-delivery; the mandatory discriminating check is that the GWA VRF
  RIB route, the GWB VPNv6 route and the GWB encapsulation all
  disappear (if any persist, the BGP-learned-export claim is FAIL).
  Restore the prefix and prove delivery recovery; restart the BGP
  control plane and re-check session, SID and encapsulation recovery.
- **R6 locator/service separation** — Keep the BGP session sourced from
  the underlay, separate from the locator. Withdraw the locator while
  the VPNv6 service route remains; record the observed state (the
  route may remain while delivery fails) and restore it. Do not assert
  the outcome in advance.
- **R7 containment** — Prove destination containment and no
  global-table fallback for the VRF-backed service; prove red/blue VRF
  isolation with paired positive controls. A live global-table service
  provides the main-table positive control so a negative is an
  observation, not an absence.
- **R8 MTU/PMTUD** — Measure the underlay MTU and the actual SRv6
  encapsulation overhead (the 64-byte value is an estimate, not a
  claim). Exercise an oversized DF payload and an ICMPv6 Packet Too Big
  path; prove a smaller payload delivers. If PTB is not observable,
  record FAIL/PARTIAL, not a pass.
- **R9 deployment models** — Compare a VRF-backed VPNv6 service (full
  isolation on a modern gateway) with a global-table SRv6 service
  (single namespace). Evaluate the ER-X as a selective participant
  using only its demonstrated capabilities, with a per-capability
  provenance column: physical ER-X, QEMU legacy guest, or host-6.8
  containers. Do not promote a QEMU or host-container result to
  physical ER-X.
- **R10 evidence and boundaries** — Produce executable evidence logs
  and a results document with separate verdicts and a verdict-to-
  evidence traceability table. Run `make check`, publication audit and
  applicable CI. No tag, release, merge, production deployment, kernel
  replacement, reboot or security waiver. Do not modify production
  Kubernetes clusters or expose experimental services publicly.
- **R11 IPv6-native scope** — No IPv4, NAT64 or DNS64 is used in the
  fabric data plane, pod/service addressing or cluster routing. The
  management plane (image pulls, package installation) may use the
  host's existing IPv4 connectivity; any such use is recorded. The
  kind/Cilium attempt must not be blocked by R11 by construction.

## Explicit non-goals

- Production Kubernetes or Cilium deployment.
- A public service, DNS name or certificate.
- Physical ER-X mutation while D2 recovery remains active.
- A claim that the ER-X can terminate VPNv6/VRF services; it cannot.
- A claim that a dynamic global-table service was physically forwarded
  by the ER-X; it was not.
- A performance, scale, HA or multi-tenant production claim.
- Replacing the frozen kernel or integrating a new FRR distribution.

## Acceptance

The first H8 increment is accepted when:

1. The core two-site fabric lab executes and records separate PASS/FAIL
   for R2–R9 (with R2's Cilium portion either executed or explicitly
   BLOCKED with the environment reason), including a positive control
   for every negative.
2. The BGP-learned VRF-to-VPNv6 export mechanism is named, positively
   observed, and its fallback (if used) is recorded as a deviation.
3. The ER-X selective-participant evaluation carries per-capability
   provenance and does not claim unexecuted physical behavior.
4. The evidence and results document map every assignment evaluation
   item to an executed result or an explicit BLOCKED/NOT_TESTED entry.
5. `make check` passes and the changes are published without force to
   draft PR #1; no tag/release/merge.
