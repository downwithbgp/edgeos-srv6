# H7 — Dynamic SRv6 control-plane integration

Status: **H7-P ROLLING BASELINE `d5dc3a0b…`; RECEIVE MATRIX 22/22
PHYSICAL; FRR LIFECYCLE 44/44 PHYSICAL; OPTION C 45/55 PHYSICAL
(CONTROL PLANE/CONTAINMENT PARTIAL; PEER DATA PLANE FAIL/NOT QUALIFIED); LEGACY
TRANSPORT 49/49 OFF-DEVICE (PHYSICAL NOT EXECUTED); SHARED-RUNTIME
COEXISTENCE 11/11 AND OWNERSHIP/LIFECYCLE 26/26 OFF-DEVICE; PHYSICAL
BOUNDARY 26/26 AND OPTION A 46/46 ON THE OLD BASELINE; STARTUP INCIDENT
UNDETERMINED.**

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
| Failure/lifecycle (H7-F) | **PHYSICAL 44/44 PASS** — sequential mgmtd/zebra/staticd/bgpd readiness, per-daemon metrics (aggregate peak RSS 32.7 MB), config replay, isolated BGP, and local watchdog release after a guard SIGKILL; off-device lab 23/23 |
| Legacy transport | **PASS 49/49 OFF-DEVICE** — Malta 4.14.54 transit, transparent SRv6, End, End.X, dynamic locator reachability and end-to-end VPNv6 through the legacy node; **physical targeted execution NOT RUN** |
| Shared FRR runtime (H7/EVPN) | **11/11 COEXISTENCE AND 26/26 OWNERSHIP/LIFECYCLE OFF-DEVICE** — one runtime `10.7.1+edgeos3.0.1.e50-1` matching the EVPN dependency; separate `h7`/`evpn0` pathspaces, configs, sockets and BGP ports; measured RSS 41.5 + 34.8 MB; shared binary distribution with separate daemon instances; package-exclusion marker and stale-marker recovery exercised; physical simultaneous activation remains a gate |
| Rolling production baseline | **THREE LEGACYLESS DELTAS ACCEPTED** — current `d5dc3a0b…`; firewall/K8S-only changes; external configuration preserved, not reverted; per-phase drift checks added |
| Option C (legacy service provisioning) | **17/17 OFF-DEVICE; 45/55 PHYSICAL (PARTIAL)** — dynamic global-table End.DT6 SID, `table 254` (main), boundary before activation, Prefix-SID/`Remote SID`, explicit import/export filters, decoy containment, limiter, withdrawal refusal and complete teardown PASS; the peer's `encap seg6` installation was not installed because its next hop was inaccessible; UDP/TCP delivery was executed and FAILED (`rx=0`); not claimed |
| SRv6 receive minimum | **PHYSICAL MATRIX 22/22 PASS** — the in-kernel SRH path requires `min(all.seg6_enabled, ingress.seg6_enabled) = 1`; the physical out-of-tree module executes classic `End.DT6` with **both knobs at 0**, so the module is not gated by `seg6_enabled` and the boundary is the control; no-SID and untrusted-source controls pass; exact restoration verified |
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
- [`production-baseline-20261204.md`](production-baseline-20261204.md) — accepted rolling baseline (historical).
- [`production-baseline-20261204b.md`](production-baseline-20261204b.md) — second rolling baseline (historical).
- [`production-baseline-20261204c.md`](production-baseline-20261204c.md) — current rolling baseline (third legacyless delta).
- [`physical-mutation-lock.md`](physical-mutation-lock.md) — shared physical mutation lock contract.
- [`release-scope-h7p.md`](release-scope-h7p.md) — H7-P candidate release scope.
- [`qualification-report-h7p.md`](qualification-report-h7p.md) — consolidated executed H7-P verdicts and evidence.
- [`d2-recovery-handoff.md`](d2-recovery-handoff.md) — external D2 state and the physical-testing resume gate.
- [`physical-campaign.md`](physical-campaign.md) — bounded physical H7 package.
- [`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json) — machine-readable matrix.

## Evidence

- Physical boundary 26/26: [`../../manifests/h7/evidence/h9-physical-boundary.log`](../../manifests/h7/evidence/h9-physical-boundary.log)
- Physical Option A 46/46: [`../../manifests/h7/evidence/h9-physical-option-a.log`](../../manifests/h7/evidence/h9-physical-option-a.log)
- Modern RFC 9252 43/43: [`../../manifests/h7/evidence/h9-modern-rfc9252.log`](../../manifests/h7/evidence/h9-modern-rfc9252.log)
- Legacy transport 49/49: [`../../manifests/h7/evidence/h9-legacy-transport.log`](../../manifests/h7/evidence/h9-legacy-transport.log)
- Lifecycle lab 23/23: [`../../manifests/h7/evidence/h9-frr-lifecycle-lab.log`](../../manifests/h7/evidence/h9-frr-lifecycle-lab.log)
- Option C 17/17: [`../../manifests/h7/evidence/h9-option-c-global-table.log`](../../manifests/h7/evidence/h9-option-c-global-table.log)
- Physical receive matrix 22/22: [`../../manifests/h7/evidence/h9-seg6-receive-matrix.log`](../../manifests/h7/evidence/h9-seg6-receive-matrix.log)
- Physical lifecycle 44/44: [`../../manifests/h7/evidence/h7p-physical-lifecycle.log`](../../manifests/h7/evidence/h7p-physical-lifecycle.log)
- Physical Option C 45/55 (partial): [`../../manifests/h7/evidence/h7p-physical-option-c.log`](../../manifests/h7/evidence/h7p-physical-option-c.log)
- Off-device coexistence 11/11: [`../../manifests/h7/evidence/h7p-coexistence-lab.log`](../../manifests/h7/evidence/h7p-coexistence-lab.log)
- Off-device ownership/lifecycle 26/26: [`../../manifests/h7/evidence/h7p-runtime-ownership-lab.log`](../../manifests/h7/evidence/h7p-runtime-ownership-lab.log)

No production readiness, security waiver, VRF support on the frozen kernel or
permanent deployment claim is made.
