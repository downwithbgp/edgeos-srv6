# H4 topology and transport

Status: **EXECUTED IN THE BOUNDED PHYSICAL H4 RUN.** See [`results.md`](results.md).

## 1. Read-only discovery summary

| Item | Finding |
|---|---|
| ER-X ports | one WAN uplink; two active trunk uplinks carrying several production VLANs; two ports with no carrier |
| ER-X switch | VLAN-aware; the production LAN is a tagged VLAN on the trunks; a separate lab VLAN is present |
| ER-X VXLAN | an existing isolated lab VXLAN endpoint to Jayne, single configured remote, IPv6 underlay, ULA addressing, MTU 1430, no interface firewall; a separate Route64 transit VXLAN is firewalled and out of scope |
| ER-X firewall | interface-scoped named chains; no zone policy; mangle `PREROUTING` has only the vendor hook; the selected lab VXLAN has no interface hook |
| Jayne | a virtio VM with one virtual NIC on the production LAN; no physical NIC passthrough, no QEMU guests, no pre-existing experimental namespaces |
| Jayne firewall | the production namespace `FORWARD` policy is **DROP** (Docker/tailscale); forwarding the experimental outer packets requires a temporary, prefix-scoped host chain |
| Underlay | the lab VXLAN underlay is reachable in both directions at MTU 1430 |

Discovery used read-only commands only. No configuration was committed or changed.

## 2. Transport selection

| Option | Assessment |
|---|---|
| Unused ER-X physical port | No carrier and no path to Jayne, which is a virtio VM; a cable and a physical host NIC would be required. Excluded. |
| New dedicated VLAN on the production trunk | Jayne's virtual NIC is attached to one untagged production VLAN; a new tagged VLAN needs an Unraid virtual-network change. Rejected. |
| Existing isolated lab VXLAN | Already established, single configured remote, IPv6 underlay, MTU 1430, no production routing. **Selected.** |
| New isolated virtual network | More owner-side changes than the existing lab overlay. Not selected for the primary plan. |

The selected transport is used **unmodified**. Its private underlay addresses and
link-local neighbors are supplied through environment variables and are never committed.
No VNI, remote, local, port, MTU or address is changed. H4 adds only documentation-prefix
routes, SIDs and temporary boundary/forwarding rules.

### 2.1 Fallback

If the owner will not authorize use of the shared lab overlay, or cannot confirm it is a
single-peer trusted segment, the fallback is a temporary new VXLAN over the same underlay:
a new VNI, new netdevs, the same experimental plan and boundary rules, removed at teardown.
It changes no existing VXLAN or SADR state. The production-firewall authorizations below
are still required.

### 2.2 MTU budget

Overlay MTU 1430. One-segment SRH: 24 + outer IPv6 40 + inner IPv6/UDP 48 = 112 bytes
overhead, 1318 bytes service payload. Two-segment SRH: 40-byte SRH, 1302 bytes payload.
Normal tests use 1200 bytes. The PTB test sets the service veth to 1280, sends a 1300-byte
datagram with socket MTU 1400/DF=1 (1300 + 112 = 1412 < 1430), asserts the PTB, restores the
veth to 1500 and verifies a 1200-byte send (1312 < 1430). H4-G fragments an 1800-byte
datagram at 1280, so each outer fragment is at most 1392 bytes; outer fragmentation is not
relied upon.

## 3. Reference topology

Documentation stand-ins; the physical underlay addressing is private and substituted at run
time.

```
                      existing isolated lab VXLAN (unchanged)
   ER-X (legacy 4.14.54) 2001:db8:9000::1/64  <---->  2001:db8:9000::2/64  Jayne (modern 6.8)
        |                                                              |
        | locator 2001:db8:9001:100::/64        locator 2001:db8:9001:200::/64
        |                                                              |
   +----+---------------------+                            +-----------+-------------+
   | initial namespace        |                            | h4j0 experimental ns     |
   |  SID ::1 End.DT6 t100    |                            |  SID ::1 End.DT6 t200    |
   |  SID ::2 End.X           |                            |  SID ::2 End.X           |
   |  SID ::3 End.DT6 t101    |                            |  SID ::3 End.DT6 t201    |
   |  tables 100/101          |                            |  tables 200/201          |
   |  boundary mangle/filter  |                            |  boundary mangle/filter  |
   |  main-table decoy        |                            |  main-table decoy        |
   +----+----------------+----+                            +----+----------------+----+
        |                |                                      |                |
   h4e1 (svc 1)     h4e2 (svc 2)                         h4j1 (svc 1)      h4j2 (svc 2)
   2001:db8:4000::11  2001:db8:4000::12                2001:db8:4000::21  2001:db8:4000::22
```

Two independent service namespaces per endpoint, deliberately sharing the overlapping
service prefix `2001:db8:4000::/64`. Tables 100/101 (ER-X) and 200/201 (Jayne) each point
at a different service veth. The ER-X initial namespace and Jayne `h4j0` also hold a
`proto 99` main-table decoy so a table-less or mis-selected SID is observable. An empty
service table must blackhole, not fall back.

Jayne keeps SRv6 state in `h4j0`. The physical run's initial namespace carries two
temporary macvlan attach that is moved into `h4j0`; there is no initial-namespace locator
route, no `H4_HOSTFWD` chain and no forwarding change. The
off-device harness is namespace-confined in `h4lab`. The H4-R1 transport reassessment is
in [`transport-reassessment.md`](transport-reassessment.md). The ER-X SIDs and the
selected overlay are in the initial namespace, so the ER-X boundary rules touch the
production firewall tables.

## 4. Addressing and route plan

All addresses below are documentation stand-ins. The physical run substitutes the private
underlay and link-local values. Experimental routes carry protocol tag `99` (OpenR; not
BGP); teardown removes exact prefixes by protocol, never a blanket flush.

### ER-X

| Object | Value |
|---|---|
| Overlay (stand-in) | `2001:db8:9000::1/64`, interface `vxlan900` |
| Locator | `2001:db8:9001:100::/64` |
| SID 1 | `2001:db8:9001:100::1/128`, `End.DT6 table 100`, anchor `h4a0` (dedicated veth) |
| SID 2 | `2001:db8:9001:100::2/128`, `End.X nh6 2001:db8:9000::2`, anchor `vxlan900` |
| SID 3 | `2001:db8:9001:100::3/128`, `End.DT6 table 101`, anchor `h4a0` |
| Table 100 | `2001:db8:4000::/64 dev h4e1i` |
| Table 101 | `2001:db8:4000::/64 dev h4e2i` |
| Main decoy | `2001:db8:4000::/64 dev h4decoyi proto 99` |
| Encap to Jayne svc 1 | `2001:db8:4000::21/128 encap seg6 mode encap segs 2001:db8:9001:200::1 dev vxlan900` |
| Encap to Jayne svc 2 | `2001:db8:4000::22/128 encap seg6 mode encap segs 2001:db8:9001:200::3 dev vxlan900` |
| Outer route | `2001:db8:9001:200::/64 via <Jayne link-local> dev vxlan900` |
| Transfer return | `2001:db8:9002:2ff::/64 via <Jayne link-local> dev vxlan900` |
| Service addresses | `::11`, `::13` on `h4e1s`; `::12` on `h4e2s`; `::99` on `h4decoys` |

### Jayne

| Object | Value |
|---|---|
| Existing overlay | `vxlan900c` (unchanged) |
| Initial-ns route to ER-X locator | `2001:db8:9001:100::/64 via 2001:db8:9000::1 dev vxlan900c` |
| Initial-ns route to Jayne locator | `2001:db8:9001:200::/64 via 2001:db8:9002:2ff::2 dev h4j0h`; `h4j0h 2001:db8:9002:2ff::1/64` |
| `h4j0` underlay | `h4j0u 2001:db8:9002:2ff::2/64`; routes to the ER-X locator and overlay via `h4j0h`; no default |
| Locator | `2001:db8:9001:200::/64` |
| SID 1 | `2001:db8:9001:200::1/128`, `End.DT6 table 200`, anchor `h4j0u` |
| SID 2 | `2001:db8:9001:200::2/128`, `End.X nh6 2001:db8:9002:2ff::1`, anchor `h4j0u` |
| SID 3 | `2001:db8:9001:200::3/128`, `End.DT6 table 201`, anchor `h4j0u` |
| Tables 200/201 | `2001:db8:4000::/64 dev h4j1i` / `dev h4j2i` |
| Main decoy | `2001:db8:4000::/64 dev h4decoyi proto 99` |
| Encap to ER-X svc 1/2 | `::11` via SID1 / `::12` via SID3 on `h4j0u` |
| H4-D multi-segment | `::13` via `segs SIDX,SID1` on `h4j0u` |
| Service addresses | `::21/128` on `h4j1s`; `::22/128` on `h4j2s`; `::99/128` on `h4decoys` |

**Tunnel source.** The qualified iproute2 rejects the route `src` attribute with
`Invalid source address`; the harness uses the H3-qualified `ip sr tunsrc set <overlay>`
(or `XFER_J0` in `h4j0`) and records/restores the prior value in the physical runbook. This
is a harness correction, not a candidate change.

**SID anchor and `seg6_enabled`.** `End.DT6` uses a dedicated experimental veth anchor
(`h4a0`, no addresses, up). The H3-qualified pattern sets `seg6_enabled=1` on every
experimental device, including the anchor. The harness records/restores `all` and the
overlay; the physical preflight records every interface read-only. The H4-R1
rehearsal anchors the post-decap inner chain on the real ingress (`eth0`/`h4j0u`), not
the route anchor.

## 5. Separation from production

All service prefixes and locators are documentation prefixes. The only production-side
state is the private underlay used by the existing overlay and the temporary firewall
rules explicitly listed in [`security-boundary.md`](security-boundary.md). Ordinary
production routing is separate; no production route is advertised; no FRR is used; no
BGP, Kubernetes, VXLAN, SADR, switch or Unraid configuration is changed.
