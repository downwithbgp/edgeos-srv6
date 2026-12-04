# H8 results — IPv6-only two-site SRv6 service fabric

Status: **EXECUTED OFF-DEVICE. CORE FABRIC 53/54; CILIUM
ADVERTISEMENT/IMPORT PASS; FULL CILIUM SERVICE PATH NOT_TESTED;
MTU/PMTUD PARTIAL.** No production cluster, public exposure or physical
ER-X mutation.

## 1. Verdict table

| # | Area | Verdict | Evidence |
|---|---|---|---|
| 1 | Modern Linux gateways with full VPNv6 isolation | **PASS** | VRF red/blue, per-VRF End.DT6 SIDs, VPNv6 import/export, TCP/UDP delivery |
| 2 | Cluster/site-gateway service-prefix import | **PASS** | GWA learns `2001:db8:100::/64` and `2001:db8:101::/64`; GWB imports the authorized VPNv6 routes |
| 3 | Explicit export/import policy | **PASS** | Authorized prefixes observed at GWB; live decoy `2001:db8:dead::/64` present at GWA but rejected at GWB's VPNv6 import filter |
| 4 | SRv6 service SID advertisement | **PASS** | GWA VPNv6 RIB carries the service SID; GWB shows `Remote SID` and installs the encapsulation |
| 5 | Dynamic remote encapsulation | **PASS** | GWB `encap seg6 ... proto bgp` for red and blue with the matching GWA SID |
| 6 | Inter-site IPv6 service delivery | **PASS** | Red and blue UDP and TCP delivery with return traffic |
| 7 | Service withdrawal and recovery | **PASS** | Speaker withdrawal removes GWA VRF RIB, GWB VPNv6 route and GWB encapsulation, with non-delivery; restoration recovers |
| 8 | BGP control-plane restart recovery | **PASS** | GWA and GWB `bgpd` restart; session, SID and encapsulation return; delivery recovers |
| 9 | Separation of locator and service reachability | **PASS** | VPNv6 session and service route remain when the locator route is withdrawn; delivery fails; restoration recovers |
| 10 | Destination containment | **PASS** | Decoy rejection, red/blue cross-VRF non-delivery with paired positives, no global-table fallback |
| 11 | MTU and PMTUD | **PARTIAL** | 64-byte overhead measured; oversized DF payload dropped; fitting payload delivered; ICMPv6 PTB not observed |
| 12 | Global-table vs VRF deployment models | **PASS** | Global service delivered in the global table; red/blue isolated; no tenant isolation in the global model |
| 13 | Ordinary IPv6 BGP advertisement from Cilium | **PASS** (advertisement/import only) | Cilium 1.20.3 advertised `2001:db8:500::/128`; GWA session established and selected it |
| 14 | Cilium full service-data path through SRv6 | **NOT_TESTED** | Next increment; the core fabric uses the FRR stand-in |
| 15 | ER-X selective participation | **Evaluated with provenance** | Global-table classic endpoint/transit only; no VPNv6/VRF termination; dynamic global-table service not physically qualified |

Core fabric execution: **53 PASS / 1 FAIL** out of 54 checks. The one
FAIL is the PTB observation in area 11; the oversized-drop and
fitting-delivery checks passed.

## 2. Core fabric detail

Topology: GWA and GWB on a common IPv6 underlay; speaker red and speaker
blue own the service `/64`s and are separated from the gateway VRF
transit subnets; red/blue customer hosts are namespaces behind GWB; the
global service host is a namespace behind GWA's global table; the
legacy-envelope participant is attached to GWA's global table.

Key executed findings:

- The new H8 control-plane hop — a BGP-learned prefix in a VRF exported
  into VPNv6 — worked with network import-check enabled. The speaker
  withdrawal removed the GWA VRF RIB route, the GWB VPNv6 route and the
  GWB encapsulation, and produced non-delivery; this is the mandatory
  discriminating check (not a locally authored `network` statement).
- The decoy prefix was live in the speaker and GWA VRF but absent at
  GWB; the decoy rejection is at GWB's `address-family ipv6 vpn`
  import filter. An export-side route-map was not used because a
  permit-only route-map suppressed advertisements in this FRR build.
- The locator is reached by static underlay routes, not by a
  SID-exporting BGP `network` statement. Withdrawing the locator route
  leaves the VPNv6 session and service route intact but delivery fails
  until the locator is restored.
- The legacy-envelope participant installed only classic global-table
  `End.DT6` and `End.X`; it delivered a global-table service but has no
  VRF and no route for the red VRF service. This is a host-container
  emulation of the ER-X envelope, not a physical ER-X run.

## 3. MTU/PMTUD limitation

- Measured one-SID SRv6 overhead: **64 bytes** (outer IPv6 + SRH + SID).
- A 1400-byte DF ICMPv6 payload was transmitted but not delivered.
- A 1200-byte DF payload delivered with a reply.
- No ICMPv6 Packet Too Big was observed on the client namespace, the
  GWB VRF interface, or the GWB/GWA underlay, and no outer packet was
  captured for the oversized probe. The oversized packet appears to be
  dropped before/at the SRv6 encap path without a PTB.
- The MTU/PMTUD verdict is therefore **PARTIAL**, not a pass. A future
  increment should determine whether this is a kernel/encap-route MTU
  reporting issue or the expected behavior of this topology.

## 4. Cilium advertisement/import

A disposable IPv6-only kind cluster ran Cilium 1.20.3 with the BGP
control plane. Cilium allocated `2001:db8:500::` from an IPv6
LoadBalancer pool and advertised `2001:db8:500::/128` to the gateway.
The gateway's BGP session established (Cilium AS 65100 -> gateway AS
65001), and its RIB selected the prefix with the kind node as next hop.
Cilium logged `Peer Up` and the BGP control-plane startup.

This is a real Cilium advertisement/import PASS. It is **not** a full
Cilium service-path qualification: the service had no backend, and the
prefix was not carried through the SRv6 VPNv6 fabric in this attempt.
The FRR stand-in in the core lab is separately labelled and is not
reported as a Cilium result.

## 5. ER-X selective participation

The evaluation uses the per-capability provenance in
[`capability-matrix.md`](capability-matrix.md). In summary:

- The ER-X can be a static/global-table `End`/`End.X`/classic
  `End.DT6` endpoint or transit within the H6-P3 demonstrated envelope.
- It cannot terminate VPNv6/VRF services; the frozen kernel has no
  `NET_VRF`/`End.DT46`.
- The dynamic global-table service was not physically forwarded by the
  ER-X (H7-P 45/55: allocation/advertisement/containment passed;
  TCP/UDP forwarding and restart recovery failed).
- Transit for a dynamic global-table service was not physically
  demonstrated; the network-script legacy run is QEMU/host-container
  evidence only.
- No physical ER-X mutation was performed while D2 recovery is active.

## 6. Assignment traceability

| Assignment evaluation item | Result |
|---|---|
| Ordinary IPv6 BGP service-prefix advertisements from Cilium | PASS (advertisement/import only) |
| Site-gateway service-prefix import | PASS |
| Explicit export policy | PASS (import-side decoy rejection; authorized positive) |
| SRv6 service SID advertisement | PASS |
| Dynamic remote encapsulation | PASS |
| Inter-site IPv6 service delivery | PASS (TCP/UDP) |
| Service withdrawal and recovery | PASS |
| Separation of locator and service reachability | PASS |
| Destination containment | PASS |
| MTU and PMTUD | PARTIAL (PTB not observed) |
| Global-table vs VRF-based deployment | PASS (behavioral comparison) |
| Modern Linux gateways for full VPNv6 isolation | PASS |
| ER-X as selective participant | Evaluated with provenance; no physical mutation |
| Full Cilium service data path | NOT_TESTED |

## 7. Limitations and boundaries

- The two "sites" are two containers on one host kernel; this is not a
  real failure domain, WAN path or HA test.
- The Cilium cluster was disposable and had no service backend; only
  the advertisement/import was tested.
- The legacy participant is an emulation of the demonstrated ER-X
  envelope, not a physical ER-X run. The physical ER-X was not
  contacted.
- MTU/PMTUD is PARTIAL; no PTB was observed.
- No performance, scale, multi-tenant production or security claim.
- No IPv4/NAT64/DNS64 in the fabric data plane. Management-plane IPv4
  was used for image pulls/registry access and is recorded as such; the
  public IPv4 router ID in the Cilium log was redacted.
- No tag, release, merge, production deployment or security waiver.

## 8. Evidence

- Core fabric 53/54: [`../../manifests/h8/evidence/h8-fabric-lab.log`](../../manifests/h8/evidence/h8-fabric-lab.log)
- Cilium advertisement/import: [`../../manifests/h8/evidence/h8-cilium-lab.log`](../../manifests/h8/evidence/h8-cilium-lab.log)
- Machine-checked verdicts: [`../../manifests/h8/verdicts.json`](../../manifests/h8/verdicts.json)
- Cilium attempt record: [`cilium-attempt.md`](cilium-attempt.md)
- Capability/provenance matrix: [`capability-matrix.md`](capability-matrix.md)
