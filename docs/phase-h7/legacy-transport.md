# H7 legacy transport qualification

Status: **PASS 49/49 in a disposable lab.** The legacy node is a QEMU Malta
4.14.54 guest between two modern FRR 10.7.1 PEs. Evidence:
[`../../manifests/h7/evidence/h9-legacy-transport.log`](../../manifests/h7/evidence/h9-legacy-transport.log).

## 1. Topology

```
PE1 (modern FRR, AS 65001) -- 2001:db8:12::/64 -- legacy Malta -- 2001:db8:23::/64 -- PE2 (modern FRR, AS 65002)
        locator 2001:db8:1:1::/64                        4.14.54                          locator 2001:db8:2:2::/64
        red/blue VRFs and sites                          no VRF devices                    red/blue VRFs and sites
```

The legacy node is a plain IPv6 router with:

- `2001:db8:12::2/64` on `eth0`, `2001:db8:23::1/64` on `eth1`;
- forwarding enabled; `all.seg6_enabled` left at its kernel default 0;
  both interface `seg6_enabled` values set to 1;
- static routes to the two PE locators;
- one local `End` SID (`2001:db8:55:0::1`) and one local `End.X` SID
  (`2001:db8:55:0::2`, `nh6 2001:db8:23::2`, `dev eth0`);
- **no Linux VRF devices**.

The PEs peer directly over IPv6 through the legacy node (`ebgp-multihop 2`,
`disable-connected-check`). Locator reachability is learned dynamically by
BGP; the legacy node only forwards the BGP TCP and the SRv6 packets.

## 2. Results

| Objective | Result |
|---|---|
| Ordinary bidirectional IPv6 transit | PASS — PE1↔PE2 ping through the legacy node |
| Transparent forwarding of an SRv6 packet | PASS — outer DA is PE2's service SID; the legacy node has no local SID for it and forwards it; the PE2 receiver logs the payload |
| Full-length End processing | PASS — a two-segment SRH `[legacy End SID, PE2 SID]` is advanced by the legacy node and delivered at PE2 |
| End.X processing | PASS — a two-segment SRH `[legacy End.X SID, PE2 SID]` is forwarded via the legacy `nh6` to PE2 and delivered |
| Dynamically learned locator reachability | PASS — the PEs install each other's locator as `proto bgp` through the legacy node |
| End-to-end VPNv6 service through the legacy node | PASS — red/blue service SID allocation, dynamic import, TCP/UDP delivery, withdrawal/restore and bgpd restart, all via the legacy node |
| Legacy node needs no Linux VRF | PASS — `LEGACY_VRF_COUNT=0`; no VRF devices |
| Legacy node's own End/End.X SIDs | PASS — installed as `End`/`End.X`; the End.X route shows `nh6` and the legacy kernel drops the `oif` attribute as previously recorded |

## 3. Distinct transport tests

The End and End.X tests use a **manual observation route** on PE1:

```
ip -6 route replace 2001:db8:beef:1::/64 \
  encap seg6 mode encap segs <legacy-EndSID>,<PE2-red-SID> dev ul0
```

and similarly for End.X. This route exists only to place the legacy SID in
the active segment list and observe the transport action. It is **not** a
substitute for the dynamic VPN service qualification; the VPN service tests
use the routes that BGP/Zebra install dynamically (the harness asserts
`proto bgp` and the absence of a manual remote encapsulation route).

The transparent test uses a single remote PE SID and a receiver in PE2's red
VRF. The legacy node has no local SID for the remote PE SID, so it forwards
the packet as ordinary IPv6 transit carrying the SRH. The delivery proves
the transparent path; the local SID routes in the legacy console show the
only SIDs it executes.

## 4. What this proves

- A 4.14.54 legacy node can sit between modern SRv6 PEs without Linux VRFs.
- It can transparently forward SRv6 packets whose destination is a remote
  SID.
- It can execute classic full-length `End` and `End.X` for the qualified
  actions and forward the remaining SRH to the next segment.
- The modern VPNv6 service path survives a legacy transit node in the
  middle: BGP locator reachability, VPNv6 route exchange, dynamic ingress
  encapsulation, TCP/UDP delivery, withdrawal/restore and restart all work.

## 5. What this does not prove

- It is not a physical ER-X transport qualification. The legacy node is a
  Malta reference guest, not the physical router.
- The legacy `End.X` `oif` attribute is still silently ignored; the `nh6`
  forwarding is what carries the packet.
- No claim is made for compressed SID flavors, End.DT46, VRF isolation on
  the legacy node, or reboot persistence.
- The manual End/End.X observation routes do not imply dynamic provisioning
  of a legacy transport SID; they are a bounded transport test.

## 6. Reproduce

```
python3 scripts/h7/legacy_transport.py \
  --evidence manifests/h7/evidence/h9-legacy-transport.log
```

The harness builds a disposable Malta initramfs from the retained `.work`
artifacts, boots QEMU with two tap interfaces, creates the two modern PE
containers, runs the campaign and removes QEMU, containers, bridges, taps
and veths on exit.


## 7. Physical execution status (2026-12-04)

**NOT EXECUTED on the ER-X.** The off-device 49/49 result remains accepted
within its recorded scope. The targeted physical legacy transport
(transparent transit, full-length End, End.X, dynamic locator, transport
between modern PEs) was deferred: the session's physical capacity was
consumed by the Option C peer data-plane blocker and the rolling-baseline
changes. No physical legacy transport claim is made; the off-device
evidence is unchanged and preserved.
