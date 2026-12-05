# H4-R3 — corrected off-device regression

Status: **PASS (off-device).** Two complete rehearsals from clean environments and all
applicable failure drills passed on the final corrected tree. The physical H4 verdict
remains **FAIL** at H4-A; nothing here re-runs or redefines it.

Machine-readable record: [`../../manifests/h4-r3/regression.json`](../../manifests/h4-r3/regression.json).
Private logs: `~/.work/h4/r3c-*.out` on Jayne (not committed; they contain the lab
captures and are publication-sensitive).

## 1. Complete rehearsals

| Run | Records | PASS | FAIL | Classified | Result |
|---|---|---|---|---|---|
| `full-1` (clean environment) | 186 | 148 | 0 | 34 `NOT_APPLICABLE`, 2 `UNSUPPORTED`, 1 `NATIVE_REJECTION`, 1 `NOT_QUALIFIED` | `H4_REHEARSAL_RESULT pass=148 fail=0 other=38`, `H4_DRILL_EXIT rc=0` |
| `full-2` (clean environment) | 186 | 148 | 0 | same | `H4_REHEARSAL_RESULT pass=148 fail=0 other=38`, `H4_DRILL_EXIT rc=0` |

Both runs started from a freshly built runtime and initramfs (`malta-h4.cpio.gz` rebuilt,
kernel `4.14.54`, Malta reference module `5f934840…`), completed H4-A through H4-G and
finished the fail-closed teardown with the production-invariant comparison.

The classified items are unchanged from the R2/H4 records: the two raw-injection tool
limitations, the Destination Options `NATIVE_REJECTION`, the Hop-by-Hop `NOT_QUALIFIED`
case, and the Malta `NOT_APPLICABLE` storage floors. None is counted as a security PASS.

## 2. Enforcement drills

| Drill | Evidence | Result |
|---|---|---|
| Injected mandatory failure at H4-A | `H4_CHECKPOINT_START A` → `FAIL: A: injected mandatory failure` → `H4_ABORTED checkpoint=H4-A`; no `H4_CHECKPOINT_START B`–`G`; `45 pass / 2 fail / 10 classified`; teardown `PASS: teardown (all experimental state removed)` | Abort before the next checkpoint; teardown still fail-closed |
| Injected runtime resource violation at H4-A | `FAIL: resource gate runtime pre-A (injected resource violation (A))` → `H4_ABORTED checkpoint=H4-A: resource gate runtime pre-A`; no B–G; `30 pass / 2 fail / 6 classified` | A violated gate prevents the checkpoint body and every later checkpoint |
| Preserve drill | `--preserve --only A,B`; `H4_DRILL_EXIT rc=3`; `PRESERVED` teardown record; state retained for guided recovery | Preserve path still stops short of cleanup and reports rc=3 |
| Host-route failure injection | `--inject host-route`; H4-G route assertion fails, `FAIL: teardown host remaining forwarding state removed` is not claimed, `RETAINED` protective boundary; `124 pass / 2 fail`; `rc=1` | Failure propagates to the checkpoint result; the boundary is retained rather than deleted by generic cleanup |
| Single-checkpoint clean drill | `--only A`; `45 pass / 0 fail / 10 classified`; `rc=0` | Setup, H4-A and teardown are clean in isolation |

The mandatory-abort drill is also pinned as an automated contract test
(`scripts/h4/test_checkpoint_contract.py`), so `make check` fails if `checkpoint_run`
stops aborting, if the resource gate stops failing closed, if a classified observation
starts aborting, or if the physical controller loses its owner guard.

## 3. EdgeOS command compatibility

- The wrapper `test/h4/h4-ping6` is staged as `/tmp/h4/bin/h4-ping6` and invoked through
  the harness (`sh /test/h4-legacy.sh ping6 IFACE DEST COUNT BOUND`).
- Its selftest (`test/h4/test-h4-ping6.sh`) covers delivered, no-reply, partial, timeout,
  invocation failure and missing-binary classes; the four-way exit contract is unchanged.
- The full rehearsal exercises the wrapper against the Malta guest; the physical
  controller stages the same wrapper with `H4_PING6=/bin/ping6` and
  `H4_TIMEOUT=/tmp/h4/bin/timeout` for the ER-X.

## 4. Defect caught by the regression

The first final-tree batch failed teardown with `name 'line_token' is not defined`: the
driver used the new whole-line token helper without importing it. The import was added,
both contract and parser tests were re-run, and the complete batch (two full runs and five
drills) was repeated on the fixed tree. The failing batch and the corrected batch are both
retained in the private work directory; the published records reference only the corrected
tree.

## 5. Reference-environment corrections measured

- Duplicate staging removed: the runtime tar (15,831,040 bytes) is deleted after
  extraction instead of being uploaded and kept a second time on the target.
- Collectors and receivers are started per checkpoint and terminated after each one; no
  concurrent capture of the same interface is used.
- The teardown ordering collects evidence before staging removal and evaluates the
  post-teardown resource gate only after the staging is gone.
- No kernel module change, no transport change and no reduction in mandatory coverage.

## 6. Preservation

- The original physical execution record (`manifests/h4/physical.json`) and its verdict
  are untouched; the harness it pinned is archived byte-exactly as
  `manifests/h4/evidence/h4-legacy.physical.sh` (`f46d16cc…`).
- The earlier R2/R3 rehearsal logs and drill outputs remain in the private work
  directory; the R2 records in `manifests/h4/rehearsal.json` are unchanged.
- No physical mutation, retry or router setting change was performed in R3.
