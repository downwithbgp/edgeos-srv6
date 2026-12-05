# ADR-0005: SR-III-C root-cause and single-device qualification decision

Status: accepted for the SR-III-C decision gate. No hardware level is
authorized by this ADR.

## Context

SR-III-C was authorized to replace the spare-hardware assumption, resolve the
G6 and G10 failures at root cause, complete the restricted firewall and module
lifecycle work, execute connected legacy/modern interop, trace FRR SID
programming, and compare Strategy A/B off-device. The production ER-X remains
the eventual physical target; no production mutation is authorized.

## Decision

- **G6 is PASS.** The route re-add failure was a harness ordering defect
  (outer route still on SID42) plus an unpinned source; the module dataplane is
  not at fault. Corrected suite 12/12, independent reproduction 13/13.
- **G10 is PASS.** `4294967168` is `-ENETUNREACH` from the 4.14 loopback route
  promotion, stored in `dst.error`; the MIPS value is -128, x86-64 4.14 is
  -101, and 6.8 no longer promotes. End.DT6 with `dev eth0` forwards; Malta
  dataplane and interop pass 11/11.
- **G5 is PASS** for the connected legacy/modern reference topology.
- **G7 is PASS** under KASAN and lockdep/RCU-debug/kmemleak; allocation-failure
  injection is NOT TESTED.
- **G8 is PASS for the restricted PREROUTING/interface/inner-FORWARD model.**
  SRH-presence negation is not expressible; SRH-less End.DT6 is accepted;
  Hop-by-Hop forms are dropped by the native stack before the SID. Outer
  INPUT/FORWARD are not a boundary.
- **G9 is BLOCKED** at the FRR management/northbound/staticd path; the zebra
  `static-sids` rejection is exact, while the empty staticd-side SID table is
  not fully root-caused (mgmtd absent, BE-client loop present). It is not a
  prerequisite for the isolated kernel module experiment.
- **Strategy B is NOT SELECTED.** The integrated off-device reference preserves
  the tested dataplane but does not correct the residual; vendor rebuild and
  consumer compatibility are NOT TESTED.
- **H2 is BLOCKED** pending H1, a verified backup/independent recovery package,
  the security decision, and separate maintenance authorization.
- The stock-core security residual remains **unwaived**. Production readiness
  is false. Hardware eligibility is evaluated separately from H6 production
  readiness.

## Consequences

Strategy A remains the reference implementation for a future isolated
hardware experiment. FRR integration requires a separate northbound/staticd
investigation. A hardware experiment may not be blocked on FRR or unrelated
higher-layer functionality, but it is blocked on unresolved kernel-safety and
security risks relevant to that experiment.
