# H7 tasks — off-device integration progression

Status: **OFF-DEVICE DEVELOPMENT; H7-A REPRODUCED; H7-B/C NOT EXECUTED;
H7-D BLOCKED; NO PHYSICAL FRR ACTIVATION OR REBOOT.**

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
