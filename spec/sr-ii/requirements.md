# Phase SR-II requirements — hardened standalone SRv6 module and isolated runtime qualification

Status: implementation and isolated research only. Stop at the SR-II architecture decision gate.

## 1. Objective

Determine whether Strategy A (independent GPL-compatible SRv6 module on stock EdgeOS
3.0.1 / 4.14.54-UBNT) is defensible as a maintainable, secure, standards-based
implementation. Compilation or a single successful load is not sufficient evidence.

## 2. Baseline

Proceed from SR-I commit `074e63b`. Preserve the SR-I evidence and manifests. Work on a
dedicated branch. Record source revisions, toolchain, build inputs, artifact hashes,
licensing, attribution and patch provenance.

## 3. Module requirements

- Standard LWT registration; standard Linux SRv6 rtnetlink UAPI.
- `THIS_MODULE` ownership; transactional SEG6/SEG6LOCAL registration; full rollback.
- Explicit registration-conflict handling; dependency on the vendor IPv6 module.
- No modification of stock `ipv6.ko`; no symbol-address discovery/invocation; no forced
  loading or ABI bypass; no unsupported private-structure assumptions.
- Audit the `seg6_validate_srh` and `ip6_route_input` shims against the vendor
  implementation, later fixes and MIPS execution requirements.
- Prefer upstream-derived reviewable code over invented forwarding logic.

## 4. Security and correctness

Maintain a patch ledger with commit, component, issue, applicability, dependencies,
disposition, regression test and residual risk. Implement mandatory SR-I data-plane fixes
and reassess later upstream/stable fixes. Unsupported dependencies are recorded, not
silently omitted.

Evaluate SRH length/segment validation; exhausted `segments_left`; malformed/truncated
netlink attributes; writable/cloned skbs; checksums; headroom; dst-cache lifecycle;
decapsulation control-block state; fragmentation/extension headers; ref leaks/UAF; RCU/BH;
MIPS alignment/byte order. Unsupported behaviours fail closed where practical.

## 5. Stock-core residual

The stock `setsockopt(IPV6_RTHDR)` residual is not accepted as a production waiver.
Determine presence in the exact vendor code, reachable contexts/privilege, ingress
reachability, additional exposure from the module, compensating controls without core
changes, and whether Strategy B fully addresses it. Reproduce only in disposable guests.
Classify pre-existing stock risk, new extension risk and increased exposure separately.

## 6. Environments

- **A (legacy):** matching 4.14.54 semantics/config, unmodified stock-equivalent IPv6,
  standalone module, QEMU/KVM isolation, debug instrumentation where supported.
- **B (contemporary):** maintained modern Linux with native SRv6, independent reference.
Use KASAN/lockdep/kmemleak where supported. Document instrumented vs production-equivalent
vs EdgeOS differences. Do not treat x86-64 as MIPS qualification. Investigate MIPS32
little-endian QEMU; report generic MIPS separately from MT7621 hardware.

## 7. Functional, isolation and lifecycle qualification

Reproduce multi-node/netns topologies with negative stock controls. Test native IPv6
forwarding, encapsulation, legacy inline insertion, multi-segment, End, End.X, End.T,
End.DX6, table-based End.DT6 and only safely supported legacy behaviours. Validate both
directions against contemporary Linux. Verify packet contents, SID processing, hop limit,
traffic class/flow label, ICMPv6, PMTUD, MTU boundaries, ND, route withdrawal/replacement,
missing next hops and per-namespace tunnel source.

At least two service tables with overlapping prefixes and independent End.DT6 SIDs:
correct table selection, no main-table fallback, no cross-service forwarding, empty table,
unreachable destinations, deletion/replacement, source-dependent routing, identical SIDs
in different namespaces. Distinguish table isolation from VRF isolation.

Lifecycle: registration/teardown, repeated load, duplicate registration, partial-init
failure, unload with active routes, cached dst after withdrawal, concurrent forwarding and
route replacement, concurrent netlink, netns create/destroy under traffic, device removal,
FRR restart/reconciliation, RCU teardown, failed route cleanup. Refuse unsafe unload; never
force unload. Capture diagnostics, refcounts and resource use; run seeded stress with
explicit counts/durations.

## 8. Netfilter and FRR

Determine traversal for encapsulated/transit/decapsulated traffic; test firewall enforcement
on outer and inner packets; evaluate SRv6 netfilter-hook backport. If not safe, establish
compensating controls, gaps and unsuitable deployments. Prevent unsupported claims. Test
SID-locator boundary filtering and external invocation of internal SIDs.

FRR 10.7.1: F1 netlink compatibility, F2 SID lifecycle, F3 protocol interoperability where
feasible. Distinguish classic End.DT6, table-based uDT6, advertised behaviour and actual
compressed-SID semantics. Capture netlink/BGP evidence. Explicitly qualify/reject End.X OIF,
flavours, End.DT4/DT46, VRFTABLE, reduced encapsulation and uSID. Silently ignored accepted
behaviour is a compatibility defect. No EVPN/SRv6 claim without independent demonstration.

## 9. Regression

Confirm no adverse effect on ordinary IPv6 routing/forwarding/ND/fragmentation/PMTUD/
firewall, existing LWT consumers, IPv4, VXLAN and source-dependent routing. Do not modify
the existing `edgeos-vxlan` or `edgeos-ipv6-sadr` repositories.

## 10. Deliverables and gates

Deliver hardened module, reproducible build, patch ledger, shim review, stock-core residual
assessment, functional/negative/lifecycle/concurrency tests, QEMU harness, modern-Linux
fixtures, FRR matrix, netfilter/isolation report, machine-readable manifests and raw
evidence. Suggested docs under `docs/phase-sr-ii/`; ADR-0002 at the decision gate.

Report PASS/FAIL/BLOCKED/NOT TESTED for G1–G12 (build, ABI, backports, forwarding,
interoperability, isolation, lifecycle/concurrency, netfilter, FRR, MIPS, regression,
residual security). A blocked test is not a pass; source inference is not runtime evidence.
ADR-0002 must choose A, B or Stop.

## 11. Hard constraints

Off-device on Jayne; no production-router access; no physical-router module load/unload;
no firmware/boot changes; no other-project modifications; no publication/remote/release/tag;
no unsafe symbol hacks/ABI bypass; no security waiver; no unsupported standards or
production-readiness claims. Commit locally in logically separated commits. Stop at the
SR-II decision gate and report HEAD, worktree, artifacts, outcomes, defects and next phase.
