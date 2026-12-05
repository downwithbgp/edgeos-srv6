# H6-P — physical product qualification tasks

Status: **PARTIAL PHYSICAL QUALIFICATION — PRODUCTION RESTORED.**
Baseline H6 HEAD: `763d1c3`; physical package source commit `4bdc690`.
Native package/CLI and single-/multi-segment forwarding passed; rate limit
failed; security, extended lifecycle, upgrade and reboot remain incomplete or
NOT_TESTED. H5 remains PARTIAL — MEASURED AND SAFETY-LIMITED. No reboot,
production save, external SID exposure, firmware change, security waiver, H7
or release is authorized.

## 1. Off-device preparation and product corrections

- [x] Inspect edgeos-evpn and edgeos-ipv6-sadr EdgeOS integration lessons.
- [x] Run the actual vendor `check_tmpl` over all H6 configuration templates.
- [x] Correct `ipv6addr` → `ipv6`, `multi:` placement and the `disabled` flag.
- [x] Make an absent `service srv6` subtree a clean withdrawal; add regression.
- [x] Own/restore the interface-scoped `seg6_enabled`; add regression.
- [x] Rebuild and validate the exact packages and refresh the package manifest.
- [x] Run the full H6 off-device suite and package tests.
- [x] Write `spec/h6-p/requirements.md`, `design.md`, `tasks.md`.
- [x] Run an independent review of the H6-P spec and resolve blocking findings (design §0 addendum).

## 2. Read-only physical preflight

- [x] Confirm SSH/root access, firmware and kernel identity.
- [x] Capture package inventory, package-manager idleness and `dpkg --audit`.
- [x] Capture MemAvailable, root/tmp storage, load and taint.
- [x] Capture production configuration hash and private backup.
- [x] Confirm no `srv6_core`, H4/H5 staging, experiment namespaces, proto 99
      routes or experiment firewall chains.
- [x] Confirm native configuration wrapper availability.
- [x] Confirm the independent observer process and clean recent samples.
- [ ] Record the consolidated recovery/window/monitoring confirmation.

## 3. Campaign harness

- [ ] Create `scripts/h6p/` authorization, preflight, install, native-config,
      functional-test, security/rate-limit, restore and status controllers.
- [ ] Reuse the H4 topology setup without using H4 forwarding state as truth.
- [ ] Add a device-local watchdog and a controller EXIT/INT/TERM restore trap.
- [ ] Add exact-tuple restore and a foreign-object refusal.
- [ ] Add an independent host observer and private evidence directory.
- [ ] Add harness/authorization hash binding and window bounds.
- [ ] Rehearse the harness off-device or in a disposable fixture.

## 4. Package lifecycle

- [ ] Verify package hashes and platform gates on the target.
- [ ] Install `edgeos-srv6-kmod` and `edgeos-srv6` exactly.
- [ ] Verify installation does not load the module, create routes/SIDs, change
      forwarding/seg6 settings, install firewall state, expose a locator or
      modify unrelated configuration.
- [ ] Verify native template/opmode registration.
- [ ] Exercise install idempotence and dependency handling.
- [ ] Verify upgrade/rollback without a different kernel candidate.
- [ ] Verify removal/purge refusal while enabled or owned state remains.

## 5. Native CLI configuration

- [ ] Apply the minimal native configuration through
      `vyatta-cfg-cmd-wrapper` and commit.
- [ ] Verify working/active API names and committed/active visibility.
- [ ] Verify `end:`/`commit:expression`, error propagation and post-hook.
- [ ] Verify incremental segment-list/route/SID/service-table/trust/rate-limit
      commits.
- [ ] Verify repeated identical commits are no-ops.
- [ ] Verify invalid configuration rejection leaves no partial forwarding.
- [ ] Verify disable, re-enable and deletion.
- [ ] Verify failed-commit/rollback behavior and the no-save rule.

## 6. Functional forwarding

- [ ] Underlay IPv6 connectivity.
- [ ] Single-segment End.DT6 encapsulation/termination.
- [ ] End.X + End.DT6 multi-segment forwarding.
- [ ] End behavior.
- [ ] TCP and UDP delivery.
- [ ] Service isolation / decoy non-delivery.
- [ ] Route/SID withdrawal and restoration.
- [ ] Operational status matches kernel state.
- [ ] Confirm the native package owns the state; no H4 forwarding fallback.

## 7. Security boundary

- [ ] Trusted ingress-interface/source positive controls.
- [ ] Untrusted ingress/source negative controls.
- [ ] Locator containment and unauthorized SID invocation.
- [ ] Pre-encapsulation service policy.
- [ ] Post-decapsulation FORWARD policy.
- [ ] ND/ICMPv6 and ACCEPT/RETURN interactions.
- [ ] LOCAL/filter-INPUT behavior.
- [ ] SRH-less packet to an authorized SID.
- [ ] Fragment/non-first-fragment behavior.
- [ ] HBH limitation.
- [ ] Preserve the stock-core validator residual.

## 8. Rate limit

- [ ] Low pps/burst policy installed and scoped.
- [ ] Independently bounded offered rate above the limit.
- [ ] Enforcement, burst, counter attribution and early-path effect.
- [ ] No unintended limitation of ordinary production traffic.
- [ ] Idempotent update and safe removal.

## 9. Transactional lifecycle

- [ ] Initial activation and repeated commits.
- [ ] Segment-list, route, SID, service-table, trust and rate-limit changes.
- [ ] Disable/re-enable/deletion.
- [ ] Partial-application failure (off-device injection where needed).
- [ ] Reconciliation after missing experiment-owned state.
- [ ] Protection remains while forwarding remains reachable.
- [ ] No unrelated route/rule flush; no forced module removal.

## 10. Boot, upgrade and reboot gate

- [ ] Off-device post-hook/boot registration checks.
- [ ] `/var/lib` persistence assessment.
- [ ] Package upgrade/rollback qualification.
- [ ] Write the separate reboot-qualification runbook.
- [ ] Record physical reboot as **NOT_TESTED** until separately approved.

## 11. Restoration and publication

- [ ] Disable/delete native configuration and commit.
- [ ] Verify all experiment routes/SIDs/tables/firewall state absent.
- [ ] Drain module references and remove normally.
- [ ] Remove both packages and experiment templates/hooks.
- [ ] Restore topology/sysctls and compare production invariants.
- [ ] Preserve private evidence; publish sanitized results.
- [ ] Update compatibility/limitation/qualification docs.
- [ ] Run `make check`, package validation, publication audit and CI.
- [ ] Commit logically separated changes and push without force to draft PR #1.
- [ ] Report exact HEAD, package/execution identities, evidence, unresolved
      security requirements and reboot status.
- [ ] Stop before production reboot, permanent installation, production
      activation or H7.

## 12. Explicit non-tasks

- No firmware/kernel change, reboot, `save`, production startup configuration
  or external SID exposure.
- No H5 saturation, H7, merge, tag, release or security waiver.
- No malformed/security-research traffic on production interfaces.
