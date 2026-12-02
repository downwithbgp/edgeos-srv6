# H4-R3 — corrected physical runbook

Status: **PREPARED, NOT EXECUTED.** No physical retry is authorized by H4-R3. This
procedure becomes current only after the renewed owner authorization described in
[`authorization-package.md`](authorization-package.md).

## 1. Preconditions

- Owner authorization recorded; maintenance window agreed; owner present for the run.
- Local power access and independent wired recovery available; independent observer
  present for the evidence log.
- The single-peer overlay is confirmed and the recovery package is verified.
- The execution commit is frozen and recorded before any mutation. `make check` passes on
  that commit; the candidate is
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19,452 bytes) and
  is unchanged.
- The private environment (`H4_ERX_HOST`, `H4_ERX_UL_ADDR`, `H4_JAYNE_UL_ADDR`,
  `H4_MACVLAN_ADDR`, `H4_ERX_MAC`, `H4_UNDERLAY_PREFIX`) is exported only in the operator
  shell; none of it is written to the repository.

## 2. Read-only preflight

```sh
python3 scripts/h4/run-physical.py --preflight
```

Required: `H4_PREFLIGHT_PASS`. The preflight refuses when the module is already present,
when a stale `h4*` namespace or `/tmp/h4` staging exists on the ER-X or locally, or when a
starting resource gate fails. It stages nothing and mutates nothing.

## 3. Authorized execution

```sh
H4_PHYSICAL_AUTHORIZED=1 python3 scripts/h4/run-physical.py --execute \
  --execution-head <exact-execution-commit>
```

- `--preserve` is refused on the production path; the fail-closed teardown always runs.
- `--summary-out` must stay outside the repository.
- The controller stages the runtime, removes the duplicate tar after extraction, verifies
  the staged `sha256sum` output line by line, captures ER-X pre-invariants, then inserts
  the module once with a normal `insmod`.
- Every checkpoint is evaluated by `checkpoint_run`: a mandatory FAIL, a collector
  failure, a missing output or a violated resource gate aborts before the next checkpoint.
  H4-B through H4-G are never started after a failed H4-A.
- Runtime resource gates run before and after each checkpoint. Warning excursions are
  recorded as `WARN`; abort thresholds stop the run.

## 4. Abort behaviour

- On abort: no further checkpoint is started, the teardown still executes, and the result
  is `FAIL` with the exact failing assertion.
- If the teardown cannot complete safely (references not drained, boundary state present),
  the protective boundary and routes are **retained** and reported `RETAINED`; generic
  cleanup never deletes them.
- No automatic retry, no forced module removal, no reboot, no cache drop, no termination
  of unrelated workloads.

## 5. Evidence and teardown order

1. Guest cleanup (module references drained; one normal `rmmod`).
2. ER-X post-invariants capture; evidence tar to Jayne; pre/post comparison.
3. Staging removal (`/tmp/h4`).
4. Post-teardown resource gate, evaluated only after the staging is gone.
5. Physical controller summary written outside the repository.

## 6. Recovery

- Lost SSH or console: use the independent wired recovery path; do not reboot into
  production changes.
- Module stuck with references: identify the holder, stop only the experiment's own
  process, re-run the drain check; forced removal is not permitted.
- Boundary retained: keep it in place and recover under supervision; the retained state is
  reported, not silently deleted.

## 7. Stop conditions

The run stops at the first mandatory failure or resource abort. The owner decides whether
a new authorization is requested; the runner never retries on its own. No H5, merge, tag,
release, persistent installation or production deployment follows from an H4 result.
