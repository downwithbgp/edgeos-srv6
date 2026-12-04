# H7 — Dynamic SRv6 control-plane integration

Status: **PHYSICAL BOUNDARY 26/26 PASS; PHYSICAL OPTION A 46/46 PASS;
MODERN RFC 9252 POSITIVE CONTROL 43/43 PASS (OFF-DEVICE); LEGACY TRANSPORT
49/49 PASS (OFF-DEVICE); FRR STARTUP INCIDENT UNDETERMINED + LIFECYCLE
23/23 PASS (OFF-DEVICE); RECEIVE MINIMUM SOURCE-LEVEL; PRODUCTION BASELINE
CHANGED DURING THE SESSION (NOT BY THIS SESSION).**

H6-P and H5 remain PARTIAL. The frozen kernel and H6-P2 package baseline are
retained. No production readiness or security waiver is claimed.

## Verdicts

| Area | Verdict |
|---|---|
| FRR 10.7.1 management/static SID compatibility (H7-A) | **PASS** — mgmtd/zebra/staticd/vtysh, ordinary static route, classic table-based End.DT6 SID, real forwarding and withdrawal |
| Native CLI/FRR coexistence (H7-B) | **PASS (physical, old baseline)** — proto-99 and proto-196 SIDs coexist; boundary 26/26; Option A 46/46 |
| Dynamic locator reachability (H7-C) | **PASS (physical, old baseline)** — learned proto-186 locator, delivery, withdrawal, recovery, bgpd restart |
| BGP SRv6 service signaling (H7-D) | **MODERN REFERENCE PASS (off-device)** — two-PE RFC 9252 VPNv6 with per-VRF End.DT6 SIDs, dynamic import, two overlapping-prefix services, TCP/UDP, withdrawal/restore and restart; **physical per-VRF service SID remains blocked** by the frozen kernel's lack of VRF |
| Multi-service isolation (H7-E) | **PASS off-device** — red/blue distinct RDs/RTs/SIDs, route-target isolation, independent withdrawal |
| Failure/lifecycle (H7-F) | **PASS off-device** — guard/watchdog lab 23/23; physical startup remains gated by the resumption criteria |
| Legacy transport | **PASS off-device** — Malta 4.14.54 transit, transparent SRv6, End, End.X, dynamic locator reachability and end-to-end VPNv6 through the legacy node |
| Option C (legacy service provisioning) | **PASS 17/17 off-device (global-table feasibility)** — `End.DT6 table main`, no VRF, Prefix-SID advertisement, dynamic peer encapsulation, UDP delivery, withdrawal/restore and restart; not a VPNv6 multi-tenant service |
| SRv6 receive minimum | **SOURCE-LEVEL ESTABLISHED** — the in-kernel SRH path requires `min(all.seg6_enabled, ingress.seg6_enabled) = 1`; the qualified out-of-tree module executes local End/End.X with only the ingress interface at 1 (Malta evidence); route-driven LWT and ordinary transit do not use the gate; the exact physical module minimum and the physical matrix remain blocked by the baseline change |
| Physical H7 | **EXECUTED FOR THE OLD BASELINE** — boundary and Option A PASS; router restored; no vendor replacement, startup save or reboot; the production config later changed by another actor |

## Deliverables

- [`../../spec/h7/requirements.md`](../../spec/h7/requirements.md) — requirements.
- [`../../spec/h7/design.md`](../../spec/h7/design.md) — design and ownership model.
- [`../../spec/h7/tasks.md`](../../spec/h7/tasks.md) — task ledger.
- [`kernel-capability.md`](kernel-capability.md) — capability matrix.
- [`ownership.md`](ownership.md) — control-plane ownership.
- [`bgp-srv6-investigation.md`](bgp-srv6-investigation.md) — H7-D blocker record.
- [`results.md`](results.md) — reproduced evidence and minimum physical plan.
- [`continuation.md`](continuation.md) — previous continuation record.
- [`modern-rfc9252.md`](modern-rfc9252.md) — modern positive control.
- [`legacy-transport.md`](legacy-transport.md) — legacy transport qualification.
- [`option-c.md`](option-c.md) — Option C feasibility.
- [`frr-startup-incident.md`](frr-startup-incident.md) — incident evidence and classification.
- [`lifecycle.md`](lifecycle.md) — resource-aware guard/watchdog.
- [`seg6-receive.md`](seg6-receive.md) — minimal receive enablement.
- [`shared-frr-runtime.md`](shared-frr-runtime.md) — H7/EVPN compatibility contract.
- [`production-baseline-change.md`](production-baseline-change.md) — observed production config change.
- [`physical-campaign.md`](physical-campaign.md) — bounded physical H7 package.
- [`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json) — machine-readable matrix.

## Evidence

- Physical boundary 26/26: [`../../manifests/h7/evidence/h9-physical-boundary.log`](../../manifests/h7/evidence/h9-physical-boundary.log)
- Physical Option A 46/46: [`../../manifests/h7/evidence/h9-physical-option-a.log`](../../manifests/h7/evidence/h9-physical-option-a.log)
- Modern RFC 9252 43/43: [`../../manifests/h7/evidence/h9-modern-rfc9252.log`](../../manifests/h7/evidence/h9-modern-rfc9252.log)
- Legacy transport 49/49: [`../../manifests/h7/evidence/h9-legacy-transport.log`](../../manifests/h7/evidence/h9-legacy-transport.log)
- Lifecycle lab 23/23: [`../../manifests/h7/evidence/h9-frr-lifecycle-lab.log`](../../manifests/h7/evidence/h9-frr-lifecycle-lab.log)
- Option C 17/17: [`../../manifests/h7/evidence/h9-option-c-global-table.log`](../../manifests/h7/evidence/h9-option-c-global-table.log)

No production readiness, security waiver, VRF support on the frozen kernel or
permanent deployment claim is made.
