# H4-R3 — authorized physical attempt record (aborted before mutation)

Status: **ABORTED BEFORE MUTATION — resource headroom gate. No qualification evidence;
H4 remains FAIL at the original execution. No automatic retry.**

The owner renewed authorization for one bounded physical H4-A–H4-G attempt on published
HEAD `da2bdbf93da460527279bd9eeb4cba4f130fa71b` (execution commit
`d22705ab7b49af81550f9dac6c7be290e227d68a`). All owner-dependent confirmations were
given before mutation. The machine-readable record is
[`../../manifests/h4-r3/physical-attempt.json`](../../manifests/h4-r3/physical-attempt.json).

## 1. Preflight (read-only) — PASS

- Identity: EdgeOS 3.0.1 `ER-e50.v3.0.1.5862409`, kernel 4.14.54-UBNT, taint 4097.
- Module absent; no `h4*` namespaces on the ER-X or locally; `/tmp/h4` clean.
- Target utilities verified: `/sbin/ip`, `/bin/ping6`, `/sbin/ip6tables`, BusyBox
  `df`/`cut` all match the qualified firmware hashes.
- Candidate `25488f45…` (19,452 bytes), harness `10bb6659…`, wrapper `e0ad5c08…`.
- Starting floor gate PASS (`mem=115,268 kB`, rootfs 127,552 kB, `/tmp` 126,412 kB,
  load 1.75).

## 2. Execution — aborted before mutation

| Item | Value |
|---|---|
| Gate | `headroom pre-staging` |
| Measured `MemAvailable` | **115,460 kB** |
| Required starting headroom | **116,032 kB** = floor 98,304 + staging 5,376 + measured delta 10,304 + margin 2,048 |
| Shortfall | 572 kB |
| Staging | not started |
| Module insertion | not attempted |
| Checkpoints | none started |
| Result | `H4_PHYSICAL_RESULT pass=5 fail=6 other=0`, exit 1 |

The 96 MB runtime floor passed; the required **starting headroom** did not. The
controller aborted before any staging or insertion, exactly as designed. Read-only
samples around the attempt measured 114,940 kB (preflight), 117,172–118,108 kB (six
samples) and 115,460 kB at the gate, so the device was close to the boundary and the
gate failed closed.

## 3. Post-abort verification

- ER-X: module absent, 0 `h4*` namespaces, `/tmp/h4` absent, `MemAvailable` 118,128 kB,
  taint unchanged 4097.
- Jayne: 0 `h4*` namespaces, no experiment processes.
- Production observer: 34 samples, 0 router/internet outages.

## 4. Records finding

The pre-staging abort path records teardown `FAIL` for guest cleanup, module removal,
evidence collection and residual state because the staged harness is absent. Independent
verification shows no residual state; these are classification artifacts of the abort
path, not a safety defect. No code change was made in this phase; the finding is recorded
for the next authorized phase.

## 5. Decision

No physical mutation occurred and no qualification evidence was produced. The original
physical H4 **FAIL** record is unchanged. A further attempt requires renewed owner
authorization; there is no automatic retry. No H5, merge, tag, release, persistent
installation or production deployment follows from this record.
