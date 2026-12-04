# H7-D — BGP SRv6 service signaling investigation

Status: **BLOCKED on the frozen 4.14.54-UBNT kernel.** No fake VRF, manual
route substitution or dynamic service-SID claim is made.

## Question

Can FRR 10.7.1's BGP SRv6 service provisioning (RFC 9252 VPNv6 service SID
signaling) be supported with legacy table-based End.DT6 without Linux VRF
infrastructure?

## Evidence

- FRR 10.7.1 `bgpd` contains the BGP SRv6 L3-service/VPN SID implementation:
  `BGP_SRV6_L3SERVICE`, `BGP_SRV6_VPN`, `MTYPE_BGP_SRV6_L3SERVICE`,
  `ensure_vrf_tovpn_sid`, `delete_vrf_tovpn_sid`,
  `vpn_leak_zebra_vrf_sid_update` and the VPN-to-VRF leak paths.
- The same runtime's `staticd` uDT6 path uses the default VRF, `sr0` and the
  main table; the 4.14.54 UAPI has no `SEG6_LOCAL_FLAVORS`, so the NEXT_CSID
  flavor is silently ignored and classic End.DT6 is installed.
- The vendor kernel has no `NET_VRF`; End.DT4 and End.DT46 are absent; there is
  no VRF-table action. See
  [`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json)
  and [`../../docs/research/stock-capability-report.md`](../../docs/research/stock-capability-report.md).
- The FRR interop matrix records uDT4/uDT46 as unsupported and uDT6 as a
  candidate requiring a table/VRF context.

## Conclusion

FRR's BGP SRv6 service path is VRF-centric. On this kernel the classic
table-based End.DT6 SID can be programmed statically and forwards correctly
(H7-A), but there is no supported VRF/End.DT46 dataplane for dynamic RFC 9252
service provisioning. Adding a VRF kernel/implementation is outside the frozen
baseline; manually installing routes while claiming BGP service signaling
would be false.

## Smallest defensible path

1. Qualify BGP locator reachability independently (H7-C) with FRR `bgpd`.
2. Keep service SIDs static or agent-programmed classic table End.DT6, with
   explicit native/FRR ownership and the H6 boundary/limiter before
   reachability.
3. If dynamic service signaling is required, separately qualify a VRF-capable
   kernel/implementation change; do not emulate VRF support.

The stock-core validator residual remains unwaived; no public SID exposure is
authorized.

## Refined per-capability classification (H7 continuation)

| Capability | Classification | Evidence |
|---|---|---|
| VRF End.DT46 data plane | PASS | strict-mode VRF SID delivered VRFRX-0/1 |
| Table-based End.DT6, no VRF, modern kernel | FAIL (no delivery) | packet arrived, no decapsulation |
| Local/per-VRF VPN service SID allocation in the qualified FRR 10.7.1 build | BLOCKED — not observed | `show segment-routing srv6 sid` empty; no kernel seg6local route |
| VPNv6 AF confirmation in that build | BLOCKED — CLI rejected | `show bgp vpnv6 unicast summary`: unknown command |
| Global-table IPv6-unicast service operation | NOT_TESTED | requires the VPNv6 AF |
| Transit forwarding without local service termination | NOT_TESTED (transport test inconclusive) | H7 continuation transport record |
| RFC 9252 dynamic service provisioning | NOT DEMONSTRATED | combination of the above |

The limitation is not inferred from the presence of VRF-oriented code alone:
the working VRF data plane and the absent service-SID control path were both
observed directly. The next step is a source-level check of the FRR build
options and the exact per-VRF SID command path, not a workaround.

## Continuation 2 update

The earlier "per-VRF service SID not allocated" observation was a
configuration gap, not a build limitation. The modern positive control
showed that the per-VRF path works when the VRF address-family has
`export vpn`, RD/RT import/export, and `sid vpn export auto`, and when the
eBGP peer has `disable-connected-check` so the SID next-hop can resolve
through the locator. See [`modern-rfc9252.md`](modern-rfc9252.md) and
[`../../manifests/h7/evidence/h9-modern-rfc9252.log`](../../manifests/h7/evidence/h9-modern-rfc9252.log).

The frozen ER-X kernel still has no VRF/End.DT46, so the physical per-VRF
service SID remains blocked. The viable stock-kernel service paths are the
qualified Option A dynamic-locator/native-static-SID path and the new
global-table Option C feasibility path (see [`option-c.md`](option-c.md)).
