# Phase SR-III tasks

Legend: `[x]` evidence recorded; `[~]` partial/blocked; `[ ]` not started.

## A. Baseline

- [x] A1 Branch from exact SR-II HEAD and preserve evidence.
- [x] A2 Reproduce the 19/19 legacy suite and verify recorded hashes.
- [x] A3 Audit the harness for false-positive conditions.
- [x] A4 Create the requirements-to-tests matrix.

## B. Instrumentation

- [x] B1 Build the KASAN kernel and module.
- [x] B2 Build the lockdep/PROVE_RCU/DEBUG_ATOMIC_SLEEP/DEBUG_LIST/DEBUG_OBJECTS/
  REFCOUNT_FULL/kmemleak/failslab kernel and module.
- [x] B3 Build the netfilter/interop kernel and module.
- [~] B4 Add concurrency/fault-injection/device-removal lifecycle cases; registration
  conflict, partial-init rollback, unload-refusal and repeated load/unload pass.

## C. Functional forwarding

- [x] C1 SRv6 encap.
- [x] C2 End.
- [x] C3 End.X.
- [x] C4 End.T.
- [x] C5 End.DX6.
- [x] C6 End.DT6 with table routing.
- [x] C7 Multi-segment path with intermediate End and terminal service SID.
- [x] C8 SRH segments-left and DA transitions.
- [x] C9 Traffic class and hop-limit inheritance; hop-limit expiry.
- [x] C10 Negative: missing table route, missing next hop, invalid attributes.
- [x] C11 TCP and UDP terminal delivery.
- [~] C12 Flow-label inheritance (sender reservation not implemented).
- [~] C13 PMTUD, fragmentation and writable/headroom stress.
- [~] C14 Inline mode (SRH inserted, terminal delivery not qualified).

## D. Connected interoperability

- [ ] D1 Connected legacy/modern topology.
- [ ] D2 Bidirectional TCP/UDP and multi-segment service termination.
- [ ] D3 Route replacement/withdrawal/MTU/failure recovery.

## E. Netfilter

- [~] E1 Netfilter-capable kernel and module built.
- [ ] E2 Traversal counters and ip6tables/nftables boundary tests.
- [ ] E3 Locator filtering, unauthorized SID, inner-policy and fail-closed tests.

## F. MIPS

- [ ] F1 MIPS32r2 little-endian Malta kernel.
- [ ] F2 Malta module build and runtime.
- [ ] F3 Malta-versus-vendor ABI difference record.

## G. FRR

- [ ] G1 FRR 10.7.1 provenance/build.
- [ ] G2 Zebra F1 programming and forwarding.
- [ ] G3 SID lifecycle F2.
- [ ] G4 End.X OIF and unsupported-attribute handling.

## H. Isolation/regressions

- [ ] H1 Overlapping prefixes, empty tables, fallback prevention.
- [ ] H2 Identical SIDs across namespaces and teardown.
- [ ] H3 IPv4/IPv6/VXLAN/ND/firewall/PMTUD regressions.

## I. Security

- [x] I1 CVE-2026-72400 authoritative record and 4.14.54 applicability.
- [x] I2 Threat model and stock-core residual assessment.
- [x] I3 Strategy B minimum-change/ABI assessment.
- [ ] I4 Production security posture (netfilter and full backport chain unresolved).

## J. Review/deliverables

- [x] J1 Independent review.
- [x] J2 ADR-0003 decision gate and manifests.
