# H7 modern RFC 9252 SRv6 VPNv6 positive control

Status: **PASS 43/43 in a disposable two-PE reference topology.** Evidence:
[`../../manifests/h7/evidence/h9-modern-rfc9252.log`](../../manifests/h7/evidence/h9-modern-rfc9252.log).

This is the primary new functional objective. It is off-device evidence on
the host kernel (`6.8.0`) with the qualified FRR 10.7.1 runtime; it is not a
physical ER-X service result.

## 1. Topology

```
PE1 (AS 65001) ==== underlay 2001:db8:ff::/64 ==== PE2 (AS 65002)
  locator 2001:db8:1:1::/64                        locator 2001:db8:2:2::/64
  vrf10/table 100: red                             vrf10/table 100: red
  vrf20/table 200: blue                            vrf20/table 200: blue
  site 2001:db8:1000::/64                          site 2001:db8:2000::/64
```

Both services use the **same** customer prefixes (`2001:db8:1000::/64` at
PE1 and `2001:db8:2000::/64` at PE2) to exercise route-target isolation.
The two PEs peer over IPv6 unicast and IPv6 VPN (`address-family ipv6 vpn`).

## 2. Configuration that made the positive control work

- Zebra SRv6 locator per PE (`segment-routing srv6 locators`).
- Global BGP SRv6 locator under `router bgp <AS>`; no per-VRF locator is
  needed.
- Per-VRF BGP instance with:
  - `address-family ipv6 unicast`;
  - `export vpn` and `import vpn`;
  - `rd vpn export <RD>`;
  - `rt vpn export/import <RT>`;
  - `sid vpn export auto`;
  - `redistribute connected` for the local site.
- `neighbor <peer> disable-connected-check` (and `ebgp-multihop 2`) on both
  PEs. Without it, the eBGP SID next-hop is treated as "must be connected"
  and the imported VRF route stays invalid.
- `no bgp ebgp-requires-policy`, `no bgp default ipv4-unicast`,
  `no bgp network import-check`.
- Linux VRFs `vrf10`/`vrf20` (tables 100/200) with a customer veth and
  `net.vrf.strict_mode=1`.

The per-AF `sid vpn export auto` allocated one `End.DT6` SID per VRF:

| PE | red SID | blue SID | installed action |
|---|---|---|---|
| PE1 | `2001:db8:1:1:1::` | `2001:db8:1:1:2::` | `End.DT6 table 100/200 dev vrf10/vrf20` |
| PE2 | `2001:db8:2:2:1::` | `2001:db8:2:2:2::` | `End.DT6 table 100/200 dev vrf10/vrf20` |

The SIDs are installed in the kernel with `proto bgp`; the peer imports the
VPNv6 route and installs a dynamic `encap seg6 mode encap segs <remote SID>`
route in the corresponding VRF table, also `proto bgp`. No remote
encapsulation route is manually installed.

## 3. Evidence points

| # | Required evidence | Result |
|---|---|---|
| 1 | Service SID allocation | PASS — one dynamic SID per VRF per PE |
| 2 | Local endpoint installation | PASS — `End.DT6 table 100/200` in the kernel |
| 3 | VPNv6 UPDATE transmission/reception | PASS — 8 UPDATEs captured in both directions |
| 4 | SRv6 service information in the UPDATE | PASS — Prefix-SID attribute type 40, SRv6 L3 Service TLV type 5, End.DT6 behavior 18 |
| 5 | Remote VPN route import | PASS — `show bgp ipv6 vpn` has the remote route/SID and the VRF table (`ip -6 route show table 100/200`) has the dynamic encapsulation |
| 6 | Dynamic ingress encapsulation | PASS — `encap seg6 ... proto bgp`, no manual route |
| 7 | Bidirectional TCP and UDP | PASS — forward and reverse, red and blue |
| 8 | Service withdrawal and non-delivery | PASS — red withdrawn; red TCP/UDP fails; blue still works |
| 9 | Restoration and renewed delivery | PASS — dynamic route returns; red delivers again |
| 10 | FRR restart and reconvergence | PASS — bgpd restarted on both PEs; sessions, SIDs, encap and delivery return |

The wire capture was decoded from a `tcpdump` pcap. The evidence log records
UPDATE counts in both directions and the union of the SRv6 L3 Service TLVs;
the per-route `Remote SID` is shown in the BGP RIB. The attribute layout is:

```
c0 28 25 05 00 22 00 01 00 1e 00 <16-byte SID> 00 12 ...
|  |  |  |  |     |     |     +-- reserved
|  |  |  |  |     |     +-------- SID information sub-TLV length 30
|  |  |  |  |     +-------------- SID information sub-TLV type 1
|  |  |  |  +-------------------- SRv6 L3 Service TLV length 34
|  |  |  +----------------------- SRv6 L3 Service TLV type 5
|  |  +-------------------------- attribute length 37
|  +----------------------------- Prefix-SID attribute type 40
+-------------------------------- attribute flags
```

The advertised value is the locator plus the transposed service label
(16 for red, 32 for blue); the peer combines it with the label to produce
the full per-service SID used in the kernel encapsulation. The local
`show bgp` output shows `Local SID`/`Remote SID` and `label=16/32`; the
remote kernel route shows the full SID.

## 4. Two-service isolation

- Both services use identical customer prefixes.
- The red VRF's imported encapsulation selects only PE2's red SID; the blue
  VRF selects only PE2's blue SID.
- The two VPN routes have distinct RDs and RTs (`65001:100/200`,
  `65002:100/200`).
- Withdrawing the red export removes only the red dynamic route; the blue
  service continues to deliver TCP/UDP.
- Restoring red returns only the red route and red delivery.

## 5. What this does and does not prove

Proves: FRR 10.7.1 can allocate and advertise per-VRF SRv6 service SIDs,
exchange them in VPNv6, import them dynamically, install the ingress
encapsulation, and deliver bidirectional TCP/UDP for two overlapping-prefix
services, including withdrawal, restoration and bgpd restart.

Does not prove: the same per-VRF path on the frozen ER-X kernel. The ER-X
kernel has no VRF/End.DT46 support; the physical entitlement remains the
Option A dynamic-locator/native-static-SID path, and the global-table
Option C feasibility path (see [`option-c.md`](option-c.md)). It also does
not prove reboot persistence or production readiness.

## 6. Reproduce

```
python3 scripts/h7/modern_vpn.py \
  --evidence manifests/h7/evidence/h9-modern-rfc9252.log
```

The harness requires the `evpn-frr-lab:10.7.1` image, Docker, and root for
the disposable host veth. It removes the containers and veth on exit.
