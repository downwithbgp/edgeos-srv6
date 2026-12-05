# H4-R3 tasks

Status: **OFF-DEVICE REMEDIATION. NO PHYSICAL EXECUTION AUTHORIZED.**

## 1. Freeze and inspect

- [x] Verify baseline `585d064a20c2ff3f2acb39eede6b73742cdc79ae`, branch
  `sr-iv-b/h2-readiness`, clean worktree.
- [x] Retain the exact candidate `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
  (19,452 bytes), the macvlan/VXLAN architecture and the physical H4 FAIL record.
- [x] Read-only inspect the EdgeOS `/bin/ping6 -> ping` binary, the root shell alias
  `_vyatta_op_run ping6`, the supported options, the static BusyBox `timeout`, and the
  physical evidence.

## 2. EdgeOS compatibility

- [x] Implement `test/h4/h4-ping6` with the absolute `/bin/ping6` path, explicit `-I`,
  `-c`, `-W`, the external timeout and the five-way outcome classification.
- [x] Stage the exact EdgeOS `ping`/`ping6` and its libraries into the H4 runtime; stage
  the static BusyBox `timeout`.
- [x] Add the wrapper to the Malta initramfs and use it in the H4-A assertion.
- [x] Audit every physical-adapter command and record the compatibility table.
- [x] Add compatibility/unit tests for the wrapper and the command rewrite.

## 3. Physical parser

- [x] Add `scripts/h4/physical_session.py` with the persistent root SSH session, CRLF
  normalization, line-anchored tokens and timeout/collector classification.
- [x] Add `scripts/h4/test_physical_session.py` covering the echoed-token and CRLF
  regressions.
- [x] Add the guarded `scripts/h4/run-physical.py` controller and bind it to the committed
  driver.

## 4. Checkpoint enforcement

- [x] Add `checkpoint_run` to the rehearsal driver; abort on any new mandatory FAIL before
  the next checkpoint.
- [x] Add `--inject-mandatory <checkpoint>` and prove the later checkpoints are not
  started.
- [x] Verify classified observations do not abort; collector failures do.
- [x] Verify fail-closed teardown and boundary retention on the injected abort.

## 5. Resource policy

- [x] Add `manifests/h4-r3/resource-policy.json` with starting, pre-mutation, warning,
  abort and post-teardown gates.
- [x] Add the harness `resource`/`resource-gate` commands and `H4_RESOURCE_FAIL` injection.
- [x] Enforce the gates in the driver/controller before and after every checkpoint and
  after teardown.
- [x] Prove a violated gate prevents the next checkpoint.
- [x] Analyze the physical memory timeline and attribution; classify unavailable values.
- [x] Reconcile the 96 MB starting floor with the measured run.

## 6. Overhead

- [x] Remove duplicate staging after extraction; stream/copy evidence to Jayne and remove
  local capture files after each checkpoint where safe.
- [x] Improve process ownership/termination (`ps -ef`, PID files) without reducing
  coverage.
- [x] Measure the reference-environment improvement.

## 7. Boundary observations

- [x] Record the exact physical/reference frames, counters, dispositions and callback
  behavior for the two raw injections, Destination Options and Hop-by-Hop.
- [x] Classify each difference and preserve the unwaived residual.

## 8. Regression and review

- [x] Build the corrected initramfs and run the full rehearsal twice from clean
  environments; all mandatory assertions pass.
- [x] Run the injected mandatory abort, the injected resource abort and the applicable
  abort/preserve/failure drills.
- [x] Run the independent review; resolve blocking findings.
- [x] Preserve the original physical failure and previous rehearsal evidence.

## 9. Publication and owner gate

- [x] Update the manifests, runbook and concise authorization package.
- [x] Run `make check`, the publication audit and applicable CI; push without force to
  draft PR #1.
- [x] Report the required R3 decision-gate items and stop at the renewed owner
  authorization gate.
