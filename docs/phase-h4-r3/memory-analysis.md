# Physical memory timeline and attribution

Status: **EVIDENCE ANALYSIS — no new physical measurement was invented.**

The analysis uses the original physical execution at HEAD `d955878…`: the P0 read-only
baseline, `resources.log` (10-second samples), `dmesg.log`, the invariant captures and a
single read-only post-removal follow-up. Per-process RSS, socket-buffer and
routing/neighbor-table allocations were not sampled and are classified **unavailable**.

## 1. Timeline

| Stage | Time (UTC) | MemAvailable | rootfs free | `/tmp` free | Load | Module | Gate |
|---|---|---:|---:|---:|---:|---|---|
| Pre-staging P0 | 2026-12-02 00:26 | **117,364 kB** | 127,220 kB | 126,408 kB | 1.48 | absent | starting PASS |
| Post-staging, pre-mutation | 00:42:51 | **84,376 kB** | 127,220 kB | 94,964 kB | 1.14 | absent | pre-mutation FAIL |
| Second post-staging capture | 00:29 | 85,408 kB | 127,220 kB | — | — | absent | pre-mutation FAIL |
| Post-insertion | 00:45:30 | **74,072 kB** | 127,276 kB | 94,916 kB | 2.87 | present | runtime FAIL |
| Runtime minimum | 00:45:30 | **74,072 kB** | 127,276 kB | 94,916 kB | 2.97 | present | runtime FAIL |
| Post-module-removal | 00:47:17 | 84,320 kB | 127,276 kB | 94,764 kB | 2.05 | absent | staging still present |
| Post-teardown with staging | 00:48:49 | **82,248 kB** | 127,276 kB | 94,636 kB | 1.50 | absent | post-teardown FAIL |
| Post-staging-removal follow-up | 01:59:18 | **117,164 kB** | 127,136 kB | 126,412 kB | 1.59 | absent | post-teardown PASS |

The 10-second samples do not label the exact checkpoint boundaries. The per-checkpoint
minima, the post-removal value inside the original run and the per-process/slab/socket
split are unavailable; they are not reconstructed. The follow-up is supplemental
read-only evidence, not a retrospective change to the failed run.

## 2. Attribution

| Contributor | Evidence | Size |
|---|---|---:|
| Staging tmpfs | `/tmp` used at 00:42:51 vs P0; `Shmem` | 31,960 kB / 31,392 kB delta |
| Page cache | `Cached` 76,328 kB post-staging vs 50,144 kB post-removal | ~26 MB, reclaimable |
| Slab / SUnreclaim | 48,920 / 20,828 post-staging vs 48,412 / 21,048 post-removal | effectively unchanged |
| Experiment window | module + topology + capture window, post-staging 84,376 vs runtime 74,072 | ~10,304 kB |
| Userspace RSS, sockets, routing/neighbor tables | not sampled | unavailable |
| Kernel module memory | not isolated | unavailable |

The staging runtime (including the duplicate 15.8 MB runtime tar) and its tmpfs/page-cache
footprint account for the largest measured component. The memory thresholds were revised
by the owner on 2026-12-02 to prospective experimental guardrails (80/72/64/48 MiB); the
original measurements above are retained unchanged and neither previous attempt is
reclassified. That duplicate is removed in the
corrected package: the target userspace is reused under hash verification and only the
experiment's own files are staged (5,240 kB allocated; see
[`staging-footprint.md`](staging-footprint.md)). The ER-X measurements remain the only
evidence for MT7621 memory; the Malta guest's values are not used for that purpose. The slab/SUnreclaim values are
unchanged within measurement noise; there is **no evidence of a leak**. No production
cache was dropped and no unrelated workload was terminated.

## 3. Reconciliation with the 96 MB policy

- The **starting** P0 condition was satisfied (117,364 kB ≥ 96 MB).
- The **pre-mutation** readiness after staging was violated (84,376 kB < 96 MB) before the
  module was inserted.
- The **runtime** floor was violated (74,072 kB).
- The **post-teardown** sample with the staging still present was violated (82,248 kB);
  the post-staging-removal follow-up recovered to 117,164 kB.

The 96 MB floor was therefore satisfied at the starting condition, not at pre-mutation or
runtime. The original run is not redefined as compliant. The corrected staging removes the
duplicate runtime tar after extraction (15,831,040 bytes not duplicated on the target);
no further runtime pruning is implemented, and the next owner-authorized run must
demonstrate the approved 96 MB pre-mutation/runtime floors. No lower runtime threshold is
adopted by R3; any change requires separate owner approval.
