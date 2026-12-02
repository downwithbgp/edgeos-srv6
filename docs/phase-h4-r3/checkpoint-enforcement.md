# Mandatory checkpoint enforcement

Status: **CORRECTED AND PROVEN OFF-DEVICE.**

## 1. Root cause of the continued physical run

The original physical execution used a session-scoped adapter whose loop called each
checkpoint function in sequence. The rehearsal driver's `expect()` recorded a `FAIL` in
the result list but did not raise or signal the checkpoint. The H4-A ping invocation
failed, the result list recorded the failure, and the loop continued to H4-B through
H4-G. The run was therefore non-compliant with the approved execution contract, even
though the later checkpoints passed.

The defect was in the orchestration layer, not in the SRv6 implementation or the
candidate. The original physical result remains FAIL and is not reinterpreted.

## 2. Corrected contract

`checkpoint_run(name, fn)` in `scripts/h4/run-rehearsal.py`:

1. snapshots the result list;
2. evaluates the pre-checkpoint runtime resource gate;
3. runs the checkpoint;
4. records an injected mandatory failure when requested;
5. evaluates the post-checkpoint runtime resource gate;
6. collects every new `FAIL` and raises `CheckpointFailure` before returning.

The main loop catches `CheckpointFailure`, logs `H4_ABORTED checkpoint=H4-<name>`, and
breaks **before** the next checkpoint. The `finally` cleanup still runs the ordered
fail-closed teardown. Classified `OBSERVED`, `NOT_QUALIFIED` and `NOT_APPLICABLE` results
are not `FAIL` and do not abort; collector failures and missing output are `FAIL`.

The physical controller (`scripts/h4/run-physical.py`) uses the same `checkpoint_run`,
so the committed and future physical paths share the enforcement.

## 3. Injected evidence

Command:

```
python3 scripts/h4/run-rehearsal.py --skip-build --inject-mandatory A
```

Evidence:

```
H4_CHECKPOINT_START A
FAIL: A: injected mandatory failure (off-device mandatory-abort regression)
H4_ABORTED checkpoint=H4-A: A: A: injected mandatory failure
FAIL: A (A: A: injected mandatory failure)
H4_REHEARSAL_RESULT pass=45 fail=2 other=10
H4_DRILL_EXIT rc=1
```

There is **no** `H4_CHECKPOINT_START B` through G. The teardown completed
`PASS: teardown (all experimental state removed)`. The injected failure is recorded in
the private R3 evidence and summarized in `manifests/h4-r3/regression.json`.

The normal corrected runs complete A–G at 148 pass / 0 fail / 38 classified
non-mandatory items; the resource-abort injection is recorded in
[`resource-policy.md`](resource-policy.md).

## 4. Classified observations and cleanup

- `OBSERVED`: the raw-injection and Destination Options cases; not a security PASS.
- `NOT_QUALIFIED`: the Hop-by-Hop case.
- `NOT_APPLICABLE`: the Malta guest's target-storage floor; the physical controller
  enforces the ER-X storage.
- `FAIL`: a mandatory assertion, a collector/missing-output failure, or an injected
  controlled violation.
- A guest cleanup `RETAIN` keeps the protective boundary and never removes it through a
  generic cleanup; the module removal is not attempted. The physical controller collects
  evidence and removes only its own staging, never the boundary.
- The physical controller refuses `--execute` without `H4_PHYSICAL_AUTHORIZED=1`; R3 did
  not set it.
