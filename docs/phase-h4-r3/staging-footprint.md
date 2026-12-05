# H4-R3 — staging footprint and physical resource feasibility

Status: **PASS — the reduced package fits the approved floor at the measured baseline.
No physical retry, no threshold change.**

This record closes the remaining feasibility question: the R3 material showed the memory
timeline and the active gates, but not that the staging footprint had been reduced. The
package is now measured, itemized and reduced; the controller checks the required
headroom before staging and immediately before insertion.

## 1. What the previous package staged

Measured from the artifacts at HEAD `1bef141`; allocated values are page-rounded
(4096-byte pages, as tmpfs accounts them).

| Staged item | Purpose | Size (B) | Allocated (B) | Phase | Lifetime | Must reside on the ER-X? |
|---|---|---|---|---|---|---|
| `edgeos-runtime.tar` | transport of the runtime | 15,831,040 | 15,831,040 | staging | until extraction | **No** — pure transport duplicate |
| `runtime/sbin/ip` | EdgeOS ip (seg6/seg6local) | 563,712 | 565,248 | all | whole run | **No** — target ships the same binary |
| `runtime/sbin/xtables-multi` (+`ip6tables*` links) | qualified ip6tables | 88,340 | 90,112 | all | whole run | **No** — target ships the same binary |
| `runtime/bin/ping` (+`ping6` link) | EdgeOS ping6 | 70,840 | 73,728 | A (and the wrapper) | whole run | **No** — target ships `/bin/ping6` |
| `runtime/bin/busybox-edgeos` (+`df`, `cut`) | df/cut applets | 523,932 | 524,288 | all | whole run | **No** — target BusyBox carries both |
| `runtime/lib/mipsel-linux-gnu` | libraries for the above | 12,908 kB content | 15,368 kB tree | all | whole run | Only a **2,917 kB closure** is needed if staged |
| `runtime/lib/xtables` | 119 ip6tables extensions | 659,456 | 660 kB | all | whole run | **No** — target ships the same set |
| `srv6_core.ko` | module under test | 19,452 | 20,480 | insertion→removal | until `rmmod` | **Yes** |
| `h4-legacy.sh` | committed harness | 29,894 | 32,768 | setup→teardown | whole run | **Yes** |
| `bin/h4-ping6` | EdgeOS compatibility wrapper | 3,251 | 4,096 | A | until teardown | **Yes** |
| `bin/sr6inject` | raw injector | 695,152 | 696,320 | G | until G completes | **Yes** |
| `bin/srv6sniff` | packet capture | 696,072 | 696,320 | captures | until teardown | **Yes** |
| `bin/udp6` | UDP6 service | 685,980 | 688,128 | B–F | until teardown | **Yes** |
| `bin/tcp6` | TCP6 service | 681,564 | 684,032 | B–F | until teardown | **Yes** |
| `bin/busybox` | static bounded `timeout` | 2,534,936 | 2,535,424 | A (ping6 bound) | until teardown | Only if the target has no `timeout` (EdgeOS has none) |
| `bin/capture-invariants.sh` | ER-X pre/post invariants | 5,825 | 8,192 | pre/post | until teardown | **Yes** |
| `caps/*.cap`, `private/` | packet and invariant evidence | growth | growth | per checkpoint | until evidence collection | Only during their phase (streamed to Jayne at teardown) |

**Measured peak: 36,933,632 B = 36,068 kB** (tar + extracted runtime + experiment files).
**Steady state after tar removal: 21,102,592 B = 20,608 kB.** The original physical run's
Shmem attribution was **31,392 kB**, matching the tar plus the extracted runtime tree.

Unnecessary by inspection: the 15.8 MB transport tar, the full 12.9 MB library directory
(the real ELF closure is 11 files / 2,917 kB), the duplicated target userspace binaries
and applets, and the 2.5 MB static BusyBox when a target `timeout` exists.

## 2. The reduced package

The target already runs the exact EdgeOS 3.0.1 (`ER-e50.v3.0.1.5862409`) userspace; the
physical run already invoked the target `/sbin/ip` (no `H4_IP` override) and the target
`/bin/ping6`. Those utilities are reused, bound by sha256 verification at staging:

| Reused target utility | SHA-256 | Why it is safe |
|---|---|---|
| `/sbin/ip` | `a60e853d…` | Same firmware binary; contains `seg6local`/`End.DT6`; already used in the physical run |
| `/bin/ping6` | `7bd26191…` | Same firmware binary; the wrapper already used it |
| `/sbin/ip6tables` | `066b447c…` | Same `xtables-multi` bytes from the same firmware |
| `/bin/busybox` (`df`, `cut`) | `9d7ca334…` | Same firmware BusyBox; the resource report already needs only `df`/`cut` |

Any mismatch refuses the run before staging (fail closed); there is no duplicated-runtime
fallback, because staging it plus the minimal set would exceed the observed baseline.

Staged set (all of it experiment-owned):

| Item | Allocated (B) |
|---|---|
| static timeout BusyBox | 2,535,424 |
| `sr6inject` | 696,320 |
| `srv6sniff` | 696,320 |
| `udp6` | 688,128 |
| `tcp6` | 684,032 |
| `srv6_core.ko` | 20,480 |
| `h4-legacy.sh` | 32,768 |
| `h4-ping6` | 4,096 |
| `capture-invariants.sh` | 8,192 |
| **Peak staging** | **5,365,760 B = 5,240 kB** |

Planning estimate **5,376 kB** (5,240 kB allocated + directory overhead), tolerance
512 kB. The static timeout BusyBox is skipped entirely when the target has a `timeout`
(EdgeOS 3.0.1 does not, so it is staged and symlinked as `/tmp/h4/bin/timeout`).

Reduction: **36,068 kB → 5,376 kB** planned peak (−85%); the tar duplicate and the
12.9 MB library copy are gone, and the measured staging will be re-checked on the target
(`du -sk /tmp/h4`) before insertion.

## 3. Conservative resource budget

Measured values come from the physical H4 run (ER-X); estimated values are planning
figures. Malta guest memory is **not** used as evidence of MT7621 consumption.

| Quantity | Value | Kind |
|---|---|---|
| Starting minimum (`MemAvailable`) | 81,920 kB (80 MiB) | **owner-approved experimental guardrail** |
| Pre-insertion minimum | 73,728 kB (72 MiB) | owner-approved experimental guardrail |
| Runtime warning | < 65,536 kB (64 MiB) | owner-approved experimental guardrail |
| Runtime hard abort floor | 49,152 kB (48 MiB) | owner-approved experimental guardrail |
| Post-teardown floor | 49,152 kB (48 MiB) | owner-approved experimental guardrail |
| Peak staging (minimal set) | 5,240 kB | estimated from page-rounded artifact sizes |
| Staging estimate with overhead | 5,376 kB | planning value |
| Experiment-window delta | 10,304 kB | **measured** in the physical run |
| Safety margin | 2,048 kB | planning value (independent of the floor) |
| Budget check at the starting minimum | 81,920 − 5,376 − 10,304 − 2,048 = 64,192 kB | 15,040 kB above the hard floor |
| **Pre-staging headroom requirement** | **81,920 kB** | max(starting minimum, 66,880 kB budget) |
| **Pre-insertion requirement** | **73,728 kB** | max(pre-insertion minimum, 66,744 kB budget) |
| Measured physical baseline | 117,364 kB | measured |
| Post-teardown recovery | returns to ≈ baseline | measured 117,164 kB after staging removal (original follow-up) |

The gates are checked by `headroom_gate` **before any staging** and **immediately before
`insmod`** (not after staging has already consumed the headroom), and the post-staging
`du -sk /tmp/h4` is compared with the 5,376 + 512 kB budget before insertion. A shortfall
aborts before mutation. The memory thresholds are the owner-approved experimental
guardrails (2026-12-02); the storage floors and load limit are unchanged, and the
measured delta and safety margin remain additional budget checks. No obsolete 96 MiB
requirement is retained in any phase.

## 4. Enforcement and verification

- `scripts/h4/run-physical.py`: target-utility verification, minimal staging,
  `required_start_kb`, `headroom_gate`, `staging_budget_ok`, post-staging measurement.
- `manifests/h4-r3/resource-policy.json`: `staging_budget` block with the derivation.
- `scripts/h4/test_staging_budget.py` (36 tests): package allocation, arithmetic, pinned
  firmware hashes, no runtime archive, over-budget refusal, firmware-mismatch refusal, a
  scripted off-device rehearsal of the staging sequence (target-timeout reuse and the
  static-BusyBox path), allocated-size vs Shmem separation, cleanup/staging-retention
  ordering, the existing-state guard and the fail-closed lifecycle contract.
- `scripts/h4/test_physical_lifecycle.py` (6 root-level tests): the exact `/tmp/h4` layout,
  authoritative path, cleanup-failure retention and recovery, undrained references,
  evidence read-only behaviour and host-failure retention.
- The controller now logs the unfiltered `du -sk /tmp/h4` allocation separately from the
  Shmem delta; the parser is pinned by realistic echoed-CRLF fixtures, including the old
  bare `awk` output and a `Shmem:` line (both correctly refused).
- `make check` rc=0; the complete clean rehearsal on this tree passed 148/0/38 with rc=0.

## 5. Limitations

- The staging allocation is computed from the qualified artifacts (page-rounded), not yet
  measured on the ER-X; the next run measures it with `du -sk` before insertion and fails
  closed above the budget.
- The experiment-window delta is the measured physical value; no new physical run was
  performed, and no ER-X memory figure is inferred from Malta.
- A firmware mismatch on the target refuses the run rather than staging a duplicate
  runtime; this is deliberate and documented in the runbook.
