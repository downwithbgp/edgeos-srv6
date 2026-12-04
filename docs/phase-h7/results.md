# H7 results — off-device integration

Continuation (H7-B/C/transport/modern reference): [`continuation.md`](continuation.md).

Status: **H7-A REPRODUCED (PASS); H7-B EXECUTED (19/0/1); H7-C EXECUTED
(dynamic locator PASS; off-device restart FAIL superseded by the physical
restart PASS); PHYSICAL BOUNDARY 26/26 PASS; PHYSICAL OPTION A 46/46 PASS
(OLD BASELINE); MODERN RFC 9252 43/43 OFF-DEVICE; LEGACY TRANSPORT 49/49
OFF-DEVICE; OPTION C 17/17 OFF-DEVICE; LIFECYCLE 23/23 OFF-DEVICE; PHYSICAL
PER-VRF SERVICE SID BLOCKED; PRODUCTION BASELINE CHANGED LATER; NO NEW
PHYSICAL STARTUP OR REBOOT.**

## H7-A — FRR management and static SID (PASS)

Reproduced in the Malta 4.14.54 reference guest with the existing SR-IV-B
runtime and the exact FRR 10.7.1 binaries:

- `mgmtd`, `zebra` and `staticd` start and register; `vtysh` manages the
  integrated datastore.
- An ordinary static route `192.0.2.0/24 via 10.0.2.2` reaches the kernel RIB
  as `proto 196`.
- A classic table-based End.DT6 SID `2001:db8:ffff:10::` is programmed through
  vtysh/mgmtd/zebra/staticd using the `sr0` dummy anchor.
- The kernel route is `End.DT6`, anchored on `sr0`; a 128-byte UDP datagram
  was delivered through the FRR-installed SID.
- Withdrawal removed the kernel route; no kernel diagnostics were observed.
- FRR reports `pass=11 fail=0 skip=0`.

Evidence:

- [`../../manifests/h7/evidence/frr-runtime.log`](../../manifests/h7/evidence/frr-runtime.log)
- [`../../manifests/h7/evidence/frr-sid.log`](../../manifests/h7/evidence/frr-sid.log)

The uDT6 flavor is silently ignored by the legacy UAPI; the installed action is
classic End.DT6. This is recorded as a silent ignore, not as uSID support.

## H7-B — Native CLI and FRR coordination

**EXECUTED (physical): 19 PASS / 0 FAIL / 1 finding** off-device, plus a
physical boundary qualification (26/26) and physical Option A (46/46). The
foreign-SID finding is closed by the dedicated FRR-domain boundary; overlapping
locator ownership is refused before mutation using actual proto-99 state.

## H7-C — Dynamic locator reachability

**EXECUTED (physical): PASS.** The router learned
`2001:db8:9001:400::/64` from an isolated BGP peer, installed it as `proto 186`,
delivered SRv6 traffic over it, withdrew it (non-delivery), restored it
(delivery recovered) and survived a bgpd restart from the persisted pathspace
configuration. The earlier off-device restart FAIL is superseded.

## H7-D — BGP SRv6 service signaling

**BLOCKED.** FRR 10.7.1 contains VRF-centric BGP SRv6 L3-service/VPN SID code
(`BGP_SRV6_L3SERVICE`, `ensure_vrf_tovpn_sid`,
`vpn_leak_zebra_vrf_sid_update`). The frozen 4.14.54-UBNT kernel has no
`NET_VRF`, no End.DT4/End.DT46 and no VRF-table action. Classic table-based
End.DT6 SIDs can be statically programmed and forwarded, but RFC 9252 dynamic
service-SID provisioning cannot be realized without a VRF-capable kernel or a
separately qualified control-plane translator. See
[`bgp-srv6-investigation.md`](bgp-srv6-investigation.md).

## H7-E / H7-F

**PARTIAL.** Table separation is the only available experimental
multi-service mechanism; full VRF/tenant isolation is not claimed. Physical
withdrawal, locator loss, restart, stale-state detection, fail-closed
protection removal and conflict prevention are executed; stale-state
reconciliation across controllers is only partially covered.

## Minimum physical H7 plan (separate authorization)

1. Install the exact private FRR 10.7.1 runtime and the 0.1.8 native package on
   the isolated physical target; record package/binary identities.
2. Prove the ownership domains with static native state and FRR static/SID
   state; no foreign deletion.
3. Establish an isolated IPv6 BGP peer for locator reachability (H7-C).
4. Apply the H6 boundary/limiter before any service SID becomes reachable;
   withdraw reachability before protection.
5. Exercise FRR restart/session failure and reconcile stale state (H7-F).
6. Do not claim dynamic RFC 9252 service signaling unless a VRF-capable
   implementation is separately qualified.
7. Roll back to the exact production configuration and compare invariants.

Physical FRR activation was executed under the standing authorization with
the isolated runtime and restored afterwards. No vendor-routing replacement,
startup save or reboot was performed.

## Continuation 2 pointer

The later off-device results (modern RFC 9252 43/43, legacy transport 49/49,
lifecycle 23/23, Option C global-table feasibility, receive-minimum source
analysis) are recorded in [`continuation.md`](continuation.md) and the
dedicated records linked from [`README.md`](README.md). The physical 26/26
boundary and 46/46 Option A results above remain scoped to the old
production baseline; the baseline changed during the continuation session
(see [`production-baseline-change.md`](production-baseline-change.md)).
