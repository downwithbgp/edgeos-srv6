# H3 manifests

Status: **PREPARED — NOT AUTHORIZED — NOT EXECUTED.** The Malta rehearsal is **PASS** for
the harness and the 4.14.54 reference only. Physical H3 has not been performed and the H3
decision gate is **NOT REACHED**.

| File | Purpose |
|---|---|
| [`candidate.json`](candidate.json) | Exact candidate identity, EdgeOS compatibility, tool hashes, module dependencies and rehearsal record |
| [`gates.json`](gates.json) | Per-gate status, decision and physical-execution flags |
| [`evidence/malta-h3.log`](evidence/malta-h3.log) | Publication-safe Malta rehearsal console (main harness, abort drill, normal removal) |
| [`evidence/abort-drill.log`](evidence/abort-drill.log) | Extracted abort-drill section of the rehearsal console |
| [`evidence/preserve-drill.log`](evidence/preserve-drill.log) | Extracted preserve-mode drill section of the rehearsal console |

The physical checkpoint statuses are `NOT TESTED`. A successful Malta rehearsal, module
insertion or route installation alone does not establish H3 PASS. Physical PASS requires
actual forwarding, discriminating isolation results, normal teardown and preserved
production invariants.
