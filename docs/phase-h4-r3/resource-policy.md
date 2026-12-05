# H4-R3 resource policy

Status: **ACTIVE ENFORCEMENT — OWNER-APPROVED REVISION (2026-12-02); THE FAILED RUN IS NOT RECLASSIFIED.**

The machine-readable policy is
[`manifests/h4-r3/resource-policy.json`](../../manifests/h4-r3/resource-policy.json).

## 1. Five phases

| Phase | MemAvailable | rootfs free | `/tmp` free | Load |
|---|---|---:|---:|---:|
| starting | ≥ 81,920 kB (80 MiB) | ≥ 100 MB | ≥ 64 MB | < 6 |
| pre-insertion readiness | ≥ 73,728 kB (72 MiB) | ≥ 100 MB | ≥ 64 MB | < 6 |
| runtime warning | < 65,536 kB (64 MiB) | < 120 MB | < 80 MB | ≥ 4 |
| runtime hard abort | < 49,152 kB (48 MiB) | < 100 MB | < 64 MB | ≥ 6 |
| post-teardown recovery | ≥ 49,152 kB (48 MiB) | ≥ 100 MB | ≥ 64 MB | < 6 |

These are **owner-approved experimental guardrails**, not claimed production operating
limits. The previous 96 MiB floor was a conservative experimental policy; the original
physical run already demonstrated SRv6 interoperability at a 74,072 kB minimum with no
OOM, no allocation failure, no unexpected kernel diagnostic, no production interruption
and approximately complete recovery, and the staging footprint has since been reduced by
about 85%. The storage floors and the load limit are unchanged. The measured
experiment-window delta (10,304 kB) and the 2,048 kB safety margin remain additional
budget checks. No obsolete threshold is retained in any phase, including post-teardown.

## 2. Active enforcement

The rehearsal driver and the physical controller evaluate the gates, not a passive
sampler:

- `starting` after the SSH session is established and before the Jayne setup/staging.
- `pre-mutation` after staging and before the single `insmod`.
- `headroom pre-staging` before any staging: `MemAvailable` must satisfy the 81,920 kB
  starting minimum **and** the budget check `runtime_floor 49,152 + staging 5,376 +
  measured delta 10,304 + margin 2,048 = 66,880 kB`; the starting minimum is binding.
- `headroom pre-insertion` immediately before `insmod`: the 73,728 kB pre-insertion
  minimum **and** the budget check with the measured staging substituted (66,744 kB);
  the pre-insertion minimum is binding. At the starting minimum the budget check leaves
  64,192 kB, still 15,040 kB above the 49,152 kB hard abort floor.
- `runtime` before and after every checkpoint (the Malta guest enforces memory/load and
  classifies target storage as `NOT_APPLICABLE`; the ER-X enforces all four directly).
- `post-teardown` after the module removal and after the experiment's own staging has been
  removed.

A failed starting/pre-mutation/runtime abort/post-teardown gate records `FAIL` and
prevents the next checkpoint (or fails the teardown). Warnings are recorded as `WARN` and
do not abort. The physical controller's `physical_resource_gate` uses the ER-X
`free`/`df`/`loadavg`; the checkpoint runtime gate uses the harness `H4_RESOURCE` line.

Memory pressure is supplemented with `Shmem`, `Slab`, `SUnreclaim`, the `oom_kill`
counter, summed `allocstall`/`pgscan_direct`/`pgsteal_direct` deltas, socket in-use
counts, and the count of allocation-failure/OOM diagnostics. OOM kills or new
allocation/OOM diagnostics abort; a direct-reclaim stall is a warning and is escalated
only when it recurs in consecutive samples. Unsupported counters are classified
`NOT_APPLICABLE`, never silently healthy. Production connectivity is observed
independently and the pre/post production invariants are compared.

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
[`memory-analysis.md`](memory-analysis.md); the corrected package is itemized in
[`staging-footprint.md`](staging-footprint.md). The staging alone breached the 96 MB
pre-mutation floor; the runtime minimum was 74,072 kB; the post-removal follow-up was
117,164 kB. The package is now reduced from a 36,068 kB planned peak (15,831,040-byte
runtime tar plus a 15,400 kB extracted duplicate) to 5,376 kB by reusing the target's own
sha256-verified EdgeOS 3.0.1 userspace and staging only the experiment's files; the
static bounded `timeout` remains because EdgeOS has none. The controller checks the
81,920 kB starting minimum and the budget check before staging, the 73,728 kB
pre-insertion minimum and the budget check immediately before `insmod`, and the measured
`du -sk /tmp/h4` footprint against the budget. The revised thresholds are prospective:
the original physical run is **FAIL** and is not retrospectively compliant.
