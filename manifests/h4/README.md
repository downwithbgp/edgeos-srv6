# H4 manifests

Status: **PREPARED — OFF-DEVICE ONLY. REHEARSAL BLOCKED. PHYSICAL EXECUTION NOT
AUTHORIZED. THE AUTHORIZATION GATE IS NOT REQUESTED.**

| File | Purpose |
|---|---|
| [`candidate.json`](candidate.json) | Exact candidate identity, transport/topology decision, rehearsal status, authorization flags |
| [`gates.json`](gates.json) | Per-gate status; `H4_REHEARSAL` is `BLOCKED`; `H4_OWNER_GATE` is `NOT REQUESTED` |
| [`rehearsal.json`](rehearsal.json) | Rehearsal build identities, exact-artifact Malta rejection, fallback, counts, evidence hashes, blocked cases and next actions |
| [`evidence/rehearsal.log`](evidence/rehearsal.log) | Full off-device rehearsal console (`H4_REHEARSAL_RESULT pass=37 fail=27`) |
| [`evidence/exact-artifact-probe.log`](evidence/exact-artifact-probe.log) | Exact vendor artifact probe on the `-UBNT` Malta kernel; loader rejection (`relocation overflow`), not forced |

The candidate is unchanged at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`. The exact
artifact was probed on Malta and rejected by the loader; the H3-qualified Malta reference
module was used for the off-device rehearsal, exactly as H3 documented. Loading is never
forced.

The rehearsal is not a PASS. The H4 external-ingress End.DT6/inner dataplane and the
authorized-SID positive controls remain blocked. Do not request or perform physical H4
execution until the rehearsal passes and is re-reviewed.
