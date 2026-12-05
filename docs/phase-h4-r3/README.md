# H4-R3 — physical qualification closure and execution-contract correction

Status: **H4 PASS — the renewed physical execution on execution commit
`b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a` completed every mandatory checkpoint
assertion, resource gate, production invariant and the automated teardown in one
compliant execution. The previous authorized R3 run remains not a compliant H4 PASS and
the original physical H4 FAIL record is unchanged.** The previous run on published HEAD
`8d636d4b688bf6c4eba3dd9b71e5b37c509acdfe` passed every mandatory checkpoint assertion
(167 PASS / 3 teardown FAIL / 4 classified) under the owner-approved 80/72/64/48 MiB
experimental guardrails; its teardown defect was corrected in
`0430f254738fbaba6799ed8c420fb7e5240bfb99`, and no previous record is reclassified.

The execution-lifecycle defect is corrected off-device in
`b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a`: the staged harness has one authoritative
path, failed teardown retains `/tmp/h4` as recovery tooling, evidence collection cannot
delete it, and a new execution refuses to start over retained state. The corrected tree
passed `make check`, the publication audit, the root end-to-end lifecycle test and the
reference cleanup-path, drain, mandatory-checkpoint and resource-gate drills. A renewed
physical authorization request is prepared; no physical retry has been performed.

The renewed physical execution on `b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a` completed on
2026-12-02 with **H4 PASS**: 176 PASS / 0 FAIL / 6 classified (182 records), all A–G
checkpoints, resource gates and production invariants passed, and the automated teardown
succeeded with zero module references and no residual state. The original physical FAIL
and the previous R3 run remain unchanged; the H4 decision gate is **PASS**. See
[`renewed-run-record.md`](renewed-run-record.md).

## 1. What R3 corrected

- **EdgeOS ping6:** the root shell aliases `ping6` to `_vyatta_op_run ping6`, which rejects
  `-W`. The exact `/bin/ping6` (iputils-s20161105) supports it. The committed
  `test/h4/h4-ping6` uses the absolute binary, explicit interface/count/destination and
  the qualified external timeout, with five-way outcome classification.
- **Mandatory checkpoints:** the original physical adapter recorded the H4-A FAIL and
  continued through H4-G. The committed `checkpoint_run` aborts on any new mandatory FAIL;
  the injected H4-A abort starts no B–G checkpoint and still tears down fail-closed.
- **Resource policy:** the physical staging alone dropped `MemAvailable` from 117,364 kB to
  84,376 kB before the module was present; the runtime minimum was 74,072 kB. The five
  explicit gates are enforced actively; the injected resource abort starts no B–G. The
  failed run is not redefined as compliant.
- **Staging/evidence:** the physical controller reuses the target's own verified
  EdgeOS 3.0.1 userspace and stages only the experiment's files, cutting the planned peak
  from 36,068 kB to 5,376 kB; evidence is collected to Jayne before staging removal and
  the post-teardown gate runs after the staging is gone.
- **Parser:** CRLF normalization and whole-line token matching remove the two pre-mutation
  false aborts; 16 regression tests cover them.
- **Boundary observations:** the four physical/reference differences are recorded as
  observations, not security PASS; the stock-core residual remains unwaived.

## 2. Decision gate

| Gate | Status |
|---|---|
| H4_R3_SPEC | PASS |
| H4_R3_PING6 | PASS — exact binary, wrapper, tests and guest evidence |
| H4_R3_CHECKPOINTS | PASS — injected mandatory abort, no B–G |
| H4_R3_RESOURCES | PASS — owner-approved 80/72/64/48 MiB policy, active gates, boundary tests, memory analysis |
| H4_R3_MONITORING | PASS — vmstat reclaim/stall, slab/shmem, socket, OOM diagnostics wired |
| H4_R3_ABORT_PATH | PASS — NOT_RUN/NOT_APPLICABLE classification and independent residual verification |
| H4_R3_BOUNDARY | PREPARED — analysis only; no security PASS; residual unwaived |
| H4_R3_REGRESSION | PASS — two clean full runs 148/0/38, injections and drills |
| H4_R3_FEASIBILITY | PASS — package itemized, reduced to 5,240 kB, budget enforced |
| H4_R3_CONTROLLER | PREPARED — owner-guarded; not executed |
| H4_R3_REVIEW | PASS — independent review, blocking findings resolved |
| H4_R3_LIFECYCLE | PASS — authoritative `/tmp/h4/h4-legacy.sh`, staging retention on failed teardown, existing-state guard, anchored parser |
| H4_R3_REQUALIFICATION | PASS — root E2E 6/6, cleanup-path drill 52/0/10, clean A 50/0/10, drain 45/3/8 (no forced removal), mandatory 50/2/10, resource 33/2/6, make check and publication audit |
| H4_R3_RENEWED_AUTH | EXECUTED — owner authorized; physical run completed |
| H4_R3_RENEWED_RUN | **PASS** — one complete compliant physical execution (176/0/6, 182 records); all A–G checkpoints, resource gates, production invariants and automated teardown PASS |
| H4_DECISION | **PASS** — H4 qualification complete; no H5 or production deployment |
| H4_R3_OWNER_GATE | CONFIRMED — owner renewed authorization and gave all current confirmations |
| H4_R3_PHYSICAL_ATTEMPT | ABORTED BEFORE MUTATION — pre-staging headroom gate under the former policy; no staging, no insertion, no checkpoint |
| H4_R3_PHYSICAL_RUN | **A–G MANDATORY PASS** (167/0/4); in-run teardown FAIL (3 records) on the controller path defect, fixed in `0430f25`; residual state cleaned by the qualified procedure and verified |
| H4_R3_PHYSICAL | **NOT A COMPLIANT PASS** — the in-run teardown requirement failed; H4 remains FAIL at the original execution |

The original H4 verdict remains **FAIL** at H4-A; the R3 work does not change it. The
renewed run is a separate compliant execution and the H4 decision gate is **PASS**; the
historical rows for the original FAIL and the previous R3 run remain unchanged.

## 3. Documents

| Document | Purpose |
|---|---|
| [`ping6-compatibility.md`](ping6-compatibility.md) | Exact EdgeOS implementation, root cause, wrapper, target-utility audit and tests |
| [`checkpoint-enforcement.md`](checkpoint-enforcement.md) | Root cause of the continued run, corrected abort contract and injected evidence |
| [`memory-analysis.md`](memory-analysis.md) | Physical memory timeline, attribution and unavailable measurements |
| [`resource-policy.md`](resource-policy.md) | Five resource phases, active enforcement, injection and threshold proposal |
| [`staging-footprint.md`](staging-footprint.md) | Exact staged package, itemized footprint, reuse verification and the conservative budget |
| [`boundary-observations.md`](boundary-observations.md) | Reference vs physical raw-injection and extension-header dispositions |
| [`regression.md`](regression.md) | Two clean full runs, injected aborts, drills and reference-environment corrections |
| [`assertion-accounting.md`](assertion-accounting.md) | 167 = 136 checkpoint + 31 lifecycle reconciliation; allocated staging vs Shmem |
| [`lifecycle-correction.md`](lifecycle-correction.md) | Authoritative harness path, staging retention, parser and off-device requalification |
| [`renewed-authorization-request.md`](renewed-authorization-request.md) | One complete physical H4 qualification request |
| [`renewed-run-record.md`](renewed-run-record.md) | Renewed physical execution: H4 PASS, 176/0/6, resource and teardown evidence |
| [`review.md`](review.md) | Independent-review findings and resolution |
| [`runbook.md`](runbook.md) | Corrected owner-guarded physical runbook |
| [`authorization-package.md`](authorization-package.md) | Renewed H4 owner authorization package |
| [`attempt-record.md`](attempt-record.md) | Authorized attempt record: preflight PASS, pre-mutation abort at the headroom gate, clean state, no retry |
| [`run-record.md`](run-record.md) | Authorized physical run: A–G mandatory PASS, teardown defect, qualified recovery, not a compliant pass |

Specification: [`../../spec/h4-r3/requirements.md`](../../spec/h4-r3/requirements.md),
[`design.md`](../../spec/h4-r3/design.md), [`tasks.md`](../../spec/h4-r3/tasks.md).
Machine-readable records: [`../../manifests/h4-r3/`](../../manifests/h4-r3/).

The exact candidate remains
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19,452 bytes);
the architecture and the mutation manifest are unchanged. No kernel implementation,
transport, candidate or production setting was changed. No H5, merge, tag, release,
persistent installation or production deployment is part of R3.
