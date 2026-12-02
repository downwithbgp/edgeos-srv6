# H4-R3 — renewed owner authorization package

Status: **EXECUTED — A–G MANDATORY PASS; IN-RUN TEARDOWN FAILED ON A CONTROLLER DEFECT;
NOT A COMPLIANT PASS.** The authorized run passed every mandatory checkpoint assertion
(167 PASS / 3 teardown FAIL / 4 classified) under the revised experimental guardrails. The
teardown path defect was corrected in `0430f25`; the residual state was cleaned by the
qualified procedure and verified. The original physical H4 verdict remains **FAIL** and is
not reclassified; a further attempt requires renewed owner authorization. See
[`run-record.md`](run-record.md) and [`attempt-record.md`](attempt-record.md).

## 1. Identity

| Item | Value |
|---|---|
| Candidate module | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes, vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Candidate changed | **No** — the H2/H3-qualified artifact, byte-identical to the failed run |
| Kernel/transport | **Unchanged** — macvlan private attach on the existing isolated lab VXLAN; no kernel implementation change, no transport redesign |
| Execution commit | `d22705ab7b49af81550f9dac6c7be290e227d68a` on `sr-iv-b/h2-readiness` (the reduced-staging feasibility closure; the record commit that follows records this hash only) |
| Previous physical execution | HEAD `d95587805bb66e4237f650fd93df0473aae15bbd`, result **FAIL** (H4-A invocation failure; memory floor breach) |
| Harness binding | `test/h4/h4-legacy.sh` `10bb6659…`; the harness used by the failed run is archived as `manifests/h4/evidence/h4-legacy.physical.sh` (`f46d16cc…`) and the immutable physical record still points to it |
| Stock-core residual | **Unwaived**; no security waiver requested or implied |

## 2. Changes relative to the previous physical run

- **Ping6 invocation:** the harness no longer calls the root-shell `ping6` alias with `-W`.
  The wrapper uses the absolute EdgeOS `/bin/ping6` (iputils-s20161105), explicit
  interface/count/destination and a bounded external timeout, and distinguishes invocation
  failure, timeout, no reply and partial reply from delivery failure.
- **Checkpoint enforcement:** a failed mandatory assertion now aborts before the next
  checkpoint. The injected H4-A failure proves H4-B–H4-G are not started, and the teardown
  still runs fail-closed.
- **Resource gates:** starting (81,920 kB), pre-insertion (73,728 kB), runtime warning
  (65,536 kB), hard abort (49,152 kB) and post-teardown (49,152 kB) gates are enforced
  actively, not sampled. A violated gate prevents the next checkpoint. Memory pressure is
  monitored with Shmem, Slab, SUnreclaim, OOM/allocation-failure diagnostics, direct
  reclaim and allocation-stall deltas and socket counts; OOM or new diagnostics abort,
  sustained reclaim stalls abort, and unsupported counters are `NOT_APPLICABLE`.
- **Abort classification:** operations never attempted are `NOT_RUN`/`NOT_APPLICABLE`; a
  pre-staging abort records no module-removal failure and requires no staged harness, and
  the absence of residual state is independently verified.
- **Staging and evidence:** the 15.8 MB runtime tar and the 15.4 MB extracted duplicate
  are gone. The target's own EdgeOS 3.0.1 userspace (`/sbin/ip`, `/bin/ping6`,
  `/sbin/ip6tables`, BusyBox `df`/`cut`) is reused under sha256 verification and the run
  refuses on any mismatch; only the experiment's files are staged (5,240 kB allocated,
  5,376 kB planning estimate). The static bounded `timeout` is staged only because EdgeOS
  has none. Evidence is collected before staging removal and the post-teardown gate runs
  after it.
- **Preflight:** stale module, stale namespace and stale `/tmp/h4` are refused rather than
  silently cleaned.
- **No change** to the candidate, kernel module, mutation manifest, transport, firewall
  ownership model or production policy.

## 3. Approved mutation manifest

Unchanged: [`../../manifests/h4/mutations.json`](../../manifests/h4/mutations.json). Exact
firewall ownership, the single-peer trusted overlay and the namespace-confined Jayne
custody are as previously approved. The readable boundary is in
[`../phase-h4/security-boundary.md`](../phase-h4/security-boundary.md); the procedure is in
[`runbook.md`](runbook.md).

## 4. Resource requirements

| Phase | Requirement | Source |
|---|---|---|
| Starting | `MemAvailable` ≥ 81,920 kB (80 MiB); rootfs free ≥ 102,400 kB; `/tmp` free ≥ 65,536 kB; load < 6 | Owner-approved experimental guardrail |
| Pre-insertion | `MemAvailable` ≥ 73,728 kB (72 MiB); same storage and load | Same |
| Runtime warning | `MemAvailable` < 65,536 kB, rootfs < 122,880 kB, `/tmp` < 81,920 kB or load ≥ 4 → `WARN` only | Same |
| Runtime hard abort | `MemAvailable` < 49,152 kB (48 MiB), with the storage/load floors | Same |
| Pre-staging headroom | max(81,920 starting minimum, 49,152 + staging 5,376 + delta 10,304 + margin 2,048 = 66,880) = **81,920 kB** | `manifests/h4-r3/resource-policy.json` `staging_budget` |
| Pre-insertion headroom | max(73,728 pre-insertion minimum, 49,152 + measured staging 5,240 + delta + margin = 66,744) = **73,728 kB** | Same |
| Post-teardown | `MemAvailable` ≥ 49,152 kB, with the storage/load floors, after staging removal | Same |

These are owner-approved experimental guardrails, not production operating limits. The
original run and the previous pre-mutation abort are not reclassified. The failed run's
staging alone dropped `MemAvailable` to 84,376 kB and the runtime minimum was 74,072 kB;
the corrected package's planned peak is 5,376 kB. At the starting minimum the budget check
leaves 64,192 kB, still 15,040 kB above the 49,152 kB hard abort floor. The post-staging
`du -sk /tmp/h4` is checked against the budget before the single `insmod`. The storage
floors and load limit are unchanged.

## 5. Abort behaviour

Any mandatory FAIL, collector failure, missing output, OOM/allocation-failure diagnostic,
sustained reclaim stall or violated resource gate aborts before the next checkpoint; the
teardown still executes; operations never attempted are `NOT_RUN`/`NOT_APPLICABLE`;
retained protective boundaries are reported `RETAINED` and never removed by generic
cleanup, and residual state is independently verified. There is no automatic retry, no
forced module removal and no reboot in the procedure.

## 6. Remaining security limitations

- The overlay is a single-peer trusted segment; it is not authenticated.
- The two raw-injection cases and the Destination Options and Hop-by-Hop cases remain
  classified observations, not security PASS; the reference/physical difference is
  documented in [`boundary-observations.md`](boundary-observations.md).
- The stock-core validator residual remains unwaived.
- Off-device qualification cannot fully reproduce the ER-X userspace; the wrapper is
  qualified against the staged EdgeOS ping binary and re-verified physically by hash.

## 7. Required owner confirmations

The owner must confirm each item before `H4_PHYSICAL_AUTHORIZED=1` is set:

1. `owner_confirmed` — the bounded H4 execution is authorized on this exact commit.
2. `maintenance_window` — the agreed window is open.
3. `owner_present` — the owner is present for the run.
4. `local_power_access` — local power access is available.
5. `independent_wired_recovery` — wired recovery is available and tested.
6. `independent_observer` — an observer records the evidence.
7. `single_peer_overlay_confirmed` — the overlay has exactly one configured peer.
8. `recovery_package_verified` — the recovery package is verified.
9. `recovery_rehearsed` — must remain **false**; the recovery path is not rehearsed on
   production.

No physical retry, H5, merge, tag, release, persistent installation or production
deployment is part of this package.
