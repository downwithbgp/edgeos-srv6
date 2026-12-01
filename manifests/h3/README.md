# H3 manifests

Status: **EXECUTED — H3 PASS for the isolated physical experiment.** Production readiness is
false; the stock-core residual remains unwaived; H4 was not started.

| File | Purpose |
|---|---|
| [`candidate.json`](candidate.json) | Exact candidate identity, EdgeOS compatibility, tool hashes, module dependencies, rehearsal and physical status |
| [`gates.json`](gates.json) | Per-gate status, physical decision and execution flags |
| [`physical.json`](physical.json) | Machine-readable physical execution result, checkpoint counts, resource/invariant/removal evidence and hashes |
| [`evidence/physical-h3.log`](evidence/physical-h3.log) | Publication-safe physical harness console (`H3_COMPLETE`, 151/0/0) |
| [`evidence/physical-observer.log`](evidence/physical-observer.log) | Independent production-connectivity observer log (zero DOWN intervals) |
| [`evidence/physical-environment.txt`](evidence/physical-environment.txt) | Exact physical environment, candidate and staged-tool identity |
| [`evidence/physical-packets/`](evidence/physical-packets/) | Selected decoded packet captures with `SHA256SUMS` and a README |
| [`evidence/malta-h3.log`](evidence/malta-h3.log) | Publication-safe Malta rehearsal console (main harness, abort drill, preserve drill, normal removal) |
| [`evidence/abort-drill.log`](evidence/abort-drill.log) | Extracted abort-drill section of the rehearsal console |
| [`evidence/preserve-drill.log`](evidence/preserve-drill.log) | Extracted preserve-mode drill section of the rehearsal console |

The physical checkpoints are `PASS`; the H3 decision gate is `PASS` for the isolated
experiment. The stock-core residual remains unwaived and no production-readiness or security
waiver is claimed.
