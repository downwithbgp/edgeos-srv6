# Phase SR-III requirements

Status: gate-closing phase, off-device only. No production or hardware authorization.

## 1. Baseline

SR-III starts at `a06f2a385590c11c42a2da83fb4727002e4b16c7` on
`sr-ii/hardened-standalone-module`. The SR-II evidence is preserved and must not be
rewritten. The phase branch is `sr-iii/gate-closure`.

## 2. Required work

| ID | Requirement | Verification |
|---|---|---|
| R1 | Reproduce SR-II build/runtime and audit evidence/harness | `docs/phase-sr-iii/baseline-audit.md` |
| R2 | Build instrumented legacy kernels (KASAN; lockdep/PROVE_RCU/DEBUG_ATOMIC_SLEEP/DEBUG_LIST/DEBUG_OBJECTS/REFCOUNT_FULL/kmemleak/slab/fault injection) | `manifests/sr-iii/artifacts.json`, `kernel-*-build.log` |
| R3 | Run lifecycle, registration-conflict, unload-refusal and repeated-load tests under instrumentation | `lifecycle.sh`, KASAN/debug logs |
| R4 | Prove packet forwarding for End, End.X, End.T, End.DX6, End.DT6, multi-segment and negative cases | `functional.sh`, KASAN/debug logs |
| R5 | Build a connected legacy/modern interoperability harness | `interop` documents; currently blocked |
| R6 | Trace and measure SRv6 netfilter/boundary behavior | netfilter report; currently blocked |
| R7 | Build and run generic MIPS32r2 Malta kernel/module | MIPS report; currently blocked |
| R8 | Build FRR 10.7.1 and qualify F1/F2 | FRR report; currently blocked |
| R9 | Run isolation and stock-networking regressions | isolation/regression suites; currently not executed |
| R10 | Produce threat model, CVE/backport ledger and Strategy B assessment | security documents |
| R11 | Independent review of the candidate and evidence | review record |
| R12 | ADR-0003 decision at the original gate semantics | ADR-0003 |

## 3. Hard constraints

- Off-device only; no production-router access, firmware/boot changes, physical module
  loading/unloading or ABI bypass.
- No changes to `edgeos-vxlan` or `edgeos-ipv6-sadr`.
- No remote publication/tags/releases.
- No security waiver; no standards-compliance or production-readiness claim.
- Installation-only tests, disconnected reference tests and build-only MIPS results must
  not be reported as forwarding, interoperability or runtime qualification.
