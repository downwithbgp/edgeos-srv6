# H3 tasks

Baseline `15265b753da5640598399553c8d653f26339f63f`; branch `sr-iv-b/h2-readiness`.
Physical execution is **NOT AUTHORIZED** and **NOT TESTED**.

| # | Task | Status | Evidence |
|---|---|---|---|
| H3-0 | Freeze the exact candidate, H2 baseline, authorization boundary, insertion gates and checkpoint definitions | **PASS** | `spec/h3/requirements.md`, `spec/h3/design.md` |
| H3-1 | Build a resource-bounded four-namespace veth harness with setup, forwarding assertions, fail-closed namespace guards, failure handling and teardown | **PASS** | `test/h3/h3-forwarding.sh`, `scripts/h3/run-malta-h3.sh`, `scripts/h3/build-tools.sh` |
| H3-2 | Rehearse the exact command sequence on Malta with the EdgeOS `ip` binary and static test tools | **PASS** — 146/0/6, abort drill and normal removal PASS | `manifests/h3/evidence/malta-h3.log`, `docs/phase-h3/rehearsal.md` |
| H3-3 | Record EdgeOS iproute2, utility and module-dependency compatibility; exclude unqualified module loads and the loopback anchor | **PASS** | `docs/phase-h3/edgeos-compatibility.md`, `manifests/h3/candidate.json` |
| H3-4 | Prepare the physical P0/P1 gates, invariant capture/comparison, continuous monitoring, abort-preserve policy and recovery runbook | **PASS (prepared)** | `docs/phase-h3/runbook.md`, `scripts/h3/capture-invariants.sh`, `scripts/h3/compare-invariants.py` |
| H3-5 | Rehearse failure handling: the deliberate checkpoint abort drill and the preserve-mode drill | **PASS** | `test/h3/abort-drill.sh`, `test/h3/preserve-drill.sh`, `manifests/h3/evidence/abort-drill.log`, `manifests/h3/evidence/preserve-drill.log` |
| H3-8 | Execute the deferred preserve-mode drill in Malta: preserve namespaces/SID/logs, copy evidence, clean up and verify reference drain | **PASS** | `manifests/h3/evidence/preserve-drill.log`, `docs/phase-h3/rehearsal.md` |
| H3-9 | Final off-device preflight: `make check`, candidate identity, harness audit, invariant self-test and preserve drill | **PASS** | `manifests/h3/candidate.json`, `docs/phase-h3/results.md` |
| H3-10 | Router-dependent physical preflight: fresh production baseline, kernel/veth confirmation, concurrency, resources, storage and namespace/interface names | **BLOCKED — AWAITING_OWNER_ACTION** | `docs/phase-h3/results.md`, `docs/phase-h3/runbook.md` |
| H3-6 | Prepare the candidate identity and per-checkpoint manifest; record every physical checkpoint as NOT TESTED | **PASS** | `manifests/h3/candidate.json`, `manifests/h3/gates.json` |
| H3-7 | Add CI validation, documentation index entries and publication-safety checks | **PASS** | `scripts/ci/check-h3-manifests.py`, `scripts/h3/test-compare-invariants.py`, `Makefile`, `scripts/ci/check-docs.py` |
| H3-P | Physical P0/P1, one qualified insertion, H3-A to H3-E execution, one normal removal and teardown | **NOT TESTED — NOT AUTHORIZED** | `docs/phase-h3/runbook.md` |
| H3-D | H3 decision gate | **NOT REACHED** | `docs/phase-h3/results.md` |

## Checkpoint status

| Checkpoint | Malta rehearsal | Physical execution |
|---|---|---|
| P0 pre-insertion gate | documented only | **NOT TESTED** |
| P1 post-insertion gate | documented only | **NOT TESTED** |
| H3-A baseline namespace forwarding | **PASS** | **NOT TESTED** |
| H3-B single-segment forwarding | **PASS** | **NOT TESTED** |
| H3-C multi-segment forwarding | **PASS** | **NOT TESTED** |
| H3-D service isolation and recovery | **PASS** | **NOT TESTED** |
| H3-E MTU and error handling | **PASS** | **NOT TESTED** |
| Abort drill / failure handling | **PASS** | **NOT TESTED** |
| Preserve-mode drill (controlled trigger) | **PASS** | **NOT TESTED** |
| Teardown and normal removal | **PASS** | **NOT TESTED** |

A Malta rehearsal PASS is evidence about the harness and the 4.14.54 reference, not about
MT7621 hardware. Physical PASS requires actual forwarding, discriminating isolation results,
normal teardown and preserved production invariants. No checkpoint may be promoted on the
strength of route installation alone.

## Hard stops

- Do not perform any physical insertion, route, namespace or traffic step from this phase
  without the separate owner authorization and maintenance window. The router-dependent
  preflight is currently **BLOCKED** and the owner gate is **AWAITING_OWNER_ACTION**.
- Do not load `dummy` or any additional module on the router. The harness requires the
  already-loaded stock `veth`; if it is absent, H3 is BLOCKED and requires a separately
  authorized owner action.
- Do not use `lo` as a SID anchor.
- On a kernel BUG/Oops/WARNING/refcount anomaly or an isolation-boundary violation,
  preserve the namespaces and module state and stop; do not delete namespaces or `rmmod`.
- Do not proceed to H4, external interoperability, performance testing or production
  deployment.
