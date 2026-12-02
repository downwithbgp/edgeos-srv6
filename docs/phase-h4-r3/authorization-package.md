# H4-R3 — renewed owner authorization package

Status: **AUTHORIZED ATTEMPT ABORTED BEFORE MUTATION.** The owner renewed authorization and
all current confirmations were given; the single attempt aborted at the pre-staging
headroom gate (115,460 kB measured against 116,032 kB required) before any staging or
insertion. No qualification evidence was produced, no automatic retry follows, and the
original physical H4 verdict remains **FAIL** at H4-A. A further attempt requires renewed
owner authorization; see [`attempt-record.md`](attempt-record.md).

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
- **Resource gates:** starting, pre-mutation, runtime warning/abort and post-teardown gates
  are enforced actively, not sampled. A violated gate prevents the next checkpoint.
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
| Starting | `MemAvailable` ≥ 98,304 kB (96 MB); rootfs free ≥ 102,400 kB; `/tmp` free ≥ 65,536 kB; load < 6 | Approved H3 physical floors |
| Pre-mutation | Same as starting | `manifests/h4-r3/resource-policy.json` |
| Runtime abort | Same floors, evaluated before and after every checkpoint | Same |
| Runtime warning | `MemAvailable` < 131,072 kB, rootfs < 122,880 kB, `/tmp` < 81,920 kB or load ≥ 4 → `WARN` only | Explicit headroom, not a redefinition |
| Starting headroom | `MemAvailable` ≥ 116,032 kB = floor 98,304 + staging 5,376 + measured delta 10,304 + margin 2,048; checked before any staging | `manifests/h4-r3/resource-policy.json` `staging_budget` |
| Pre-insertion headroom | `MemAvailable` ≥ 110,656 kB = floor + delta + margin; checked immediately before `insmod` with the measured staging substituted | Same |
| Post-teardown | Same floors, after the experiment staging is removed | Same |

The failed run's staging alone dropped `MemAvailable` to 84,376 kB before mutation and the
runtime minimum was 74,072 kB. The corrected package's planned peak is 5,376 kB against a
117,364 kB measured baseline: 116,032 kB required before staging (1,332 kB headroom) and
110,656 kB required before insertion (1,468 kB headroom after the measured 5,240 kB
staging). The post-staging `du -sk /tmp/h4` is checked against the budget before the
single `insmod`. No threshold is lowered, and the failed run is not reclassified. A
threshold change, if wanted, requires a separate owner decision.

## 5. Abort behaviour

Any mandatory FAIL, collector failure, missing output or violated resource gate aborts
before the next checkpoint; the teardown still executes; retained protective boundaries are
reported `RETAINED` and never removed by generic cleanup. There is no automatic retry, no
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
