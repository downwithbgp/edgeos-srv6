# ADR-0002 — SR-II runtime strategy decision

- Status: **Proposed — SR-II architecture decision gate**
- Date: 2026-11-30
- Phase: SR-II
- Supersedes: none; builds on ADR-0001
- Decision owner: project maintainer

## 1. Context

Strategy A was provisionally approved in SR-I. SR-II implemented a hardened standalone
module, built it for the vendor MIPS ABI and an x86-64 4.14.54 reference kernel, and ran an
isolated QEMU/KVM qualification suite. The module does not modify `ipv6.ko`; it carries
renamed local shims for the two non-exported functions and a set of upstream security
backports.

## 2. Evidence summary

| Gate | Status | Evidence / scope |
|---|---|---|
| G1 — reproducible module build | **PASS** | `src/sr6/` + `scripts/sr-ii/build-module.sh`; MIPS GCC 6.3.0 and x86-64 builds; committed module source |
| G2 — exported-symbol / ABI compatibility | **PASS (MIPS build)** | 41 MIPS imports, all present in vendor `Module.symvers`; 40 x86 imports resolved; exact MIPS vermagic; no modpost warnings |
| G3a — mandatory data-plane backports | **PASS (module scope)** | validator/RFC 8754, segments-left, writable-data, decap control block, exact nexthop length, checksum, skb leak, BH, dst caches/loop guards, DX4 IHL; see ledger |
| G3b — complete SRv6 security posture | **FAIL / BLOCKED** | stock `seg6.c` core (setsockopt validator, `SEG6_ATTR_DST`, init/exit) remains unpatched under A; HMAC/netfilter/VRF not carried |
| G4 — basic runtime forwarding | **PASS (End.DT6)** | 19/19 legacy suite; native IPv6 control, End.DT6 UDP delivery, SRH capture, route lookup |
| G5 — modern Linux interoperability | **BLOCKED** | modern native reference PASS (2/2), but no connected legacy<->modern peer |
| G6 — routing-table / namespace isolation | **NOT TESTED (table subset PASS)** | table 200 `unreachable` did not fall back to table 100; identical SIDs in distinct netns not tested |
| G7 — lifecycle / concurrency | **NOT TESTED (tested subset PASS)** | duplicate registration, refcount refusal, cleanup unload, repeated load, route-replacement smoke; no KASAN/lockdep/partial-init/netns-teardown |
| G8 — netfilter / boundary enforcement | **BLOCKED** | no SRv6 netfilter hooks in 4.14.54; module adds none; no firewall runtime fixture |
| G9 — FRR dataplane compatibility | **BLOCKED** | no x86 FRR 10.7.1 runtime; source matrix records End.X OIF ignored, uDT6 candidate, DT4/DT46/VRF unsupported |
| G10 — MIPS-specific qualification | **BLOCKED (runtime) / PASS (build)** | vendor ABI build succeeds; no MT7621 QEMU model and no hardware |
| G11 — stock networking regression | **NOT TESTED (native control PASS)** | native IPv6 forwarding control; UDP path; no VXLAN/IPv4/firewall regression suite |
| G12 — residual security assessment | **FAIL** | stock-core residual unresolved; no KASAN/lockdep; no production security waiver |

## 3. Decision

**Continue Strategy A as a research/qualification candidate. Do not declare it
production-ready.**

Strategy A has demonstrated real value: it builds for the target ABI, installs SRv6
lwtunnel operations without touching `ipv6.ko`, forwards an End.DT6 flow with a verified
SRH, isolates service routing tables, and refuses unsafe unload. It also has material
unresolved gates: the stock core residual, netfilter enforcement, MIPS runtime, modern
interoperability and FRR.

**Fallback:** Strategy B remains mandatory if the threat model requires fixing the stock
`seg6.c` core or if the module boundary prevents a required fix. Strategy C remains the
only path to VRF/End.DT46 and is deferred.

## 4. What must happen before production consideration

1. Resolve the stock `setsockopt(IPV6_RTHDR)` residual: either accept it explicitly with a
   documented threat model, or move to Strategy B (rebuild `ipv6.ko` with the core fixes).
2. Decide and test the netfilter model: backport the SRv6 hook series or establish
   compensating controls with a documented enforcement gap.
3. Run a MIPS Malta (generic) runtime and, separately, authorized MT7621 hardware
   qualification.
4. Build an instrumented (KASAN/lockdep/kmemleak) kernel and run malformed-SRH,
   cloned-skb, netns-teardown, device-removal and partial-init tests.
5. Establish a connected legacy<->modern peer and run bidirectional packet fixtures.
6. Build/attach FRR 10.7.1 and qualify F1/F2; explicitly reject F3/EVPN claims until
   independent evidence exists.
7. Complete the regression suite (IPv4, ordinary IPv6, VXLAN, firewall, LWT consumers).

## 5. Consequences

- **Positive:** A remains a reversible, non-invasive research path; the module source and
  test harness are now concrete and reproducible; the data-plane backports are recorded.
- **Negative:** A cannot fix the stock core; the netfilter gap is unresolved; no MIPS
  runtime or FRR qualification exists.
- **Neutral:** The x86 guest is a semantic reference, not EdgeOS.

## 6. Next phase

**SR-III — gate-closing qualification**, in priority order:

1. Stock-core security decision (accept with threat model or move to B).
2. Netfilter traversal/backport and compensating-control tests.
3. Instrumented lifecycle/concurrency suite.
4. Connected legacy/modern interoperability fixture.
5. FRR 10.7.1 F1/F2.
6. Generic MIPS Malta runtime; keep MT7621 hardware separate and explicitly authorized.

No hardware deployment is authorized by this ADR.
