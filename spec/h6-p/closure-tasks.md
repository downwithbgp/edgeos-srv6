# H6-P2 closure task record

Status: **CLOSURE CAMPAIGN EXECUTED; H6-P REMAINS PARTIAL; REBOOT NOT_TESTED.**
Qualified package source `bb7a170` (0.1.8); closure execution HEAD `971cb7c`.
The separate verdicts are in
[`../../docs/phase-h6-p/closure.md`](../../docs/phase-h6-p/closure.md).
The original H6-P task record is preserved in [`tasks.md`](tasks.md).
The automated campaign passed package lifecycle, native CLI/commit lifecycle,
single-segment End.DT6 delivery, two-segment route install, rate limiting,
measured security controls, upgrade/rollback and restoration. Reboot, saved
startup configuration, a direct 0.1.8 multi-segment packet, TCP, LOCAL/INPUT,
fragments, SRH-less security containment, HBH subgates, decoy non-delivery
and external SID exposure remain **NOT_TESTED**/unauthorized. H5 remains
PARTIAL — MEASURED AND SAFETY-LIMITED. No reboot, production save, external
SID exposure, firmware change, security waiver, H7 or release is authorized.

## 1. Off-device preparation and product corrections

- [x] Inspect edgeos-evpn and edgeos-ipv6-sadr EdgeOS integration lessons.
- [x] Run the actual vendor `check_tmpl` over all H6 configuration templates.
- [x] Correct `ipv6addr` → `ipv6`, `multi:` placement and the `disabled` flag.
- [x] Make an absent `service srv6` subtree a clean withdrawal; add regression.
- [x] Own/restore the interface-scoped `seg6_enabled`; add regression.
- [x] Rebuild and validate the exact packages and refresh the package manifest.
- [x] Run the full H6 off-device suite and package tests.
- [x] Write `spec/h6-p/requirements.md`, `design.md`, `tasks.md`.
- [x] Run an independent review of the H6-P spec and resolve blocking findings
      (design §0 addendum).
- [x] Correct the 0.1.6 commit lifecycle (non-mutating expression, `end:`
      apply, session-aware post-hook).
- [x] Correct the 0.1.7 active-API multi-value readback (0.1.8).

## 2. Read-only physical preflight

- [x] Confirm SSH/root access, firmware and kernel identity.
- [x] Capture package inventory, package-manager idleness and `dpkg --audit`.
- [x] Capture MemAvailable, root/tmp storage, load and taint.
- [x] Capture production configuration hash and private backup.
- [x] Confirm no `srv6_core`, H4/H5 staging, experiment namespaces, proto 99
      routes or experiment firewall chains.
- [x] Confirm native configuration wrapper availability.
- [x] Confirm the independent observer process and clean recent samples.
- [x] Record the consolidated recovery/window/monitoring confirmation.

## 3. Campaign harness

- [x] Create the authorization, preflight, install, native-config,
      functional-test, security/rate-limit, restore and status controllers
      (`scripts/h6p2/`).
- [x] Reuse the H4 topology setup without using H4 forwarding state as truth.
- [x] Add a device-local watchdog and a controller EXIT/INT/TERM restore trap.
- [x] Add exact-tuple restore and a foreign-object refusal.
- [x] Add an independent host observer and private evidence directory
      (H6-P observer retained; H6-P2 evidence is private).
- [ ] Add harness/authorization hash binding and window bounds (watchdog
      window bounds are implemented; no separate authorization hash binding).
- [x] Rehearse the harness off-device or in a disposable fixture.

## 4. Package lifecycle

- [x] Verify package hashes and platform gates on the target.
- [x] Install `edgeos-srv6-kmod` and `edgeos-srv6` exactly.
- [x] Verify installation does not load the module, create routes/SIDs, change
      forwarding/seg6 settings, install firewall state, expose a locator or
      modify unrelated configuration.
- [x] Verify native template/opmode registration.
- [x] Exercise install idempotence and dependency handling.
- [x] Verify upgrade/rollback without a different kernel candidate.
- [x] Verify removal/purge refusal while enabled or owned state remains.

## 5. Native CLI configuration

- [x] Apply the minimal native configuration through
      `vyatta-cfg-cmd-wrapper` and commit.
- [x] Verify working/active API names and committed/active visibility.
- [x] Verify `end:`/`commit:expression`, error propagation and post-hook.
- [x] Verify incremental segment-list/route/SID/service-table/trust/rate-limit
      commits.
- [x] Verify repeated identical commits are no-ops.
- [x] Verify invalid configuration rejection leaves no partial forwarding
      (off-device evidence).
- [x] Verify disable, re-enable and deletion.
- [x] Verify failed-commit/rollback behavior and the no-save rule (0.1.6
      physical rejection; 0.1.8 fail-closed commit path).

## 6. Functional forwarding

- [x] Underlay IPv6 connectivity.
- [x] Single-segment End.DT6 encapsulation/termination with real delivery.
- [x] End.X + End.DT6 multi-segment forwarding (0.1.0 manual packet delivery;
      0.1.8 two-segment route install and order verified, packet not re-run).
- [x] End behavior (installed and held; no separate packet claim).
- [x] UDP delivery.
- [ ] TCP delivery.
- [ ] Service isolation / decoy non-delivery (unauthorized-source/SID
      containment passed; decoy non-delivery was not separately exercised).
- [x] Route/SID withdrawal and restoration.
- [x] Operational status matches kernel state.
- [x] Confirm the native package owns the state; no H4 forwarding fallback.

## 7. Security boundary

- [x] Trusted ingress-interface/source positive controls.
- [x] Untrusted ingress/source negative controls.
- [x] Locator containment and unauthorized SID invocation.
- [x] Pre-encapsulation service policy.
- [x] Post-decapsulation FORWARD policy.
- [ ] ND/ICMPv6 and ACCEPT/RETURN interactions.
- [x] LOCAL/filter-INPUT behavior (PREROUTING covers local SID invocation;
      local non-SID delivery is vendor INPUT; no additional INPUT chain is
      required for SID invocation).
- [x] SRH-less packet to an authorized SID (authorized allow=1/jump=1;
      unauthorized SRH-less SID contained, locator 0→1).
- [ ] Fragment/non-first-fragment behavior (inner fragments delivered and
      counted; outer non-first fragments were not delivered and remain
      unqualified).
- [ ] HBH limitation (rejected before the boundary; no policy claim).
- [x] Preserve the stock-core validator residual.

## 8. Rate limit

- [x] Low pps/burst policy installed and scoped.
- [x] Independently bounded offered rate above the limit.
- [x] Enforcement, burst, counter attribution and early-path effect.
- [x] No unintended limitation of ordinary production traffic (below-limit
      traffic was allowed).
- [x] Idempotent update and safe removal.

## 9. Transactional lifecycle

- [x] Initial activation and repeated commits.
- [x] Segment-list, route, SID, service-table, trust and rate-limit changes.
- [x] Disable/re-enable/deletion.
- [x] Partial-application failure (off-device injection and the 0.1.6
      fail-closed physical rejection).
- [x] Reconciliation after missing experiment-owned state (off-device and the
      physical tamper/reconcile check).
- [x] Protection remains while forwarding remains reachable (off-device
      fail-closed rollback).
- [x] No unrelated route/rule flush; no forced module removal.

## 10. Boot, upgrade and reboot gate

- [x] Off-device post-hook/boot registration checks.
- [x] `/var/lib` persistence assessment.
- [x] Package upgrade/rollback qualification.
- [x] Write the separate reboot-qualification runbook.
- [x] Record physical reboot as **NOT_TESTED** until separately approved.

## 11. Restoration and publication

- [x] Disable/delete native configuration and commit.
- [x] Verify all experiment routes/SIDs/tables/firewall state absent.
- [x] Drain module references and remove normally.
- [x] Remove both packages and experiment templates/hooks.
- [x] Restore topology/sysctls and compare production invariants.
- [x] Preserve private evidence; publish sanitized results.
- [x] Update compatibility/limitation/qualification docs.
- [x] Run `make check`, package validation, publication audit and CI.
- [x] Commit logically separated changes and push without force to draft PR #1.
- [x] Report exact HEAD, package/execution identities, evidence, unresolved
      security requirements and reboot status.
- [x] Stop before production reboot, permanent installation, production
      activation or H7.

## 12. Explicit non-tasks

- No firmware/kernel change, reboot, `save`, production startup configuration
  or external SID exposure.
- No H5 saturation, H7, merge, tag, release or security waiver.
- No malformed/security-research traffic on production interfaces.
