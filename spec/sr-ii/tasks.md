# Phase SR-II tasks

Legend: `[x]` done with evidence, `[~]` blocked/partial, `[ ]` not tested.

## A. Baseline and setup

- [x] A1 Verify SR-I baseline and create dedicated branch.
- [x] A2 Preserve SR-I evidence and manifests.
- [x] A3 Record toolchain, kernel config, module and artifact hashes.

## B. Module implementation

- [x] B1 Standalone GPL module with standard LWT registration.
- [x] B2 Transactional init/exit and rollback on partial init.
- [x] B3 Duplicate registration/refcount behavior in legacy guest.
- [x] B4 Review `seg6_validate_srh` and `ip6_route_input` shims.
- [x] B5 Build for vendor MIPS ABI and x86-64 reference.
- [x] B6 No stock `ipv6.ko` modification, symbol-address hacks or forced load.

## C. Security backports

- [x] C1 Implement mandatory data-plane backports in module copies.
- [x] C2 Record per-commit disposition and residual risk.
- [x] C3 Reassess later stable/upstream fixes (SR-I inventory plus SR-II review).
- [~] C4 Stock-core residual assessment: source analysis complete; no runtime
  reproduction of the setsockopt validator defect.
- [~] C5 HMAC/netfilter/VRF: documented out of scope/blocked, not carried.

## D. Runtime environments

- [x] D1 Environment A: 4.14.54 x86-64 QEMU/KVM guest with stock-equivalent IPv6.
- [x] D2 Static UDP and SRH capture fixtures.
- [x] D3 Environment B: modern native SRv6 reference smoke test.
- [~] D4 Connected legacy<->modern interoperability: blocked.
- [~] D5 KASAN/lockdep/kmemleak instrumented build: not tested.
- [~] D6 MIPS32 QEMU: blocked (no MT7621 model); MIPS build only.

## E. Functional qualification

- [x] E1 Negative stock controls for seg6/seg6local.
- [x] E2 Native IPv6 forwarding control.
- [x] E3 Encapsulation + End.DT6 UDP delivery + SRH capture.
- [x] E4 Table isolation with overlapping prefixes.
- [x] E5 Installation-only smoke for End, End.X, End.T, End.DX6, End.DX4.
- [~] E6 End/End.X/End.T/End.DX6 forwarding semantics: not tested.
- [~] E7 End.DX2, End.B6, multi-segment, PMTUD, hop limit, traffic class, ICMPv6:
  not tested.
- [~] E8 Namespace isolation with identical SIDs: not tested.

## F. Lifecycle/concurrency

- [x] F1 Normal load/unload; duplicate registration; unload with active routes.
- [x] F2 Repeated load/unload; route-replacement smoke stress.
- [~] F3 Partial-init failure, netns teardown under traffic, device removal, FRR
  restart, RCU/deferred-callback tracing: not tested.

## G. Netfilter and FRR

- [~] G1 SRv6 netfilter traversal/firewall enforcement: blocked.
- [~] G2 FRR 10.7.1 F1/F2/F3: source matrix only; runtime blocked.
- [x] G3 Document End.X OIF drop and DT4/DT46/VRF rejection.

## H. Regression

- [x] H1 Native IPv6 forwarding/UDP with module present.
- [~] H2 IPv4/VXLAN/firewall/ND/fragmentation/PMTUD regression suite: not tested.

## I. Deliverables and decision

- [x] I1 Implementation report.
- [x] I2 Backport ledger and shim review.
- [x] I3 Runtime qualification and lifecycle records.
- [x] I4 Netfilter/isolation and FRR records.
- [x] I5 Architecture-specific validation record.
- [x] I6 Machine-readable artifacts/gates/backports manifests.
- [x] I7 ADR-0002 decision.
- [ ] I8 Commit final SR-II output locally.

## J. Next phase

- [ ] J1 Stock-core security decision (accept with threat model or move to B).
- [ ] J2 Netfilter backport or compensating-control qualification.
- [ ] J3 Instrumented lifecycle/concurrency suite.
- [ ] J4 Connected legacy/modern interop and FRR F1/F2.
- [ ] J5 Generic MIPS Malta runtime; MT7621 hardware only with authorization.
