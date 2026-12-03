# H6 qualification

Status: **OFF-DEVICE QUALIFIED; H6-P PHYSICAL PARTIAL; H6-P2/H6-P3
CLOSURE SEPARATE.** H5 remains PARTIAL — MEASURED AND SAFETY-LIMITED. The
original H6-P physical campaign remains PARTIAL; its record is preserved in
[`../phase-h6-p/README.md`](../phase-h6-p/README.md) and
[`../phase-h6-p/results.md`](../phase-h6-p/results.md). The separate H6-P2
closure campaign records distinct verdicts in
[`../phase-h6-p/closure.md`](../phase-h6-p/closure.md), and the targeted
H6-P3 campaign records its own verdicts in
[`../phase-h6-p3/README.md`](../phase-h6-p3/README.md); neither retroactively
turns H6-P into a full pass.

## Specification review

The H6 specification was independently reviewed before implementation;
blocking findings were resolved in the reviewed revision. Reviewed
specification commit:
`c5137c9e12ec55ea2d720b6baaa3f0740566a321`.

## Evidence labels

All records are **implementation**, **off-device**,
**emulated-configuration**, **package-fixture**, **H6-P partial physical** or
**H6-P2 closure** evidence. The original H6-P physical campaign remains
PARTIAL. The H6-P2 closure did not include a reboot, a saved startup
configuration, TCP, a direct 0.1.8 multi-segment packet or external SID
exposure. No record is a production-security, standards-compliance or
hardware-performance claim.

## Current regression evidence

| Suite | Focus | Result |
|---|---|---|
| `test/h6/test_h6.py` | validation/invalid/`disabled`, idempotency, golden H4 command graph, simulated forwarding model, withdrawal, firewall ownership, rollback/residue, interrupted recovery, module references, hostile leaf, read-only status/show, fake configuration API (working/active layouts, multi-value parsing), post-hook source selection, unrelated preservation, docs registration/publication | 30 tests pass |
| `test/h6/test_package.py` | deterministic package build, package contents, install/upgrade/remove/refusal, version parameterization and post-hook selection | 6 tests pass |

The reconciler is exercised against the fake `my_cli_shell_api` and fake argv
runtime in `test/h6/`; the package tests use a temporary root. The fake API
covers working/active families, one-value-per-line and one-line multi-value
layouts, tagged-node reads, and fail-closed diagnostics. The fragment policy
is **inner-fragments-pass; outer-non-first-unqualified**: the closure probe
delivered a sender-fragmented 1800-byte datagram through two SID traversals
and contained unauthorized fragments, but an outer-fragment attempt was not
delivered and is not claimed.

## Coverage

- Valid, invalid and `disabled` configurations; hostile leaf rejection before
  execution.
- Idempotent apply; change/withdraw/re-apply.
- Golden H4-qualified End, End.X and End.DT6 command forms, including the
  End.DT6 anchor device.
- Simulated forwarding model over fake routes, labeled a model only.
- Owned-chain/jump snapshots, out-of-sync reporting and unrelated
  route/table/chain preservation.
- Partial rollback with immutable residue and interrupted-journal recovery.
- Module reference draining and non-forced removal.
- Package install/upgrade/remove/purge gates, unsupported-platform refusal and
  no activation.
- Fake `my_cli_shell_api` working/active families, multi-value and tagged-node
  reads, and fail-closed diagnostics.
- Session-aware commit post-hook selection (`reconcile-working` inside a
  configuration session, `reconcile-active` outside one).
- Read-only `status`, `routes`, `sids`, `segment-lists`, `firewall`, `module`
  and `config` commands and the `show srv6` templates.
- Docs registration and publication checks.

## Physical and closure status

The original H6-P physical campaign is **PARTIAL**; its record is preserved
in [`../phase-h6-p/README.md`](../phase-h6-p/README.md) and
[`../phase-h6-p/results.md`](../phase-h6-p/results.md). The H6-P2 closure
campaign corrected the 0.1.6/0.1.7 userspace defects and qualified package
source `bb7a170` (0.1.8) at execution HEAD `971cb7c`. It passed package
installation/inert/dependency/upgrade/rollback, native CLI and commit
lifecycle, single-segment End.DT6 delivery, two-segment route install and
order, aggregate rate limiting (including the 10 -> 5 pps update), the
measured security controls, transactional changes, disable/re-enable,
deletion, tamper/reconcile, package removal and production restoration.
H6-P remains **PARTIAL**; the separate closure verdicts and residuals are in
[`../phase-h6-p/closure.md`](../phase-h6-p/closure.md) and
[`../phase-h6-p/closure-results.md`](../phase-h6-p/closure-results.md).

The targeted **H6-P3** campaign on the same 0.1.8 package passed direct
multi-segment forwarding, bidirectional TCP, decoy non-delivery, table-101
service isolation, the aggregate limiter with multi-segment traffic, and
operational status through disable/re-enable/withdrawal. H6-P remains
**PARTIAL**; the H6-P3 record is
[`../phase-h6-p3/README.md`](../phase-h6-p3/README.md). No production
readiness, reboot or security waiver is claimed.

## Residuals

Physical reboot, saved experimental startup configuration and `/var/lib`
persistence across boot are **NOT_TESTED**. The H6-P3 targeted campaign passed
direct 0.1.8 multi-segment forwarding and bidirectional TCP; the earlier H6-P
manual 0.1.0 run retains one multi-segment UDP delivery, and the H6-P2
closure's direct multi-segment/TCP residual is superseded by H6-P3. The
closure probe measured SRH-less authorized acceptance and unauthorized
containment, Destination Options, the generic h4u1 → h4u0 ingress containment,
local End SID invocation and local non-SID vendor behavior, inner-fragment
delivery and unauthorized-fragment containment, and missing-state
reconciliation. HBH was rejected before the boundary (no policy claim); outer
non-first fragments were not delivered; decoy non-delivery was measured in
H6-P3; external SID exposure remains **NOT_TESTED**. The stock-core validator
residual remains unwaived. No hardware, production security, performance or
standards claim is made.
