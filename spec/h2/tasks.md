# H2 tasks

Baseline `e8a34e2d61b0ff3da743260bdf6676924fc9d32b`; branch `sr-iv-b/h2-readiness`.

| # | Task | Status | Evidence |
|---|---|---|---|
| H2-1 | Verify router access, exact target/firmware, candidate, recovery package, observer and no concurrent work | **PASS** | `docs/phase-h2/results.md` |
| H2-2 | Capture fresh production invariant baseline and resource thresholds | **PASS** — config `92aaf640…`; RPDB 3/7; 79 modules; no seg6 routes; resources pass | `docs/phase-h2/results.md` |
| H2-3 | Stage the exact module in RAM and perform one insertion; verify registration, refcount and no side effects | **PASS** — insmod rc 0; live refcount 0; no seg6 routes; no side effects | `docs/phase-h2/results.md` |
| H2-4 | Observe for at least 300 seconds with independent connectivity observation | **PASS** — refcount 0, no seg6, BGP 2/1, stable memory/load, no kernel errors; observer intact | `docs/phase-h2/results.md` |
| H2-5 | Perform one normal removal; verify post-removal invariants and connectivity | **PASS** — rmmod rc 0; post-baseline invariants match; dynamic-only differences | `docs/phase-h2/results.md` |
| H2-6 | Preserve private evidence, clean temporary files, commit publication-safe evidence, update PR #1 and classify H2 | **PASS** — staging removed, no persistence, `manifests/h2/` committed | `manifests/h2/h2.json` |

Classification: **PASS**. No H3 work was performed.
