# H6 qualification

Status: **IMPLEMENTED — OFF-DEVICE QUALIFICATION IN PROGRESS.** H5 remains
PARTIAL — MEASURED AND SAFETY-LIMITED. The physical integration test is
deferred and not authorized.

## Specification review

The H6 specification was independently reviewed before implementation;
blocking findings were resolved in the reviewed revision. Reviewed
specification commit:
`c5137c9e12ec55ea2d720b6baaa3f0740566a321`.

## Evidence labels

All records are **implementation**, **off-device**, **emulated-configuration**
or **package-fixture** evidence. None is hardware, forwarding, production or
security evidence.

## Current regression evidence

| Suite | Focus | Result |
|---|---|---|
| `test/h6/test_h6.py` | validation/invalid/`disabled`, idempotency, golden H4 command graph, withdrawal, firewall ownership, rollback/residue, interrupted recovery, module references, hostile leaf, read-only status/show | 17 tests pass |
| `test/h6/test_package.py` | deterministic package build, package contents, install/upgrade/remove/refusal and no-activation lifecycle | 3 tests pass |

The reconciler is exercised against the fake `my_cli_shell_api` and fake argv
runtime in `test/h6/`; the package tests use a temporary root.

## Coverage

- Valid, invalid and `disabled` configurations; hostile leaf rejection before
  execution.
- Idempotent apply; change/withdraw/re-apply.
- Golden H4-qualified End, End.X and End.DT6 command forms, including the
  End.DT6 anchor device.
- Owned-chain/jump snapshots, out-of-sync reporting and unrelated-rule
  preservation.
- Partial rollback with immutable residue and interrupted-journal recovery.
- Module reference draining and non-forced removal.
- Package install/upgrade/remove/purge gates, unsupported-platform refusal and
  no activation.
- Read-only `status`, `routes`, `sids`, `segment-lists`, `firewall`, `module`
  and `config` commands and the `show srv6` templates.

## Deferred physical test

The minimum necessary physical integration test is defined in
[`../../spec/h6/requirements.md`](../../spec/h6/requirements.md). It covers
the exact artifact install, the vendor API active-family names, the boot/
post-hook path, module load/unload, the measured boundary and a clean
withdrawal. It is not authorized by this record.

No hardware qualification, production security readiness or general SRv6
standards compliance is claimed.
