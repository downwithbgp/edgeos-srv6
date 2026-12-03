# H7 results — off-device integration

Continuation (H7-B/C/transport/modern reference): [`continuation.md`](continuation.md).

Status: **H7-A REPRODUCED (PASS); H7-B/C NOT EXECUTED; H7-D BLOCKED;
H7-E/F NOT EXECUTED; NO PHYSICAL FRR ACTIVATION OR REBOOT.**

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

**NOT_EXECUTED.** The ownership design is recorded in
[`ownership.md`](ownership.md). Physical native-CLI/FRR activation is not
authorized, and the Malta reference does not provide the EdgeOS native CLI.
No coexistence pass is claimed.

## H7-C — Dynamic locator reachability

**NOT_EXECUTED.** FRR 10.7.1 `bgpd` is present in the runtime. The isolated BGP
IPv6 locator harness is planned; no route installation/withdrawal/recovery
result is claimed.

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

**NOT_EXECUTED.** Table separation is the only available experimental
multi-service mechanism; full VRF/tenant isolation is not claimed. FRR
restart/session/locator-loss/stale-state behavior remains planned (H7-F).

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

No physical FRR activation, vendor-routing replacement, startup save or reboot
is authorized by this record.
