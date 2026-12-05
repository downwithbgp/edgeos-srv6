# H7 tasks — off-device integration progression

Status: **H7-A REPRODUCED; H7-B/C PHYSICAL PASS (46/46 Option A, 26/26
boundary, old baseline); MODERN RFC 9252 43/43 OFF-DEVICE; LEGACY TRANSPORT
49/49 OFF-DEVICE; OPTION C 17/17 OFF-DEVICE; LIFECYCLE 23/23 OFF-DEVICE;
PHYSICAL PER-VRF SERVICE SID REMAINS BLOCKED; PRODUCTION BASELINE CHANGED
DURING THE SESSION; NO NEW PHYSICAL STARTUP OR REBOOT.**

## Baseline and invariants

- [x] Freeze the 0.1.8 package source `bb7a170` and the exact kernel module.
- [x] Preserve the H6-P partial, H5 partial and all earlier evidence.
- [x] Reuse the SR-IV-B FRR 10.7.1 runtime, `sr0` anchor and static End.DT6 path.
- [x] Record the FRR version, runtime prefix, daemons, management interface and
      no-service-unit startup order.
- [x] Produce the machine-readable kernel/FRR capability matrix.
- [x] Define the control-plane ownership rules.

## H7-A — FRR management and compatibility

- [x] Start `mgmtd`, `zebra`, `staticd` and `vtysh` and prove an ordinary
      static route reaches the kernel RIB.
- [x] Program a classic table-based End.DT6 SID through vtysh/mgmtd/zebra/
      staticd using `sr0`.
- [x] Verify actual packet delivery and withdrawal.
- [x] Capture the fresh off-device evidence under `manifests/h7/evidence/`.

## H7-B — Native CLI and FRR coordination

- [ ] Demonstrate native static SRv6 state and FRR-managed state coexistence
      with explicit proto/table ownership.
- [ ] Test ownership conflicts, withdrawal, daemon restart and reconciliation.
- Note: not executed; physical FRR activation is not authorized and the Malta
      reference has no EdgeOS native CLI. The ownership design is recorded;
      execution belongs to the minimum physical H7 plan.

## H7-C — Dynamic locator reachability

- [ ] Build the isolated BGP IPv6 locator harness with FRR 10.7.1 `bgpd`.
- [ ] Verify locator route installation, withdrawal and recovery.
- Note: not yet executed; `bgpd` is available in the runtime.

## H7-D — BGP SRv6 service signaling

- [x] Investigate the available FRR 10.7.1 BGP SRv6 L3-service/VPN code.
- [x] Establish the VRF/End.DT46 limitation against the frozen kernel.
- [x] Document the smallest defensible path without fake VRF or manual-route
      substitution.
- [ ] Actual RFC 9252 dynamic service provisioning: **BLOCKED** on this kernel.

## H7-E — Multi-service isolation

- [ ] Demonstrate independent service reachability and route-target isolation
      where supported.
- Note: table separation only; full VRF/tenant isolation is not claimed.

## H7-F — Failure and lifecycle

- [ ] Test FRR restart, session failure, route replacement, unsupported SID
      attributes, locator loss and controller reconciliation.
- [ ] Verify stale control-plane state cannot expose unprotected service SIDs.

## Security, reboot and publication

- [x] Separate security limitation register prepared.
- [x] Reboot readiness package prepared; no save/reboot performed.
- [ ] Minimum physical H7 plan approved and executed (separate authorization).
- [ ] Run `make check`, package validation, publication audit and applicable
      CI; commit and push without force to draft PR #1.

## H7 continuation execution status

- H7-B ownership: EXECUTED (19 pass / 0 fail / 1 finding).
- H7-C dynamic locator: EXECUTED (learn/withdraw/restore/delivery PASS;
  bgpd restart reconvergence FAIL).
- Modern RFC 9252 reference: ATTEMPTED (VRF End.DT46 data plane PASS;
  per-VRF service SID control plane BLOCKED; dynamic provisioning NOT
  DEMONSTRATED).
- Legacy transport: INCONCLUSIVE (topology failure before SRv6 processing).
- Integration decision: Option A selected as the first physical target;
  Option B preferred for the distributed fabric once the service-SID control
  plane is qualified; Option C feasibility only; Option D deferred.
- Physical campaign package: PREPARED, NOT EXECUTED.

## Physical execution ledger (this session)

- [x] H7-B physical boundary qualification: 26/26 PASS.
- [x] H7-C physical dynamic locator: advertisement, kernel FIB, delivery,
      withdrawal/non-delivery, restoration and bgpd restart PASS.
- [x] Logical 0.1.8 package install/removal (inert package; native dataplane
      programmed with the qualified module).
- [x] FRR-domain boundary + aggregate limiter on the FRR SID; fail-closed
      withdraw and conflict scan PASS.
- [x] Ownership conflict prevention: overlapping locator refused from actual
      proto-99 kernel state before mutation.
- [x] Full restoration: config hash, module, routes, chains, packages,
      runtime tree, vendor BGP unchanged.
- [ ] Modern RFC 9252 VPNv6 service-SID positive control (not executed this
      session).
- [ ] Legacy transport qualification (not re-executed this session).
- [ ] Option C legacy-compatible service architecture (not executed this
      session).
- [ ] Reboot campaign (no save/reboot performed).

## Continuation 2 — dynamic service plane and hardening

### FRR startup incident and lifecycle

- [x] Recover and record the available pre-incident evidence.
- [x] Classify the incident as **UNDETERMINED** (no pre-reboot router logs).
- [x] Implement a resource gate, sequential start, readiness checks,
      per-daemon measurements, bounded timeouts, management checks and
      automatic rollback (`scripts/h7/frr_guard.sh`).
- [x] Implement an independent local watchdog
      (`scripts/h7/frr_watchdog.sh`).
- [x] Test failure handling off-device: 23/23 PASS
      (`manifests/h7/evidence/h9-frr-lifecycle-lab.log`).
- [ ] Resume bounded physical multi-daemon startup after re-baselining with
      the owner and meeting the resumption criteria.

### Modern RFC 9252 positive control

- [x] Build a two-PE IPv6-only topology with FRR 10.7.1.
- [x] Allocate per-VRF `End.DT6` service SIDs.
- [x] Exchange VPNv6 UPDATEs with SRv6 L3 Service information.
- [x] Import remote VPN routes and install ingress encapsulation dynamically.
- [x] Demonstrate two overlapping-prefix services with RT isolation.
- [x] Demonstrate bidirectional TCP/UDP, withdrawal/non-delivery, restoration
      and bgpd restart.
- [x] Evidence: 43/43 PASS (`manifests/h7/evidence/h9-modern-rfc9252.log`).
- [ ] Physical per-VRF service SID: still blocked by the frozen kernel's
      lack of VRF/End.DT46.

### Legacy transport

- [x] Insert the Malta 4.14.54 reference node between the modern PEs.
- [x] Demonstrate ordinary IPv6 transit and dynamically learned locator
      reachability.
- [x] Demonstrate transparent SRv6 forwarding.
- [x] Demonstrate full-length End and End.X processing.
- [x] Demonstrate end-to-end VPNv6 service delivery through the legacy node.
- [x] Verify the legacy node uses no VRF devices.
- [x] Evidence: 49/49 PASS (`manifests/h7/evidence/h9-legacy-transport.log`).

### Option C feasibility

- [x] Trace the global-table `sid export` path and the `End.DT6 table main`
      endpoint.
- [x] Prototype a VRF-less global-table service: SID allocation,
      Prefix-SID advertisement, dynamic peer encapsulation and UDP delivery.
- [x] Record the limitation: single global service namespace, no VPNv6/VRF
      isolation; multi-tenant VPN remains blocked.
- [ ] Narrow FRR table-mapping change for per-VRF service on a VRF-less
      kernel: not implemented (feasibility only).

### SRv6 receive exposure

- [x] Inspect the vendor `ipv6_srh_rcv()` receive path.
- [x] Establish `min(all.seg6_enabled, ingress.seg6_enabled) = 1` as the
      in-kernel SRH receive minimum; record that the qualified out-of-tree
      module executes local End/End.X with only the ingress interface at 1.
- [x] Reconcile the H4 route-driven/reference result with the physical H7
      result.
- [x] Record the protection-before-enable ordering and exact restoration.
- [ ] Physical receive matrix: **NOT EXECUTED** — production baseline changed
      during the session.

### Shared runtime

- [x] Record the H7/EVPN compatibility contract: one runtime package,
      separate pathspaces, shared manifest/lock/capability probe, separate
      supervisors.
- [ ] Simultaneous H7+EVPN physical coexistence: not executed.

### Publication

- [x] Update the H7 documentation, capability matrix and qualification
      records.
- [ ] Run `make check`, package validation, publication audit and applicable
      CI; commit and push without force to draft PR #1.
