# H4-R3 — assertion accounting for the authorized physical run

Status: **RECONCILED. The previous execution records are unchanged.** The reported
**167 PASS** is the sum of **136 enumerated H4-A through H4-G checkpoint assertions** and
**31 lifecycle assertions** recorded by the controller outside the checkpoint bodies. The
3 teardown FAIL records and 4 classified H4-G observations are additional records, not
part of the 167.

Machine-readable record:
[`../../manifests/h4-r3/assertion-accounting.json`](../../manifests/h4-r3/assertion-accounting.json).
The source record is [`physical-run.json`](../../manifests/h4-r3/physical-run.json); the
private evidence is `~/edgeos-srv6-private/h4/run/physical.json` (174 records).

## 1. The 167 = 136 + 31 reconciliation

| Group | Records | PASS | FAIL | Classified |
|---|---|---|---|---|
| H4-A | 21 | 21 | 0 | 0 |
| H4-B | 11 | 11 | 0 | 0 |
| H4-C | 11 | 11 | 0 | 0 |
| H4-D | 9 | 9 | 0 | 0 |
| H4-E | 31 | 31 | 0 | 0 |
| H4-F | 19 | 19 | 0 | 0 |
| H4-G | 38 | 34 | 0 | 3 `OBSERVED` + 1 `NOT_QUALIFIED` |
| **Checkpoint subtotal** | **140** | **136** | **0** | **4** |
| Lifecycle / teardown outside checkpoints | 34 | 31 | 3 | 0 |
| **Total** | **174** | **167** | **3** | **4** |

The 136 checkpoint PASS are the enumerated mandatory assertions. The 31 lifecycle PASS
are controller assertions that are not part of H4-A through H4-G; they are itemized in
the manifest. The three FAIL records are the guest cleanup, module removal and the
summary teardown record. The four classified records are the preserved G observations.

## 2. The 31 lifecycle assertions

| Category | Count | Records |
|---|---|---|
| Resource gate | 4 | starting health, starting, pre-mutation health, pre-mutation |
| Headroom gate | 2 | pre-staging, pre-insertion |
| Staging verification | 1 | target utilities verified |
| Evidence capture | 2 | ER-X invariants pre, evidence collection |
| Staging removal | 1 | staging removed |
| Host teardown | 9 | SID/service routes, SIDs not invocable, remaining forwarding state, settings restored, interfaces removed, macvlan promiscuity restored (teardown assertion), boundary set verified, boundary removed, no forwarding exposure |
| Production invariants | 10 | forwarding, accept_ra, default routes, hostfwd, firewall6, VXLAN identity/address/promiscuity |
| Final state checks | 2 | experiment namespaces, macvlan promiscuity restored (cleanup verification) |

The two `teardown host macvlan parent promiscuity restored` records are distinct: one is
the `teardown_host` assertion and one is the `cleanup_host(verify=True)` verification.
Both are retained in the count.

The `teardown staging removed` record was a PASS in the failed run because the controller
removed `/tmp/h4` even after the cleanup command failed. That is the lifecycle defect
corrected in this phase: the corrected controller removes the staging only after guest
and host teardown and residual verification succeed, and records `RETAINED` instead when
they do not.

## 3. Staging allocation versus total Shmem

Two different measurements were previously conflated:

- **Allocated staging size** — the `du -sk /tmp/h4` output line. The reduced package
  budget is **5,240 kB allocated** (planning estimate 5,376 kB, tolerance 512 kB).
- **Total Shmem change** — the change in `Shmem` across the staging step. The authorized
  run recorded an approximately **5,444 kB** rise (5,036 → 10,480 kB in the recorded
  sample; a few kB variation exists between samples). This is a memory-attribution
  observation, not the allocated package size.

The old controller piped `du` through `awk '{print $1}'`, so the result was a bare
number, and the old parser matched a digit in the echoed pty buffer and reported
**5 kB**. The corrected controller:

- runs `du -sk /tmp/h4` without filtering the output line; and
- parses only a complete `^<n>\\s+/tmp/h4$` line after CRLF handling.

The parser is pinned by realistic echoed-terminal fixtures, including a CRLF session,
the echoed `du` command, a bare `awk` output (correctly refused as absent), and a
`Shmem:` line (correctly refused as absent). The controller logs the allocated size and
the Shmem delta as separate lines and stores both in the run summary.

## 4. Preservation

- The original physical H4 FAIL record
  [`../../manifests/h4/physical.json`](../../manifests/h4/physical.json) is unchanged.
- The authorized R3 run record [`physical-run.json`](../../manifests/h4-r3/physical-run.json)
  and the private evidence are unchanged.
- This reconciliation adds a new record; it does not reclassify the run as a compliant
  H4 PASS. The verdict remains: all mandatory checkpoint assertions passed, the in-run
  teardown did not, and the qualified manual cleanup is not part of that execution.
