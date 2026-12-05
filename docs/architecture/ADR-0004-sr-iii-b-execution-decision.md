# ADR-0004 — SR-III-B execution decision

- Status: **Proposed — SR-III-B decision gate**
- Date: 2026-11-30
- Phase: SR-III-B
- Baseline: `978464ab0034f4994c247a858ce7e419096ddfc5`
- Decision owner: project maintainer

## 1. Context

SR-III-B was authorized to execute the previously unexecuted qualification work and to
compare Strategy A (standalone module) with Strategy B (replacement `ipv6.ko`). This ADR
records the actual execution result, including failures and unexecuted gates.

## 2. Evidence

| Gate | Result | Actual evidence |
|---|---|---|
| G1 — exact-candidate builds | **PASS** | Fresh MIPS module `25488f45…` (identical to SR-II), x86 legacy/KASAN/debug/netfilter modules built; hashes in `docs/phase-sr-iii-b/baseline.md` |
| G2 — vendor ABI | **PASS** | vendor tree `303d9c0f…`; fresh module exact vermagic and 41 imports |
| G3a — module dataplane backports | **PASS** | module copies; SR-II/III tests |
| G3b — complete security posture | **FAIL / BLOCKED** | stock `seg6.c` residual; no SRv6 netfilter hooks in core |
| G5 — connected interoperability | **NOT TESTED** | no connected topology executed |
| G6 — isolation | **FAIL** | 7 PASS / 2 FAIL; route re-add did not restore delivery; nonmatching inner source delivered |
| G7 — lifecycle/concurrency | **NOT TESTED** | expanded concurrency/fault-injection suite not executed |
| G8 — netfilter/boundary | **PASS (restricted PREROUTING model)** | 9 PASS / 0 FAIL; outer packets visible at PREROUTING; PREROUTING DROP and locator filter work; inner FORWARD policy works; SRH-less case NOT TESTED; outer FORWARD counter is vacuous |
| G9 — FRR 10.7.1 | **BLOCKED** | exact package and config start zebra/staticd; locator Up; SID table empty; zebra northbound errors |
| G10 — MIPS runtime | **BLOCKED** | Malta boots, IPv4/IPv6 configured, module loads, End.X route accepted; End.DT6 route shown unreachable/error; no forwarding |
| G11 — stock regressions | **PASS (tested subset)** | 3 PASS / 2 SKIP; VXLAN and full firewall regression remain NOT TESTED subgates |
| G12 — residual security | **FAIL** | stock-core residual and unproven SRH-less boundary model |

## 3. Decision

**C. Neither implementation is currently defensible for a hardware-lab phase.**

- Strategy A remains a valuable research prototype: it builds for the vendor ABI, boots
  on generic MIPS32r2 Malta, loads, and its netfilter boundary can be constrained at
  PREROUTING for the tested case. But isolation has actual failures, the End.DT6 Malta
  route is not correctly installed, and the exact FRR daemon path cannot program a SID.
- Strategy B was not prototyped or tested in this phase, so it cannot be selected. A
  replacement `ipv6.ko` remains the fallback if the core residual must be fixed.
- The desired all-PASS SR-III-B outcome was not achieved. Do not proceed to SR-IV or
  hardware deployment.

## 4. Required next work

1. Root-cause G6: distinguish stale destination/neighbour state from module failure for
   route re-add; make the source-dependent negative test use an explicit source.
2. Root-cause the Malta End.DT6 `unreachable ... error` and complete forwarding tests.
3. Root-cause FRR zebra northbound/interface errors and SID programming; F1/F2 require
   actual netlink programming and packet forwarding.
4. Build the connected legacy/modern topology (G5) and Strategy B prototype (G3b/G12).
5. Complete concurrency, namespace-teardown, device-removal and fault-injection tests.
6. Test SRH-less local-SID policy at PREROUTING and nftables/ip6tables parity.

No production security waiver, hardware authorization or standards-compliance claim is
made by this ADR.
