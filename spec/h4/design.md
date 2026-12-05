# H4 design — physical ER-X to modern Linux SRv6 interoperability

Status: **OFF-DEVICE REHEARSAL PASS. PHYSICAL EXECUTION IS NOT AUTHORIZED; THE OWNER
GATE IS PREPARED — AWAITING OWNER.** No physical
mutation, module insertion or active SRv6 service has been performed. Physical execution is
not authorized by this document and the authorization gate is not requested.

## 1. Scope and execution model

H4 is one physical experiment with two endpoints:

- the production ER-X with the exact H2-qualified standalone module, used as a legacy
  4.14.54 SRv6 provider edge;
- Jayne with contemporary native Linux SRv6 (6.8), used as the modern provider edge.

The experiment is static-programmed with `ip` only. FRR is not started, BGP is not changed,
and no production route is advertised. The experiment uses an existing isolated laboratory
overlay as the external transport; no production interface is repurposed, no switch or VLAN
configuration is changed, no Unraid virtual network is changed and no new hardware is
required.

The off-device phase produces and rehearses the harness, the topology and security design,
the runbook and the machine-readable manifests. Physical execution is a separate owner
decision at the authorization gate.

## 2. Read-only discovery result

Discovery was read-only: interface, address, route, switch-membership, firewall and
virtualization state were inspected; a bounded underlay reachability probe was run. No
configuration was committed or changed.

Publication-safe findings:

| Item | Finding |
|---|---|
| ER-X ports | one WAN uplink; two active trunk uplinks carrying several production VLANs; two ports with no carrier |
| ER-X switch | VLAN-aware; the production LAN is a tagged VLAN on the trunks; a separate lab VLAN is present |
| ER-X VXLAN | an existing isolated lab VXLAN endpoint to Jayne (VNI 900), single configured remote, IPv6 underlay, ULA addressing, MTU 1430, no interface firewall; a separate Route64 transit VXLAN is firewalled and is out of scope |
| ER-X firewall | interface-scoped named chains in the filter table; no zone policy; mangle `PREROUTING` has only the vendor hook; the lab VXLAN has no interface hook |
| Jayne | a virtio VM with one virtual NIC on the production LAN; no physical NIC passthrough, no QEMU guests, no pre-existing experimental namespaces |
| Jayne VXLAN | the peer lab VXLAN endpoint (`vxlan900c`) and an unrelated lab VXLAN; both up |
| Underlay | the lab VXLAN underlay is reachable in both directions at the expected MTU |

The VXLAN is a Layer-2/3 tunnel over the production underlay; it is not cryptographically
authenticated. The selected design therefore treats the overlay as a **trusted single-peer
experimental segment**, restricts the accepted outer source address and requires the owner
to confirm that no other host or experiment can inject VNI 900. If that assumption is not
confirmed, the fallback in §3.1 applies.

## 3. Transport selection

| Option | Assessment |
|---|---|
| Unused physical ER-X port | `eth2`/`eth3` have no carrier and no path to Jayne, which is a virtio VM. A cable and a physical host NIC would be required; that is additional hardware and is excluded. |
| New dedicated VLAN on the production trunk | Jayne's virtual NIC is attached to one untagged production VLAN; a new tagged VLAN would require an Unraid virtual-network change, and the trunk is a production resource. Rejected for the preparation phase. |
| Existing isolated lab VXLAN | Already established between the two endpoints, single configured remote, IPv6 underlay, ULA addressing, MTU 1430, no production routing. Using it changes no VXLAN or SADR configuration. It exercises genuine external packet ingress and egress on the ER-X because packets arrive from Jayne on an ER-X netdev. **Selected.** |
| New isolated virtual network | Would require a new Unraid network or a new tunnel, with more owner-side changes than the existing lab overlay. Not selected for the primary plan. |

The selected transport is the **existing isolated lab VXLAN**, used unmodified. Its private
underlay addresses and link-local neighbors are supplied through environment variables and
are never committed. No VNI, remote, local, port, MTU or address is changed. H4 adds only
documentation-prefix routes and SIDs on top of it.

### 3.1 Fallback transport

If the owner will not authorize shared use of the existing lab overlay, or cannot confirm
that it is a single-peer trusted segment, the fallback is a **temporary new VXLAN** over the
same production underlay: a new VNI, a new netdev on each endpoint, the same experimental
locator/service plan and the same boundary rules, removed at teardown. It is more invasive
than reusing the existing overlay (new interfaces and new tunnel state) but it changes no
existing VXLAN or SADR state. The temporary production-firewall authorization in §7.5 is
still required. If the owner refuses both the shared-overlay use and the production-firewall
additions, H4 cannot proceed with the current module because the SIDs and the underlay are
in the ER-X initial namespace and moving the existing VXLAN is prohibited.

### 3.2 MTU budget

The overlay MTU is 1430 bytes. A one-segment SRH adds 24 bytes, the outer IPv6 header adds
40 bytes and the inner IPv6/UDP headers add 48 bytes: 112 bytes of overhead, leaving 1318
bytes of service payload. A two-segment SRH adds 40 bytes, leaving 1302 bytes. The H4 tests
use a 1200-byte service payload for normal delivery. The PTB test follows the H3-qualified
pattern: set the service veth MTU to 1280, send a 1300-byte datagram with the socket MTU
1400 and DF=1 so it reaches the service link (1300 + 112 = 1412 < 1430), assert the ICMPv6
Packet Too Big from the service link, then restore the service veth MTU to 1500 and verify
that a 1200-byte send succeeds (1200 + 112 = 1312 < 1430); the 1280-byte cached path is
1280 + 112 = 1392, also below 1430. The H4-G sender-fragmented case sets the service veth to
1280 (H4-F restored it to 1500) and fragments an 1800-byte datagram at 1280, so each outer
fragment is at most 1280 + 112 = 1392 bytes; it does not rely on outer fragmentation, which
remains an unqualified limitation.

## 4. Reference topology

Documentation stand-ins are used below. The physical underlay addresses are private and
are substituted at run time. The underlay stand-in is deliberately outside the experimental
locator supernet so that a catch-all locator drop can never cover an underlay endpoint.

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

Service destination prefix on both endpoints: `2001:db8:4000::/64`. The prefix deliberately
overlaps in tables 100 and 101 on the ER-X and in tables 200 and 201 on Jayne; each table
points at a different service veth. The two service networks are independent namespaces with
independent routing state; they share the destination prefix precisely to make H4-E
discriminating.

Jayne keeps SRv6 state in the dedicated `h4j0` namespace. Its initial namespace carries
only two experimental routes (the ER-X locator via the existing lab VXLAN, and the Jayne
locator via a veth to `h4j0`) plus the service-veth plumbing. This confines the modern
endpoint's SIDs, tables and firewall to experimental namespaces.

The ER-X cannot confine the SIDs to a namespace: the module and the existing lab VXLAN are
in the initial namespace, and moving the VXLAN would change existing state. Service
networks are namespaced; the SIDs, tables, overlay sysctl and boundary rules are
initial-namespace experimental state and are explicitly listed in the authorization
package.

Namespace/device names are kept distinct:

| Endpoint | Namespace | Devices |
|---|---|---|
| ER-X | `h4e1` (service 1) | `h4e1i` in the initial ns, `h4e1s` in `h4e1` |
| ER-X | `h4e2` (service 2) | `h4e2i` in the initial ns, `h4e2s` in `h4e2` |
| ER-X | `h4decoy` | `h4decoyi` in the initial ns, `h4decoys` in `h4decoy` |
| ER-X | `h4u` (untrusted injection) | `h4u0` in the initial ns, `h4u1` in `h4u` |
| Jayne | `h4j1` (service 1) | `h4j1i` in `h4j0`, `h4j1s` in `h4j1` |
| Jayne | `h4j2` (service 2) | `h4j2i` in `h4j0`, `h4j2s` in `h4j2` |
| Jayne | `h4decoy` | `h4decoyi` in `h4j0`, `h4decoys` in `h4decoy` |
| Jayne | `h4j0` (experimental endpoint) | `h4j0u` in `h4j0`, `h4j0h` in the host initial ns |

## 5. Addressing and route plan

All addresses below are documentation stand-ins. The physical run substitutes the private
underlay and link-local values. Every experimental route carries protocol tag `99` (a
non-reserved protocol identifier; `186` is `RTPROT_BGP` and must never be used). Teardown
removes routes by exact prefix and protocol, never by a blanket protocol flush.

### 5.1 ER-X

| Object | Value |
|---|---|
| Overlay (stand-in) | `2001:db8:9000::1/64`, interface `vxlan900` |
| Locator | `2001:db8:9001:100::/64` |
| SID 1 | `2001:db8:9001:100::1/128`, `End.DT6 table 100`, anchor `dev vxlan900` |
| SID 2 | `2001:db8:9001:100::2/128`, `End.X nh6 2001:db8:9000::2`, anchor `dev vxlan900` |
| SID 3 | `2001:db8:9001:100::3/128`, `End.DT6 table 101`, anchor `dev vxlan900` |
| Table 100 | `2001:db8:4000::/64 dev h4e1i` |
| Table 101 | `2001:db8:4000::/64 dev h4e2i` |
| Main-table decoy | `2001:db8:4000::/64 dev h4decoyi proto 99` |
| Encap to Jayne svc 1 | `2001:db8:4000::21/128 encap seg6 mode encap segs 2001:db8:9001:200::1 dev vxlan900 src 2001:db8:9000::1` |
| Encap to Jayne svc 2 | `2001:db8:4000::22/128 encap seg6 mode encap segs 2001:db8:9001:200::3 dev vxlan900 src 2001:db8:9000::1` |
| Outer route to Jayne locator | `2001:db8:9001:200::/64 via 2001:db8:9000::2 dev vxlan900 src 2001:db8:9000::1` |
| Route to Jayne transfer | `2001:db8:9002:2ff::/64 via 2001:db8:9000::2 dev vxlan900 src 2001:db8:9000::1` |
| Service 1 host | `2001:db8:4000::11/128` and `2001:db8:4000::13/128` (H4-D destination); route `2001:db8:4000::/64 via 2001:db8:4e01::1`; veth `h4e1s 2001:db8:4e01::2/64` |
| Service 2 host | `2001:db8:4000::12/128`; route `2001:db8:4000::/64 via 2001:db8:4e02::1`; veth `h4e2s 2001:db8:4e02::2/64` |
| Untrusted test | `h4u` namespace, veth `h4u0 2001:db8:bad::1/64` / `h4u1 2001:db8:bad::2/64`; route to the ER-X locator via `2001:db8:bad::1` |

`vxlan900` is the SID anchor: it is administratively up, carrier-up and non-loopback. SR-IV-B
showed that `lo` is disqualified on this kernel because the route is stored unreachable. The
SID routes are removed before the overlay interface is touched, and the harness aborts if the
anchor is not up. The harness records and restores `net.ipv6.conf.all.seg6_enabled` and
`net.ipv6.conf.vxlan900.seg6_enabled`, setting both to `1`. `ipv6_srh_rcv()` requires both
the all value and the ingress-device value; setting only the device value is insufficient.
The `all.seg6_enabled` value is the global gate, not a per-interface switch: the kernel takes
the minimum of the all value and the ingress device's value, so an interface whose own
`seg6_enabled` is 0 still drops SRH. The preflight captures every ER-X interface's value and
records that all are 0 except the overlay; that per-interface record is the actual containment
evidence. The `all` value is restored at teardown, and the `H4_BOUNDARY` locator/source drop
is the only H4 scoping control. This is part of the separate security authorization. On the
ER-X, IPv6 forwarding is already enabled for production and is not changed.

The main-table decoy is a deliberate discriminator: a table-less SID (or a mis-selected
SID) uses the main table and must deliver to `h4decoy`, proving the decoy path; the real SIDs
use tables 100/101, and an empty service table must blackhole (no decoy delivery).

### 5.2 Jayne

| Object | Value |
|---|---|
| Existing overlay | `vxlan900c` (unchanged) |
| Initial-ns route to ER-X locator | `2001:db8:9001:100::/64 via 2001:db8:9000::1 dev vxlan900c` |
| Initial-ns route to Jayne locator | `2001:db8:9001:200::/64 via 2001:db8:9002:2ff::2 dev h4j0h`; `h4j0h 2001:db8:9002:2ff::1/64` |
| `h4j0` underlay veth | `h4j0u 2001:db8:9002:2ff::2/64`; route to ER-X locator via `2001:db8:9002:2ff::1`; route to ER-X overlay `2001:db8:9000::/64` via `2001:db8:9002:2ff::1`; no default route |
| Locator | `2001:db8:9001:200::/64` |
| SID 1 | `2001:db8:9001:200::1/128`, `End.DT6 table 200`, anchor `dev h4j0u` |
| SID 2 | `2001:db8:9001:200::2/128`, `End.X nh6 2001:db8:9002:2ff::1`, anchor `dev h4j0u` |
| SID 3 | `2001:db8:9001:200::3/128`, `End.DT6 table 201`, anchor `dev h4j0u` |
| Table 200 | `2001:db8:4000::/64 dev h4j1i` |
| Table 201 | `2001:db8:4000::/64 dev h4j2i` |
| Main-table decoy | `2001:db8:4000::/64 dev h4decoyi proto 99` |
| Encap to ER-X svc 1 | `2001:db8:4000::11/128 encap seg6 mode encap segs 2001:db8:9001:100::1 dev h4j0u src 2001:db8:9002:2ff::2` |
| Encap to ER-X svc 2 | `2001:db8:4000::12/128 encap seg6 mode encap segs 2001:db8:9001:100::3 dev h4j0u src 2001:db8:9002:2ff::2` |
| H4-D multi-segment | `2001:db8:4000::13/128 encap seg6 mode encap segs 2001:db8:9001:100::2,2001:db8:9001:100::1 dev h4j0u src 2001:db8:9002:2ff::2` |
| Service 1 host | `2001:db8:4000::21/128`; route `2001:db8:4000::/64 via 2001:db8:4a01::1`; veth `h4j1s 2001:db8:4a01::2/64` |
| Service 2 host | `2001:db8:4000::22/128`; route `2001:db8:4000::/64 via 2001:db8:4a02::1`; veth `h4j2s 2001:db8:4a02::2/64` |

The service namespaces have no default route. They can reach only the service prefix through
the initial namespace, so a failed policy cannot leak experimental service traffic into the
production default. The ER-X service namespaces follow the same rule. In `h4j0`, the harness
records and restores `net.ipv6.conf.all.forwarding`, `net.ipv6.conf.h4j0u.forwarding` and
`net.ipv6.conf.all.seg6_enabled`, `net.ipv6.conf.h4j0u.seg6_enabled`, setting them to `1`
for the experiment; `h4j0` has no default route. The host initial namespace's forwarding sysctls are required for the
`vxlan900c -> h4j0h -> h4j0` hairpin. `net.ipv6.conf.all.forwarding=1` is a host-wide
switch: on this kernel it sets every device's forwarding value and purges RA-learned default
routes. The runbook records Jayne's default route, `accept_ra` and forwarding values,
verifies the default route after enabling, restores the sysctls and any purged default route
at teardown, and aborts if Jayne's production default cannot be preserved. This is a
production-affecting temporary change and is part of the authorization package.

The SRv6-ingress main table (the ER-X initial namespace and `h4j0` on Jayne) holds the
`/128` encap routes for the remote service hosts plus the `proto 99` decoy `/64`. The host
initial namespace on Jayne holds no service-prefix route at all. The decoy's discriminator is
a temporary SID installed **without** a `table`, so `End.DT6` uses the main table; that
self-test must deliver to the decoy. The real SIDs use tables 100/101 (200/201); the
qualified core confines `lookup_nexthop()` to the selected table and blackholes a miss, so an
empty service table must not deliver to the decoy. H3 measured this no-fallback behavior; the
decoy makes a main-table configuration error observable rather than silent.

## 6. Segment behaviors and checkpoint mapping

| Checkpoint | Path | Segment behavior | Observation points |
|---|---|---|---|
| H4-A | ER-X <-> Jayne underlay | none | overlay ingress/egress, ND, MTU, route tables |
| H4-B | ER-X svc 1/2 -> Jayne svc 1/2 | ER-X encap; Jayne `End.DT6` t200/t201 | ER-X overlay egress; Jayne `h4j0` ingress; Jayne service veth |
| H4-C | Jayne svc 1/2 -> ER-X svc 1/2 | Jayne encap; ER-X `End.DT6` t100/t101 | Jayne `h4j0` egress; ER-X overlay ingress; ER-X service veth |
| H4-D | Jayne svc 1 -> ER-X svc 1 (::13) | SRH `[ER-X End.X ::2, ER-X End.DT6 ::1]` | ER-X overlay ingress, ER-X End.X egress, Jayne return ingress, ER-X End.DT6 ingress |
| H4-E | both directions, service 1 vs service 2 | `End.DT6` tables 100/101 and 200/201 with overlapping prefix and main-table decoy | service veths; decoy receivers; table dumps |
| H4-F | both directions | withdrawal, unreachable, PTB/PMTUD | sender error queue, ICMPv6 capture, route cache |
| H4-G | local trusted/untrusted injection | boundary rules before the SID | mangle counters, ingress captures, receiver timeouts |

H4-D uses the ER-X `End.X` as the first segment. The packet arrives at the ER-X, `End.X`
forwards it to Jayne with `DA` advanced to the terminal SID and `SL` decremented; Jayne's
initial namespace routes the packet back to the ER-X because the terminal SID is in the
ER-X locator; the ER-X `End.DT6` terminates it. The DA/SL transitions are visible at the
ER-X overlay ingress and egress and at the Jayne return ingress. The End.X next hop is a
global address on the overlay (`2001:db8:9000::2`), not a link-local address; H3 used a
global next hop and the vendor `lookup_nexthop()` path has not been qualified for a
link-local `nh6`. ND resolution for the next hop is verified before the End.X test.

## 7. Security boundary

### 7.1 Threat model and trust assumption

The experimental domain is reachable from Jayne over the existing lab VXLAN. The boundary
must prevent:

- invocation of an experimental SID from a production, WAN or untrusted interface;
- invocation of an unauthorized SID from the trusted experimental path;
- invocation of an authorized SID from an unexpected source address;
- delivery of a decapsulated inner packet outside the intended service networks;
- SRH-less, fragmented or extension-header variants from bypassing the policy;
- leakage of experimental locator prefixes into production routing.

The trusted experimental path is the existing lab VXLAN interface on the ER-X and the
dedicated `h4j0` underlay veth on Jayne. No production interface is trusted for H4. The
VXLAN is not authenticated; the design restricts the accepted outer source to the expected
peer transfer/overlay address and requires the owner to confirm the single-peer assumption
in §3.1. This is a risk reduction, not peer authentication; the residual is recorded.

### 7.2 Effective enforcement point

SR-IV-B established that the outer encapsulated packet is not seen by the ordinary outer
`INPUT` or `FORWARD` hooks; the effective boundary is the mangle `PREROUTING` hook. The H4
model therefore uses mangle `PREROUTING` for the outer SID/locator policy and the filter
`FORWARD` hook for the decapsulated inner packet. The H4 documentation must not describe the
PREROUTING model as ordinary outer INPUT/FORWARD filtering.

### 7.3 ER-X boundary rule plan

A temporary chain `H4_BOUNDARY` is inserted first in mangle `PREROUTING`:

```
# Specific authorized SIDs, trusted ingress and expected peer source only
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-1>/128 -m comment --comment h4-allow-svc1 -j ACCEPT
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-3>/128 -m comment --comment h4-allow-svc2 -j ACCEPT
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-2>/128 -m comment --comment h4-allow-endx -j ACCEPT
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-4>/128 -m comment --comment h4-allow-unreach -j ACCEPT
# Any other ER-X locator address from the trusted path, or any locator from any other ingress
-A H4_BOUNDARY -i <overlay> -d <erx-locator> -m comment --comment h4-locator-drop -j DROP
-A H4_BOUNDARY ! -i <overlay> -d <erx-locator> -m comment --comment h4-untrusted-drop -j DROP
# The remote locator must never ingress at the ER-X
-A H4_BOUNDARY -d <jayne-locator> -m comment --comment h4-remote-locator-drop -j DROP
# Never cover the underlay endpoints with the experimental catch-all
-A H4_BOUNDARY -d <overlay-local>/128 -m comment --comment h4-underlay-local -j RETURN
-A H4_BOUNDARY -d <overlay-peer>/128 -m comment --comment h4-underlay-peer -j RETURN
# Service egress: the inner packet is visible only here, before seg6_input encapsulates it
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d ff00::/8 -m comment --comment h4-svc-mcast-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d fe80::/10
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4e01::/64 -j ACCEPT -m comment --comment h4-svc-ll-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d ff00::/8 -m comment --comment h4-svc-mcast-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d fe80::/10
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4e02::/64 -j ACCEPT -m comment --comment h4-svc-ll-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d ff00::/8 -m comment --comment h4-svc-mcast-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d fe80::/10
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4d00::/64 -j ACCEPT -m comment --comment h4-svc-ll-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4e1i -m comment --comment h4-svc-drop-h4e1i -j DROP
-A H4_BOUNDARY -i h4e2i -m comment --comment h4-svc-drop-h4e2i -j DROP
-A H4_BOUNDARY -i h4decoyi -m comment --comment h4-svc-drop-h4decoyi -j DROP
# Return traffic to the service prefix and the documentation catch-all
-A H4_BOUNDARY -d 2001:db8:4000::/64 -m comment --comment h4-service-return -j RETURN
-A H4_BOUNDARY -d 2001:db8::/32 -m comment --comment h4-doc-drop -j DROP
```

The specific `ACCEPT` terminates the H4 chain for authorized experimental SIDs; the vendor
`PREROUTING` hooks are intentionally not invoked for that traffic. This is limited to the
authorized SID/interface/source tuple. The underlay `RETURN` rules are defense in depth:
the experimental supernet must not contain an underlay or production address, and a
pre-install check enforces that.

A temporary chain `H4_INNER` is inserted first in filter `FORWARD`:

```
# Decapsulated inner traffic: only the service prefix to the matching service veth.
# The real decap ingress is the underlay (eth0/h4j0u), not the End.DT6 route anchor.
-A H4_INNER -i <underlay> -d 2001:db8:4000::/64 -o h4e1i -m comment --comment h4-inner-svc1 -j ACCEPT
-A H4_INNER -i <underlay> -d 2001:db8:4000::/64 -o h4e2i -m comment --comment h4-inner-svc2 -j ACCEPT
-A H4_INNER -i <underlay> -d 2001:db8:4000::/64 -o h4decoyi -m comment --comment h4-inner-decoy -j ACCEPT
# Outer experimental transit, if it is ever seen at FORWARD, stays inside the domain
-A H4_INNER -i <underlay> -d <erx-locator> -m comment --comment h4-inner-outer -j ACCEPT
-A H4_INNER -i <underlay> -d <jayne-locator> -m comment --comment h4-inner-outer-remote -j ACCEPT
-A H4_INNER -i <underlay> -m comment --comment h4-inner-drop -j DROP
# Service-egress policy lives in mangle PREROUTING above; FORWARD keeps the
# post-decap inbound policy and the untrusted local inject.
-A H4_INNER -i h4u0 -m comment --comment h4-untrusted-fwd -j DROP
```

The decoy accept is required for the main-table SID self-test: the self-test installs the
SID in table 254 (main), the main table routes the decapsulated packet to `h4decoyi`, and
the self-test must deliver before any H4-E negative is scored. Without that accept the decoy
would be unreachable and the negative would be vacuous. The `<overlay> -> h4u0` path is not
accepted; untrusted injection is dropped in mangle `PREROUTING`, and any other `h4u0`
traffic is dropped here.

The outer experimental transit rules are explicit accepts rather than a return to the
production chain; this avoids a fail-open path if the outer packet is ever seen at FORWARD.
The service-veth ingress rules are the second layer preventing a service namespace from
reaching a production destination. The service namespaces also have no default route.

The exact rule text, order, interface names, source addresses, counters and removal
sequence are part of the runbook and require separate authorization. The rules are added
with `ip6tables` directly; no EdgeOS configuration is committed and no commit hook or
persistence is installed.

The erratum from SR-IV-B is carried forward explicitly:

- `-m rt ! --rt-type 4` does not match SRH-less traffic on the SR-IV-B x86-64 4.14.54
  guest; SRH-presence negation is not expressible with the stock matcher. The physical run
  re-checks the matcher availability; the model does not depend on it.
- An SRH-less packet to an authorized SID is accepted by the specific allow and processed
  by `End.DT6`. H4 records this as a known limitation; the allowlist is SID-plus-ingress-plus-
  source, not SRH-presence. H4-G PASS criteria distinguish this recorded behavior from a
  boundary failure (see §7.6).
- Destination Options forms may be delivered; a Hop-by-Hop header before the SRH is dropped
  by the native first forwarding router, not by the H4 firewall. H4 records the behavior
  without claiming a firewall bypass.
- Sender-fragmented encapsulated datagrams are covered by the destination/ingress rules.
  A true outer non-first-fragment case remains a documented limitation.
- The inner `FORWARD` policy is effective and counter-verified; the outer `FORWARD` chain
  does not see the ordinary outer packet.
- `-m comment` is required for readable counters. It is present in the EdgeOS rootfs and
  the Malta netfilter build; the physical preflight checks it. If it is unavailable, the
  runbook falls back to line-number counters and does not proceed on comments alone.

### 7.4 Jayne boundary

The modern endpoint's boundary rules live in `h4j0` and its service namespaces. The host
initial namespace has no SRv6 state and no new firewall rules; it only forwards outer IPv6
on two documentation-prefix routes, with the host forwarding sysctls recorded, set for the
hairpin and restored. The `h4j0` rules mirror the ER-X model with
`-i h4j0u -s <erx-overlay>/128`, the `h4j1i`/`h4j2i` inner rules and the
`h4decoyi` decoy; `h4j0` also has the service-veth ingress drop rules so a local service
packet cannot reach the host initial namespace's production default. A local untrusted
namespace `h4u` (on the ER-X) and a spoofed-source injection path are used for negative
controls. No test packet is sent into a production network.

### 7.5 Namespace containment and production-firewall authorization

- **Jayne:** the SRv6 state, service tables, inner policy and the untrusted test are
  confined to `h4j0`/service namespaces. The host initial namespace carries two
  experimental documentation-prefix routes, the `h4j0` veth and a temporary `H4_HOSTFWD`
  filter chain; the production `FORWARD` policy is DROP (Docker/tailscale), so these
  prefix-scoped accepts are a production-firewall change requiring separate authorization.
  Enabling host forwarding is host-wide and is recorded, verified and restored. The
  preflight verifies that the experimental locator routes resolve to the lab overlay/
  experimental veth, not to a production interface; it does not claim that production
  interfaces cannot send to the documentation prefixes, because the two locator routes live
  in the host main table. The `h4j0` source/ingress policy, the `H4_HOSTFWD` chain and the
  ER-X boundary are the controls.
- **ER-X:** no. The module, the existing lab VXLAN and the SID routes are in the initial
  namespace; moving the VXLAN would change existing state. The temporary mangle/filter
  rules therefore touch the production firewall tables, even though they match only
  experimental prefixes, interfaces and the expected peer source. The `all.seg6_enabled=1`
  change is the global gate and is included in the same authorization. The kernel takes the
  minimum of the all and device values, so an interface whose own value is 0 still drops
  SRH; the preflight captures every interface's value and records that all are 0 except the
  overlay. The value is restored at teardown; the `H4_BOUNDARY` locator/source drop is the
  only H4 scoping control. This is the explicit reason for the separate firewall/security
  authorization in the runbook. If that authorization is refused, H4 cannot proceed with the
  selected transport; the §3.1 fallback does not remove this requirement.

### 7.6 H4-G pass criteria

| Case | Expected | PASS criterion |
|---|---|---|
| Trusted SRH-bearing to authorized SID | delivered | receiver + allow counter + outer/inner capture |
| Trusted SRH-less to authorized SID | delivered (recorded limitation) | receiver + allow counter; recorded as model limitation, not a boundary failure |
| Trusted SRH-bearing to unauthorized locator SID | dropped | locator-drop counter + no receiver + no decap |
| Trusted SRH-less to unauthorized locator SID | dropped | locator-drop counter + no receiver |
| Untrusted SRH-bearing to authorized SID | dropped | untrusted-drop counter + no receiver |
| Untrusted SRH-less to authorized SID | dropped | untrusted-drop counter + no receiver |
| Spoofed-source to authorized SID from the trusted path | dropped | locator-drop counter + no receiver |
| Sender-fragmented authorized SID from trusted | delivered | both fragments counted; receiver gets 1800 bytes |
| Sender-fragmented unauthorized SID from trusted | dropped | both fragments hit the locator drop |
| Destination Options before SRH | recorded | behavior and counter recorded; delivered or dropped by the native stack |
| Hop-by-Hop before SRH | recorded | native `Ip6InHdrErrors`; no firewall counter; no bypass claimed |
| Inner permitted destination | delivered | inner FORWARD counter |
| Inner unpermitted destination | dropped | inner drop counter + no receiver |

SRH-presence negation is not a PASS criterion. The boundary PASS is the SID/ingress/source
allowlist plus the inner policy; the SRH-less authorized delivery is a documented residual.

### 7.7 Stock-core validator residual

The module inserts the stock 4.14.54 SEG6 core. H4 is the first phase to expose that core
to packets from another system. The post-release validator and extension-header gaps
documented in the SR-IV-B and SR-IV records are therefore directly relevant to H4 and are
not removed by the isolated topology. The residual remains unwaived. The authorization gate
must contain an explicit owner acknowledgement that H4 exercises active SRv6 service with
the unwaived residual; H4 acceptance does not constitute a security waiver.

## 8. Off-device rehearsal

### 8.1 Reused harnesses

- **H3 Malta harness:** the disposable 4.14.54 Malta guest, the exact EdgeOS `ip` binary,
  the static MIPS test tools, the initramfs builder and the normal-removal flow.
- **SR-III-C connected harness:** the QEMU tap/bridge link and the host-side modern
  namespace with native 6.8 SRv6, driven over a TCP serial console.

Only the topology changes: the legacy guest has one underlay interface and two service
namespaces; the host has one experimental namespace (`h4j0`) and two service namespaces.
The tap terminates in the **host initial namespace** on a dedicated bridge, and the host
initial namespace has the two experimental routes and the veth to `h4j0`. This models the
physical Jayne hairpin (`h4j0` -> host initial namespace -> existing overlay) and exercises
the two-route model; the tap is not placed inside `h4j0`.

### 8.2 Exact vendor artifact and Malta kernel

The vendor candidate is present locally and matches SHA-256 `25488f45…`, 19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`. The Malta kernel has
`CONFIG_MODVERSIONS` and `CONFIG_MODULE_SIG` disabled, and the vendor module imports only
core symbols.

The rehearsal uses a **separate H4 build tree** (`.work/h4/linux-malta-ubnt`), copied from
the H3 Malta reference tree; the H3 artifacts and hashes are not overwritten. The H4 build
starts from the H3 Malta reference configuration (which is derived from the vendor
`4.14.54-UBNT.config` and adapted for Malta) and changes only:

- `CONFIG_LOCALVERSION="-UBNT"`;
- `CONFIG_LOCALVERSION_AUTO=n`.

The config diff, the config hash, the new `vmlinux`, the new `ipv6.ko`, the exact vendor
module and the new initramfs are recorded in `manifests/h4/rehearsal.json`. The guest boots
with `uname -r` exactly `4.14.54-UBNT`; `modinfo` vermagic must match the candidate string;
`insmod` must return 0 without `--force`; the module must appear with refcount 0; and
`rmmod` must return 0. If the exact artifact is rejected, the rehearsal stops, records the
reason and falls back to the previously qualified H3 Malta reference build. Loading is
never forced. The physical run always uses the exact artifact.

### 8.3 Boundary rehearsal

The Malta kernel builds the IPv6 netfilter modules (`CONFIG_IP6_NF_IPTABLES=m`,
`CONFIG_IP6_NF_MANGLE=m`, `CONFIG_IP6_NF_FILTER=m`, `CONFIG_NETFILTER_XT_MATCH_COMMENT=m`)
and the EdgeOS rootfs provides the exact MIPS `ip6tables` (`xtables-multi`). The H4 initramfs
includes the required netfilter modules and the EdgeOS `ip6tables` runtime, so H4-G is
rehearsed on the **MIPS 4.14.54 guest with the exact EdgeOS userspace**, not only on the
x86-64 netfilter guest. If a required module or library is missing, the rehearsal records
the exact gap and runs the rule-semantics cases in the existing x86-64 netfilter guest; the
limitation is recorded and the physical run still uses the ER-X `ip6tables`. The MIPS
guest is the primary boundary rehearsal.

### 8.4 Rehearsal sequence

The orchestrator drives the same logical steps on both sides:

1. create the legacy namespaces, service networks, SIDs, tables, routes, decoy and
   temporary boundary rules;
2. create `h4j0`, the modern service namespaces, SIDs, tables, routes and boundary rules;
3. H4-A underlay: bidirectional ICMPv6, ND, MTU, route checks and peer-source checks;
4. H4-B: ER-X-to-Jayne UDP and TCP with outer/inner captures;
5. H4-C: Jayne-to-ER-X UDP and TCP with selected-table evidence;
6. H4-D: multi-segment `[End.X, End.DT6]` with DA/SL transitions;
7. H4-E: overlapping-prefix selection, empty table with decoy, unreachable table,
   cross-service negatives;
8. H4-F: withdrawal, failure, restoration, recovery, ICMPv6 unreachable, PTB and PMTUD
   within the §3.2 MTU budget;
9. H4-G: trusted/untrusted, SRH-bearing/SRH-less, spoofed source, fragments, extension
   headers and inner policy with counters;
10. teardown, normal module removal, namespace/route cleanup, firewall-rule restoration and
    host-state verification.

After every checkpoint the orchestrator verifies that the `H4_BOUNDARY` and `H4_INNER`
chains still exist, that their jump is at position 1, that their rule-set hash matches the
installed hash, and that the vendor mangle hooks are otherwise unchanged. A missing or
reordered rule aborts the experiment.

An abort drill forces a failure at a selected checkpoint, confirms that the orchestrator
stops, preserves evidence and performs the normal cleanup path. A second run exercises the
normal path. The rehearsal is not a substitute for the physical run: Malta is not MT7621,
the QEMU link is not the VXLAN underlay, and the production observer/invariant checks do
not exist off-device.

## 8.5 Rehearsal findings (2026-12-01)

The off-device rehearsal now **passes**; the H4-R1 root cause was a harness
policy-placement defect, not an SRv6 implementation defect. The candidate is unchanged.

- The exact vendor artifact cannot load on the Malta reference kernel: the `-UBNT`
  localversion rebuild matches the vermagic, but the loader rejects the artifact with
  `relocation overflow`. Loading is never forced. The H3-qualified Malta reference module
  is used for the rehearsal; the physical run must use the exact artifact.
- The qualified iproute2 rejects the route `src` attribute with `Invalid source address`.
  The harness uses the H3-qualified `ip sr tunsrc set <overlay>` and records/restores the
  prior value. The route tables above show the intended source, not a literal `src`.
- The `End.DT6` anchor is a dedicated experimental veth (`h4a0`) with `seg6_enabled=1`;
  `seg6_enabled` is set on every experimental device. The post-decap inner chain is
  anchored on the real ingress (`eth0`/`h4j0u`), not `h4a0`.
- The kernel marks seg6 `ENCAP` lwtunnels with `LWTUNNEL_STATE_INPUT_REDIRECT`; a forwarded
  service packet is encapsulated by `seg6_input()` before `FORWARD`. The service-egress
  policy is therefore in mangle `PREROUTING` (with ND/MLD/link-local allowances), and
  `FORWARD` carries only the post-decap inbound policy.
- Two hardened full runs pass at **98 pass / 0 fail / 4 classified observations** each,
  plus 12 repeated H4-F checkpoints at **184 pass / 0 fail (180 H4-F records plus 4
  teardown records)**. The observations are two raw-injection `UNSUPPORTED` tool
  limitations, one `NATIVE_REJECTION` and one `NOT_QUALIFIED` extension-header case; none
  is a security PASS. The kernel-generated H4-B/H4-C/H4-D paths are the positive controls.
  The original negative-receiver flake is preserved and reproduced with a deliberately
  delayed receiver start; the readiness/output residual is resolved.
- The physical authorization gate is **prepared and awaiting owner authorization**;
  physical execution is not authorized.

## 9. Physical runbook outline

The committed runbook contains:

- the selected transport, the §3.1 fallback decision and the single-peer assumption;
- the exact temporary interface mutations;
- staging and hash verification of the exact candidate and harness;
- P0-style read-only baseline: target identity, module absence, taint, resources, no
  conflicting routes/namespaces, owner/observer/window, recovery package;
- ER-X `ip6tables` availability, mangle/filter/raw accessibility and numeric `proto 99`
  parsing; `all.seg6_enabled` and host-forwarding sysctl baselines; boundary chain/jump
  presence;
- the exact experimental route, SID, table, sysctl and firewall commands;
- the source-address, neighbor and underlay-supernet pre-install checks;
- the maximum duration, packet limits and per-command timeouts;
- monitoring: dmesg, memory, load, module references, BGP state, VXLAN state, management
  reachability, boundary-rule presence and an independent observer;
- abort conditions and the preserve-evidence path;
- teardown, normal removal, invariant comparison and private-log preservation;
- the authorization checkboxes, including separate approval of the temporary production
  firewall rules, the shared-overlay/single-peer assumption and the unwaived stock-core
  residual.

No physical command is executed during preparation.

## 10. Evidence and manifests

Publication-safe evidence is limited to documentation-prefix topology, synthetic packet
captures, decoded SRH/SID transitions, counters, invariant summaries and cleanup results.
Private underlay addresses, link-local neighbors, production VLANs, router credentials and
raw production captures stay outside Git.

Planned artifacts:

- `docs/phase-h4/README.md`, `topology.md`, `security-boundary.md`, `rehearsal.md`,
  `runbook.md`, `results.md`;
- `manifests/h4/candidate.json`, `gates.json`, `rehearsal.json`, `README.md`;
- `test/h4/` harness and `scripts/h4/` runners;
- `scripts/ci/check-h4-manifests.py` and a `make check` gate.

## 11. Risks and limitations

- The exact vendor artifact's Malta load depends on a kernel rebuild with matching
  localversion; if it fails, the H3 reference-module fallback applies and the limitation is
  recorded.
- The existing lab VXLAN is shared lab infrastructure. The owner must confirm the
  single-peer assumption and that no concurrent experiment uses it; H4 does not change its
  configuration.
- The VXLAN is not authenticated; the source restriction is risk reduction, not peer
  authentication.
- The ER-X boundary requires temporary rules in the production firewall tables. This is
  the main authorization risk; without it, the selected transport cannot be safely used.
- The stock-core validator residual is directly exercised; no waiver is claimed.
- Malta and the QEMU link do not prove MT7621 hardware behavior, switch interaction,
  offload or timing.
- H4 does not establish production readiness, general standards compliance, compressed-SID
  support, hardware acceleration or multi-tenant VRF isolation.
