# SR-IV manifests

| File | Purpose |
|---|---|
| `candidate.json` | Frozen H2 candidate: source commit, module hash, ABI, ELF, imports, init/exit and evidence hashes |
| `gates.json` | SR-IV decision gate: publication, baseline, recovery, candidate, security scope, FRR, anchor, firewall and H2 status |
| `traceability.csv` | R1-R17 requirement-to-gate-to-evidence mapping |
| `evidence/lifecycle-kasan.log` | Fresh KASAN lifecycle rerun (18/18) |
| `evidence/lifecycle-debug.log` | Fresh debug lifecycle rerun (18/18, kmemleak clean) |
| `evidence/fault-injection-debug.log` | Unsuccessful allocation-failure injection attempt (NOT TESTED) |

Production data, configuration backups, firmware images and recovery instructions are
stored privately outside Git. The public manifests contain no production addresses,
credentials or topology.
