# SR-III-C tasks

Baseline `5eb1367b28a3397251ed8604a3f1c625aaaa4627`; branch
`sr-iii-c/root-cause-and-qualification`. The authorization is the SR-III-C
phase text; this file records the executed order and status.

| # | Task | Status | Commit/evidence |
|---|---|---|---|
| 1 | G6 route-recovery root cause and rerun | PASS | 44b57ec; isolation 12/12, repro 13/13 |
| 2 | G10 errno diagnosis and MIPS forwarding | PASS | 2f36c93; Malta 11/11 |
| 3 | G8 SRH-less/extension/untrusted boundary | PASS (restricted model; constraints recorded) | 8e2d07e; 15/4/1 |
| 4 | G5 connected legacy/modern interoperability | PASS | 2f36c93; both directions, TCP/UDP, End.X, PMTUD |
| 5 | G7 expanded lifecycle | PASS (allocation injection NOT TESTED) | 442eb3a; 18/18 KASAN, 18/18 lockdep/kmemleak |
| 6 | G9 FRR northbound/SID programming | BLOCKED | b163fc7; BE-client/interface-state path |
| 7 | Strategy B comparative evidence | NOT SELECTED | 98c24c9; integrated reference, no vendor rebuild |
| 8 | Single-device H0-H6 plan | BLOCKED at H2 | 98c24c9; recovery package/security decision outstanding |
| 9 | Decision gate | complete | manifests/sr-iii-c; ADR-0005 |

Hard constraints observed: no production-router access, no physical module
load/unload, no firmware/bootloader change, no persistent configuration, no
forced module loading/removal, no symbol/ABI bypass, no security waiver, no
other project repository modification, no publication/tag/release. H2 was not
executed.
