# Changelog

No releases, tags or binary distributions exist. This file records research phases and
qualification changes only.

## Unreleased — H3

- Prepare the isolated four-namespace veth harness for physical MT7621 SRv6 forwarding
  qualification; no physical execution.
- Record the exact EdgeOS `ip` compatibility: iproute2 `ss171113`, primary veth grammar,
  netns, seg6/seg6local/End/End.X/End.DT6 and tunsrc.
- Rehearse H3-A to H3-E, the abort drill and the preserve-mode drill on the Malta 4.14.54
  reference: 146 pass, 0 fail, 6 reference-guest storage skips; clean teardown and normal
  removal. The preserve drill leaves namespaces/SID/logs in place, copies evidence, cleans
  up and verifies reference drain.
- Record the off-device preflight PASS and the router/owner-gated checks as **BLOCKED /
  AWAITING_OWNER_ACTION**; physical H3 remains **NOT TESTED** and the decision gate
  **NOT REACHED**.
- Add the physical P0/P1 runbook, read-only invariant capture/comparison, candidate and
  gate manifests. Every physical checkpoint is **NOT TESTED**; the decision gate is
  **NOT REACHED**; physical execution is **NOT AUTHORIZED**.

## Unreleased — SR-IV

- Establish the official repository structure, publication audit, licensing/provenance
  records, CI separation and publish the audited branches.
- Capture a read-only production baseline and a private recovery package; recovery
  readiness remains **PARTIAL** (live Ubiquiti documentation blocked, independent local
  recovery not verified, no rehearsal).
- Freeze the exact H2 candidate and refresh lifecycle evidence (18/18 KASAN, 18/18 debug);
  allocation-failure injection **NOT TESTED**.
- Record the insertion-only security scope and bounded H2 runbook; H2 remains
  unauthorized and blocked.
- Root-cause the missing FRR `mgmtd` process (shipped; the SR-III-C probe started only
  zebra/staticd); the FRR management runtime and SID programming remain **BLOCKED**.
- Record the SID anchor matrix (dummy available but unqualified) and that the
  restricted-firewall gap tests were **NOT EXECUTED**.
- Strategy B remains not selected and unqualified.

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
