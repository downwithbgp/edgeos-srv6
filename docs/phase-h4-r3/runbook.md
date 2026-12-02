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
- The controller reuses the target's own hash-verified EdgeOS 3.0.1 userspace and stages
  only the experiment's files (module, harness, wrapper, tools, invariant script and, when
  the target has no `timeout`, the static bounded `timeout`); it does not upload a
  duplicate runtime archive. It verifies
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
- If the teardown cannot complete safely (references not drained, boundary state present,
  cleanup command failure), the protective boundary, routes and the staged
  `/tmp/h4/h4-legacy.sh` recovery tooling are **retained** and reported `RETAINED`; generic
  cleanup never deletes them.
- Evidence collection is read-only with respect to the staging. It does not authorize
  staging deletion.
- No automatic retry, no forced module removal, no reboot, no cache drop, no termination
  of unrelated workloads.

## 5. Evidence and teardown order

1. Guest cleanup: the staged harness removes experimental SID/service routes, verifies the
   protective boundary, removes experiment namespaces and interfaces, and restores the
   temporary settings. A failure returns `H4_LEGACY_CLEANUP RETAIN` (protective state
   retained) or `H4_LEGACY_CLEANUP FAIL` (residual boundary chains); both stop here and
   retain the staging.
2. Module-reference drain; `rmmod` is attempted only when the reported count is zero.
   Normal module removal must succeed; it is never forced.
3. Independent guest residual verification: no module, no `h4` namespace, no experiment
   route, and the staged harness still present.
4. ER-X post-invariants capture; evidence tar to Jayne; pre/post comparison.
5. Host teardown: exact SID/service routes, temporary settings, experiment interfaces,
   saved boundary set and the protective boundary, then namespace removal.
6. Staging removal (`/tmp/h4`) **only after steps 1–5 all succeed**. If any step fails, the
   staging is retained and the teardown is reported as failed/residual.
7. Post-teardown resource gate, evaluated only after the staging is gone.
8. Physical controller summary written outside the repository.

## 6. Recovery

- Lost SSH or console: use the independent wired recovery path; do not reboot into
  production changes.
- Cleanup command failure or retained boundary: keep the staged `/tmp/h4` harness and the
  protective state in place, inspect the recorded failure and the evidence tar, and
  recover with `sh /tmp/h4/h4-legacy.sh cleanup` under supervision. Do not delete the
  staging until the qualified cleanup and module removal have succeeded.
- Module stuck with references: identify the holder, stop only the experiment's own
  process, re-run the drain check; forced removal is not permitted.
- Boundary retained: keep it in place and recover under supervision; the retained state is
  reported, not silently deleted.

## 7. Stop conditions

The run stops at the first mandatory failure or resource abort. The owner decides whether
a new authorization is requested; the runner never retries on its own. No H5, merge, tag,
release, persistent installation or production deployment follows from an H4 result.
