# H4-R3 resource policy

Status: **ACTIVE ENFORCEMENT IMPLEMENTED; THE FAILED RUN IS NOT RECLASSIFIED.**

The machine-readable policy is
[`manifests/h4-r3/resource-policy.json`](../../manifests/h4-r3/resource-policy.json).

## 1. Five phases

| Phase | MemAvailable | rootfs free | `/tmp` free | Load |
|---|---|---:|---:|---:|
| starting | ≥ 96 MB | ≥ 100 MB | ≥ 64 MB | < 6 |
| pre-mutation readiness | ≥ 96 MB | ≥ 100 MB | ≥ 64 MB | < 6 |
| runtime warning | < 128 MB | < 120 MB | < 80 MB | ≥ 4 |
| runtime abort | < 96 MB | < 100 MB | < 64 MB | ≥ 6 |
| post-teardown recovery | ≥ 96 MB | ≥ 100 MB | ≥ 64 MB | < 6 |

The abort, starting, pre-mutation and post-teardown values are the existing approved H3
floors. The warning values are explicit headroom, not a redefinition. No lower runtime
threshold is adopted by R3.

## 2. Active enforcement

The rehearsal driver and the physical controller evaluate the gates, not a passive
sampler:

- `starting` after the SSH session is established and before the Jayne setup/staging.
- `pre-mutation` after staging and before the single `insmod`.
- `runtime` before and after every checkpoint (the Malta guest enforces memory/load and
  classifies target storage as `NOT_APPLICABLE`; the ER-X enforces all four directly).
- `post-teardown` after the module removal and after the experiment's own staging has been
  removed.

A failed starting/pre-mutation/runtime abort/post-teardown gate records `FAIL` and
prevents the next checkpoint (or fails the teardown). Warnings are recorded as `WARN` and
do not abort. The physical controller's `physical_resource_gate` uses the ER-X
`free`/`df`/`loadavg`; the checkpoint runtime gate uses the harness `H4_RESOURCE` line.

## 3. Controlled injection evidence

```
python3 scripts/h4/run-rehearsal.py --skip-build --inject-resource A
```

```
H4_CHECKPOINT_START A
H4_RESOURCE_INJECTED A
FAIL: resource gate runtime pre-A (injected resource violation (A))
H4_ABORTED checkpoint=H4-A: resource gate runtime pre-A
FAIL: A (resource gate runtime pre-A)
H4_REHEARSAL_RESULT pass=30 fail=2 other=6
H4_DRILL_EXIT rc=1
```

No `H4_CHECKPOINT_START B` through G appears. The fail-closed teardown still runs. The
injection is a controlled disposable-environment violation; no memory was exhausted on
the ER-X.

## 4. Physical evidence and staging reduction

The original physical run's measured timeline is in
[`memory-analysis.md`](memory-analysis.md). The staging alone breached the 96 MB
pre-mutation floor; the runtime minimum was 74,072 kB; the post-removal follow-up was
117,164 kB. The physical controller now stages the runtime, removes the duplicate runtime
tar immediately, uses the exact EdgeOS BusyBox `df`/`cut`, collects evidence to Jayne
before staging removal, and evaluates the post-teardown gate after the staging is gone.
The remaining runtime requirement can only be demonstrated by the next owner-authorized
physical run.

The original physical run is **FAIL**; it is not retrospectively compliant. A lower
runtime threshold is a separate owner decision and is not adopted here.
