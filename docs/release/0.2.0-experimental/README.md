# edgeos-srv6 0.2.0 experimental release preparation

Status: **EXPERIMENTAL RELEASE PREPARATION — NO TAG, RELEASE, PACKAGE
PUBLICATION OR MERGE.** This directory assesses readiness and prepares
documentation only. No artifact here is released or recommended for
production.

## 1. Readiness verdict

**CONDITIONALLY READY AS AN EXPERIMENTAL, RESEARCH-ONLY RELEASE OF THE
NATIVE STATIC SRv6 PRODUCT. NOT READY AS A PRODUCTION RELEASE, AND NOT
READY TO INCLUDE FRR SERVICE FORWARDING.**

The native static product is independently usable within its physical
qualification scope: the exact ER-X kernel module, the native
`service srv6` configuration, static End/End.X/End.DT6 SIDs, static
encapsulation routes, the owned boundary/limiter and the transactional
reconciler. Its physical evidence is H6-P2/H6-P3 on the exact 0.1.8
userspace and module; the 0.2.0 candidate is a versioned packaging of
that same native product with this documentation set.

The optional FRR integration is a **separate experimental layer**. It
is not part of the native package and is not required for the native
static product. Its dynamic locator routing is physically qualified on
the old baseline; its shared-runtime coexistence is qualified
off-device; its global-table dynamic service is only partially qualified
and its TCP/UDP forwarding and restart recovery failed physically. It
must not be represented as a qualified service product.

## 2. Product layers

| Layer | Contents | Release status |
|---|---|---|
| **Native static SRv6** | `edgeos-srv6-kmod` (exact `srv6_core.ko`) and `edgeos-srv6` (templates, `vyatta-srv6`, commit hook, docs) | **Experimental release candidate** within the H6-P3 scope; no FRR dependency |
| **Optional FRR integration** | Shared `edgeos-frr-runtime` 10.7.1, consumer pathspace (`h7`), BGP/FRR-managed classic SIDs, dynamic locator, global-table service experiments | **Experimental add-on, not a qualified product**; separately installed, not shipped in the native package |

The native package does not depend on FRR. The FRR integration does not
install a second FRR tree, `vtysh` or daemon copy. See
[`../../phase-h7/shared-frr-runtime.md`](../../phase-h7/shared-frr-runtime.md).

## 3. Release gate summary

| Gate | Status | Consequence for 0.2.0 |
|---|---|---|
| Exact hardware/firmware/kernel | PASS (H3/H6-P) | Only ER-X ER-e50, EdgeOS 3.0.1.5862409.250924.1407, kernel 4.14.54-UBNT |
| Native static forwarding | PASS (H6-P2/P3) | Can be released only as experimental within that scope |
| Native CLI/commit/withdrawal | PASS (H6-P2/P3) | Documented install/withdraw path |
| Boundary/limiter | PASS for the restricted model | Exposure control mandatory; SRH-negation gap remains |
| H5 performance | PARTIAL — measured and safety-limited | No throughput or saturation claim; low-rate only |
| Reboot persistence | NOT_TESTED | No startup save, no automatic module load |
| Stock-core security residual | UNWAIVED | No production security claim |
| Dynamic locator (FRR) | PASS physical, old baseline | Optional, experimental |
| Global-table dynamic service | PARTIAL 45/55 physical | Not qualified for forwarding; do not deploy |
| Per-VRF VPN service | BLOCKED on the legacy kernel | No VPNv6 service termination claim |
| Shared runtime coexistence and ownership | 11/11 coexistence and 26/26 ownership/lifecycle off-device | One runtime, separate pathspaces; physical simultaneous activation remains a gate |

## 4. Documents

- [`capability-matrix.md`](capability-matrix.md) — supported vs unqualified capabilities.
- [`installation.md`](installation.md) — native package installation and optional FRR prerequisites.
- [`configuration.md`](configuration.md) — native configuration examples and validation.
- [`limitations.md`](limitations.md) — explicit limitations and security residual.
- [`withdrawal.md`](withdrawal.md) — withdrawal and exact restoration procedure.
- [`recovery.md`](recovery.md) — transactional recovery, residue and external-state rules.

## 5. What is deliberately absent

- No release tag, GitHub release, Debian archive upload or PR merge.
- No prebuilt package committed to the repository.
- No reboot/startup persistence claim or automatic module load.
- No VRF, `End.DT46`, uSID, HMAC or EVPN claim.
- No global-table service forwarding claim.
- No security waiver for the stock core.
- No production-readiness claim.

The candidate package identities, when built, are recorded in
[`../../../manifests/release/0.2.0-experimental.json`](../../../manifests/release/0.2.0-experimental.json).
