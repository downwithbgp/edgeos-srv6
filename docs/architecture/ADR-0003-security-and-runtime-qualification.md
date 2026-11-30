# ADR-0003 — SR-III security and runtime qualification decision

- Status: **Proposed — SR-III decision gate**
- Date: 2026-11-30
- Phase: SR-III
- Baseline: `a06f2a385590c11c42a2da83fb4727002e4b16c7`
- Decision owner: project maintainer

## 1. Context

SR-III was chartered to close the SR-II qualification gates and decide whether the
standalone Strategy-A architecture remains defensible. The phase added instrumented
x86-64 kernels, a five-node forwarding fixture and evidence audits. It did **not**
complete connected interoperability, netfilter runtime enforcement, MIPS Malta runtime
or FRR integration.

## 2. Evidence summary

| Gate | Status | Evidence / scope |
|---|---|---|
| G1 — reproducible build | **PASS (x86-64 SR-III; MIPS from SR-II)** | KASAN/debug/netfilter kernels and modules; module rebuilt from committed source; MIPS artifact unchanged from SR-II |
| G2 — vendor ABI compatibility | **PASS (MIPS build, SR-II)** | 25488f45… MIPS module, exact vendor vermagic, 41 imports |
| G3a — module data-plane backports | **PASS (module scope)** | SR-II ledger plus SR-III KASAN/debug runs |
| G3b — complete SRv6 security posture | **BLOCKED** | Stock `seg6.c` residual; no netfilter hooks; HMAC off |
| G4 — functional forwarding | **PASS (x86-64, tested actions)** | 70 PASS/0 FAIL/2 SKIP; End, End.X, End.T, End.DX6, End.DT6, multi-segment, negative cases. G4b PMTUD/fragmentation NOT TESTED. |
| G5 — connected modern interoperability | **BLOCKED** | No connected legacy/modern topology |
| G6 — table/namespace isolation | **NOT TESTED** | Suite exists; no SR-III execution |
| G7 — lifecycle/concurrency | **BLOCKED (tested subset PASS)** | 10/10 lifecycle; concurrency/fault-injection/netns-teardown/device-removal not run |
| G8 — netfilter/boundary | **BLOCKED** | Netfilter kernel built; no runtime traversal or enforcement measurement |
| G9 — FRR 10.7.1 | **BLOCKED** | No build, Zebra programming or SID lifecycle evidence |
| G10 — MIPS runtime | **BLOCKED** | No Malta kernel/module/runtime in SR-III; MT7621 physical blocked |
| G11 — stock networking regressions | **NOT TESTED** | No IPv4/VXLAN/ND/firewall/PMTUD regression run |
| G12 — residual security | **FAIL** | Stock-core residual and missing boundary enforcement |

CVE-2026-72400 (“seg6: validate SRH length before reading fixed fields”) begins at Linux
4.18 and is not applicable to the vendor 4.14.54 tree; its BPF trigger is absent. The
module shim carries the corresponding length check. This does not remove the stock-core
defense-in-depth residual or the netfilter gap.

## 3. Decision

**Strategy A remains defensible for continued research only.**

- It is not eligible for a separately authorized hardware-lab phase.
- It is not production-ready.
- Strategy B is not selected, but remains the fallback if the project requires a
  patched core or netfilter integration.
- Both strategies are not declared fully blocked: the standalone path retains a real,
  reproducible forwarding result and a reversible module boundary. The blocked gates
  are prerequisites for the next decision, not evidence that the architecture is
  unusable for research.

## 4. What must happen next

1. Build and run the connected legacy/modern topology (G5).
2. Measure and enforce netfilter boundaries, including the upstream corrective history
   (G8).
3. Build and run the Malta kernel/module/userspace suite; keep MT7621 separate (G10).
4. Build FRR 10.7.1 and qualify F1/F2 (G9).
5. Add concurrent route/teardown/device-removal and fault-injection cases (G7).
6. Run isolation and stock-networking regressions (G6/G11).
7. Resolve or explicitly accept the stock-core residual through a separately reviewed
   security decision; do not call it a waiver.

No hardware deployment is authorized by this ADR.
