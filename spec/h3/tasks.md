# H3 tasks

Baseline `15265b753da5640598399553c8d653f26339f63f`; branch `sr-iv-b/h2-readiness`.
Physical execution was completed on 2026-12-01. **H3 PASS for the isolated experiment**;
production readiness is false, the stock-core residual remains unwaived, and H4 was not
started.

| # | Task | Status | Evidence |
|---|---|---|---|
| H3-0 | Freeze the exact candidate, H2 baseline, authorization boundary, insertion gates and checkpoint definitions | **PASS** | `spec/h3/requirements.md`, `spec/h3/design.md` |
| H3-1 | Build a resource-bounded four-namespace veth harness with setup, forwarding assertions, fail-closed namespace guards, failure handling and teardown | **PASS** | `test/h3/h3-forwarding.sh`, `scripts/h3/run-malta-h3.sh`, `scripts/h3/build-tools.sh` |
| H3-2 | Rehearse the exact command sequence on Malta with the EdgeOS `ip` binary and static test tools | **PASS** — 146/0/6, abort and preserve drills, normal removal PASS | `manifests/h3/evidence/malta-h3.log`, `docs/phase-h3/rehearsal.md` |
| H3-3 | Record EdgeOS iproute2, utility and module-dependency compatibility; exclude unqualified module loads and the loopback anchor | **PASS** — physical and off-device | `docs/phase-h3/edgeos-compatibility.md`, `manifests/h3/candidate.json` |
| H3-4 | Prepare and execute the physical P0/P1 gates, invariant capture/comparison, continuous monitoring, abort-preserve policy and recovery runbook | **PASS** — executed | `docs/phase-h3/runbook.md`, `docs/phase-h3/physical-results.md` |
| H3-5 | Rehearse failure handling: the deliberate checkpoint abort drill and the preserve-mode drill | **PASS** | `test/h3/abort-drill.sh`, `test/h3/preserve-drill.sh`, `manifests/h3/evidence/abort-drill.log`, `manifests/h3/evidence/preserve-drill.log` |
| H3-6 | Record the candidate identity, physical checkpoints, packet evidence and decision | **PASS** | `manifests/h3/physical.json`, `manifests/h3/gates.json` |
| H3-7 | Add CI validation, documentation index entries and publication-safety checks | **PASS** | `scripts/ci/check-h3-manifests.py`, `scripts/h3/test-compare-invariants.py`, `Makefile`, `scripts/ci/check-docs.py` |
| H3-8 | Execute the deferred preserve-mode drill in Malta: preserve namespaces/SID/logs, copy evidence, clean up and verify reference drain | **PASS** | `manifests/h3/evidence/preserve-drill.log`, `docs/phase-h3/rehearsal.md` |
| H3-9 | Final off-device preflight: `make check`, candidate identity, harness audit, invariant self-test and preserve drill | **PASS** | `manifests/h3/candidate.json`, `docs/phase-h3/results.md` |
| H3-10 | Router-dependent physical preflight: fresh production baseline, kernel/veth confirmation, concurrency, resources, storage and namespace/interface names | **PASS** | `docs/phase-h3/physical-results.md`, `manifests/h3/physical.json` |
| H3-P | Physical P0/P1, one qualified insertion, H3-A to H3-E, one normal removal and teardown | **PASS** — 151/0/0; invariants and observer PASS | `manifests/h3/physical.json`, `docs/phase-h3/physical-results.md` |
| H3-D | H3 decision gate | **PASS — isolated experiment** | `docs/phase-h3/results.md`, `manifests/h3/physical.json` |

## Checkpoint status

| Checkpoint | Malta rehearsal | Physical execution |
|---|---|---|
| P0 pre-insertion gate | documented only | **PASS** |
| P1 post-insertion gate | documented only | **PASS** |
| H3-A baseline namespace forwarding | **PASS** | **PASS** 9/0 |
| H3-B single-segment forwarding | **PASS** | **PASS** 23/0 |
| H3-C multi-segment End/End.X/TCP | **PASS** | **PASS** 38/0 |
| H3-D service isolation and recovery | **PASS** | **PASS** 43/0 |
| H3-E MTU and error handling | **PASS** | **PASS** 19/0 |
| Abort drill / failure handling | **PASS** | **NOT EXERCISED** (physical run did not abort) |
| Preserve-mode drill (controlled trigger) | **PASS** | **NOT EXERCISED** (rehearsal only) |
| Teardown and normal removal | **PASS** | **PASS** |

The physical PASS is limited to the isolated, temporary experiment. It does not establish
production readiness, hardware offload, performance, general SRv6 standards compliance, FRR
activation, production firewall enforcement, a recovery rehearsal or a security waiver. The
stock-core validator residual remains unwaived.

## Hard stops

- Do not proceed to H4, external interoperability, performance testing or production
  deployment. The H3 decision gate is reached and stops the phase.
- Do not deploy the module persistently, enable autoload or change production routing,
  RPDB, firewall, BGP or VXLAN state.
- Do not claim production security readiness or a security waiver; the stock-core residual
  remains unwaived.
- Do not force module removal or repeat the physical experiment without a new authorization.
