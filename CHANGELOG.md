# Changelog

No releases, tags or binary distributions exist. This file records research phases and
qualification changes only.

## Unreleased — SR-IV

- Establish the official repository structure, publication audit, licensing/provenance
  records and CI separation.
- Read-only production baseline and private recovery package (not published).
- Freeze the exact H2 candidate and refresh lifecycle/fault-injection evidence.
- Insertion-only security scope and bounded H2 runbook; H2 remains unauthorized.
- FRR 10.7.1 management runtime, SID anchor matrix, SID programming and restricted
  firewall gap closure.
- Strategy B disposition remains not selected.

## SR-III-C — 2026-11-30

- Root-cause G6 route recovery as a harness ordering/source-pinning defect; corrected
  isolation 12/12 and independent reproduction 13/13.
- Root-cause G10 `-ENETUNREACH` as the 4.14 loopback route promotion stored in
  `dst.error`; End.DT6 with `dev eth0` forwards, Malta 11/11.
- Complete connected legacy/modern interop (G5) and expand lifecycle coverage under
  KASAN and lockdep/RCU-debug/kmemleak (G7 18/18 each; allocation-failure injection not
  tested).
- Measure the restricted firewall boundary (G8): locator/interface/inner-FORWARD model
  effective; SRH-presence negation not expressible; HBH native drop; SRH-less locator
  drop not separately measured.
- Trace FRR 10.7.1 SID programming (G9 BLOCKED): staticd-side model, empty SID table,
  missing `mgmtd`, unresolved management/northbound path.
- Compare Strategy B and define the H0-H6 single-device plan; H2 BLOCKED; ADR-0005.

## SR-III-B — 2026-11-30

- Build the exact vendor ABI artifact and instrumented kernels; execute gate-closure
  candidates. Main gates remain blocked; ADR-0004.

## SR-III — 2026-11-30

- Build instrumented legacy kernels, expand lifecycle/netfilter/functional evidence and
  close the gate with open security and FRR items; ADR-0003.

## SR-II — 2026-11-30

- Add the hardened standalone module, legacy/modern runtime harness and initial
  qualification evidence; 19/19 legacy suite; ADR-0002.

## SR-I — 2026-11-30

- Source-level feasibility, vendor ABI/provenance audit, symbol analysis and Strategy A/B/C
  evaluation; ADR-0001.
