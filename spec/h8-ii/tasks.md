# H8-II — Real Kubernetes service fabric and PMTUD qualification

Status: **EXECUTING OFF-DEVICE FROM `36b2033`.** The external D2
`RECOVERY_REQUIRED` guard remains binding; no physical ER-X mutation.
No production Kubernetes, routing or public service is touched.

## Scope and constraints

- The fabric is strictly IPv6-only: no dual-stack dependency, IPv4
  fallback, NAT64 or DNS64 in the data plane.
- Use the `jayne` host and disposable containers/kind clusters.
- Reuse the H8 topology, FRR 10.7.1 configuration and Cilium 1.20.3
  environment where they apply. The H8 Cilium result was a global-table
  BGP advertisement/import; the VRF peer, real LoadBalancer datapath and
  return path are new H8-II work.
- Preserve the H8 53/54 result. Its sole failing assertion is
  `the ICMPv6 Packet Too Big path is observed`. H8-II investigates
  whether that is a kernel/LWT defect, a capture/harness error or a
  configuration error; the scope statement does not pre-decide it.

## Requirements

- **R1 evidence reconciliation** — account for the exact 53/54 failing
  assertion; preserve the result.
- **R2 one real Cilium service datapath** — one disposable IPv6-only
  Kubernetes cluster and one remote consumer. Demonstrate Cilium LB IPAM
  VIP allocation, Cilium BGP advertisement, site-PE import into the
  service VRF, next-hop resolution, local Cilium delivery, backend
  reception/response, VPNv6 export with a service SID, remote PE
  import, dynamic SRv6 encapsulation, remote application delivery and
  return forwarding. No manually installed remote PE service route may
  substitute for dynamically learned reachability. Client-side steering
  routes and return-prefix export are explicitly in scope and are not
  the prohibited remote service route.
- **R3 packet trace and source behavior** — trace the remote PE,
  underlay, local PE, Cilium node and backend; record Cilium's actual
  load-balancing/translation mode (`bpf.masquerade`,
  `externalTrafficPolicy`, kube-proxy mode) and source-address behavior.
  Do not assume source preservation. Provision the return prefix from
  the measured behavior: pod CIDR if the pod source is preserved, the
  node/site prefix if Cilium masquerades.
- **R4 two actual Kubernetes sites** — two disposable IPv6-only
  clusters on separate site networks, each with its own Cilium BGP
  speaker and site PE; bidirectional inter-site application
  connectivity; separate locator and service reachability; explicit
  import-side policies and service-prefix allowlists (no export-side
  route-map because a permit-only form suppressed advertisements in
  this FRR build); no default/management/unrelated routes. Client-side
  steering and return-prefix export/import are defined per site. Test
  two isolated service domains/overlapping prefixes where feasible in
  separate PE VRFs; do not claim multi-tenant Kubernetes isolation from
  that stand-in routing test alone.
- **R5 lifecycle and convergence** — service creation/VIP, backend
  readiness, advertisement, remote import, connectivity, backend
  removal/replacement, service deletion, BGP withdrawal,
  encapsulation-route disappearance, non-delivery, restoration,
  Cilium BGP restart, PE `bgpd` restart and locator withdrawal
  independent of service withdrawal. Account for
  `externalTrafficPolicy`, endpoint availability, graceful restart and
  the actual advertisement configuration; do not assume last-backend
  removal withdraws the VIP. Use service deletion as the deterministic
  withdrawal control and test endpoint-driven behavior separately.
  Measure convergence intervals without claiming guarantees.
- **R6 PMTUD root cause** — reproduce independently of Cilium. Record
  application payload, inner/outer IPv6 lengths, actual SRH overhead,
  interface/route/cached MTUs, tunnel overhead, socket PMTUD settings
  and GSO/GRO. Use controlled MTU changes; test condition A
  (encapsulation exceeds the ingress PE egress MTU) and condition B (a
  downstream transit link is smaller). Trace ICMPv6 PTB generation,
  delivery, tunnel-headend processing and sender notification/PMTU
  adaptation, including VRF lookup/source/firewall/LWT behavior.
  Determine the first failing transition; distinguish a kernel defect
  from capture/harness/config error.
- **R7 application MTU qualification** — delivery below the effective
  inner MTU, boundary-size handling, oversized disposition, PTB or
  source-visible PMTU behavior, TCP recovery/sustained transfer, UDP,
  recovery after underlay MTU reduction, bidirectional operation and
  isolation preservation. Use meaningful transfers, not only small
  ping/UDP probes. Include a check of the real Cilium node's pod/service
  MTU contract and ICMPv6 PTB treatment; do not classify a Cilium-side
  policy/CT drop as a kernel defect. A conservative service MTU may be
  documented as a deployment constraint; MSS clamping or smaller pod
  MTUs alone are not proof of working IPv6 PMTUD. Record FAIL if the
  underlay-reduction recovery does not work.
- **R8 ER-X role** — do not make the ER-X a prerequisite. Preserve
  static native SRv6, dynamic locator reachability on the previous
  baseline, classic `End`/`End.X`/`End.DT6`, and the physical H7-P
  dynamic global-table forwarding/restart FAIL. Prepare optional
  legacy/selective integration only for later physical qualification;
  no VRF backport or kernel replacement.
- **R9 reproducibility** — reusable Kubernetes manifests, FRR
  configuration templates, topology definitions and executable
  qualification tests; separate site-local Cilium, service PE,
  inter-site underlay, locator, VPN export/import policy, MTU contract
  and security/isolation layers. Pin versions; avoid a custom
  controller unless a concrete limitation requires one.
- **R10 publication** — extend the existing H8 evidence structure with
  a separate `manifests/h8-ii/` verdict manifest and checker so the
  historical H8 53/54 and `full_service_path: NOT_TESTED` records stay
  intact. Publish real Cilium-to-remote-application delivery, two-site
  connectivity, lifecycle/withdrawal, isolation, PMTUD root cause and
  MTU qualification, with independent verdicts for control plane, data
  plane, application recovery, PMTUD and isolation. Run `make check`,
  publication audit and applicable CI; commit, audit the commit and
  push without force. Keep the 0.2.0 preparation intact; no release,
  tag, merge, physical mutation, production deployment or security
  waiver.

## Design

### Site networks and Cilium management

- Site A network: `2001:db8:e7a1::/64`; site B: `2001:db8:e7b1::/64`;
  underlay: `2001:db8:ff::/64`. Pod CIDRs are `2001:db8:e7a2::/64`
  (site A) and `2001:db8:e7b2::/64` (site B); service CIDRs are
  `2001:db8:e7f1::/112` and `2001:db8:e7f2::/112`. Docker networks are
  created with the site subnets and selected per kind cluster via
  `KIND_EXPERIMENTAL_DOCKER_NETWORK`; kind `podSubnet`/`serviceSubnet`
  are pinned to these values. No new ULA address space is introduced.
- The kind node is `2001:db8:e7a1::2` (site A) / `2001:db8:e7b1::2`
  (site B); the site PE's VRF interface is `2001:db8:e7a1::100` /
  `2001:db8:e7b1::100`. The PE interface is enslaved to `vrf10`; the
  node's interface remains global.
- Cilium is installed with explicit `devices=eth0` and
  `directRoutingDevice=eth0` so VIP traffic arriving on the kind/site
  interface is load-balanced. The site PE's VRF interface is on the
  same L2; Cilium BGP peers to it.
- Cilium is installed with `ipv4.enabled=false`, `ipv6.enabled=true`,
  `ipam.mode=kubernetes`, `routingMode=native`,
  `ipv6NativeRoutingCIDR` = the cluster pod CIDR,
  `bgpControlPlane.enabled=true`.

### One-cluster datapath

```text
kind cluster A (Cilium 1.20.3, IPv6-only)
  node 2001:db8:e7a1::2, Cilium BGP AS 65100, VIP 2001:db8:500::/128
        | site network 2001:db8:e7a1::/64
  GWA (PE, FRR 10.7.1): VRF red on the site network, locator 2001:db8:a1::/64
        | underlay 2001:db8:ff::/64
  GWB (PE): locator 2001:db8:b1::/64, VRF red with consumer 2001:db8:200::1
```

- GWA's VRF red peers with Cilium (AS 65100 -> 65001), learns the VIP
  via BGP, originates it with `network VIP` and network import-check
  enabled, sets `rd vpn export`, `rt vpn export/import`, `export vpn`,
  `import vpn` and `sid vpn export auto`, and exports it into VPNv6.
- GWB's VPNv6 import prefix filter admits only the authorized VIP;
  GWB imports it, installs a dynamic `encap seg6` route to GWA's SID,
  and the consumer reaches the VIP. The consumer prefix is exported by
  GWB with its own SID and imported by GWA for the return path.
- Return-path behavior is measured. If Cilium masquerades the
  LoadBalancer flow to the node/site address, the site prefix is
  exported/imported; if the pod source is preserved,
  `2001:db8:e7a2::/64` is exported/imported. The node's route to the
  remote consumer/VIP is a
  client-side steering route; it is not a manually installed remote PE
  service route. The only static locator routes are underlay
  reachability, as in H8.
- No manual remote PE `encap seg6` route is installed for the service.

### Two clusters

Two kind clusters on separate site networks, each with its own PE and
Cilium BGP speaker; PEs share the underlay and exchange VPNv6. Client
pods use either host-network node addresses or pod addresses, with the
measured return prefix exported/imported. Each client node gets a
client-side steering route to the remote VIP.
- Site A's VIP is `2001:db8:500::/128`; site B's is
  `2001:db8:501::/128`, each allocated from its own site LB pool
  (`2001:db8:500::/64`, `2001:db8:501::/64`). A client at one site gets
  a steering route to the *remote* site's VIP; reusing one VIP would
  make it a local address and invalidate the test.
- Red RTs `65001:100`/`65002:100`; each red VRF (`vrf10`) imports the
  other's red RT for bidirectional connectivity.
- Blue RTs `65001:200`/`65002:200`; the blue VRFs (`vrf20`) never import red, so
  overlapping prefixes and cross-domain non-delivery are tested in
  separate PE VRFs. Because a kind client is not attached to a PE VRF,
  this is a PE-level routing-context test, not a multi-tenant
  Kubernetes isolation claim.
- Explicit import-side prefix filters admit only the authorized VIPs
  and client return prefixes; decoys and unrelated/default routes are
  rejected. An export-side route-map is not used because the
  permit-only form suppressed advertisements in this FRR build.

### PMTUD

A focused two-PE + transit-node lab, independent of Cilium, with
controlled MTUs. Condition A: oversized encapsulation at the headend
(encapsulation exceeds the ingress PE egress MTU). Condition B: a
downstream transit link is smaller than the encapsulated packet.
Captures, socket PMTUD options, route/cached MTU and LWT/VRF state
identify the first failing transition. The qualification stage adds the
real Cilium node's pod/service MTU and ICMPv6 treatment, but the
root-cause lab remains independent.

## Tasks and gates

- **T1 spec** — this ledger; `/review` finds no blocking planning error.
- **T2 one-cluster datapath** — `scripts/h8/cilium_datapath.py`;
  evidence. Gate: VIP/LB IPAM, advertisement, PE import, dynamic
  encapsulation, TCP+UDP backend reception/response, return path,
  packet trace and source behavior; no manual remote PE service route.
- **T3 two-site** — extend the lab to two clusters; evidence. Gate:
  bidirectional application connectivity, explicit import policies,
  cross-domain non-delivery/decoy rejection, separate locator/service,
  and the PE-level (not multi-tenant) isolation boundary.
- **T4 lifecycle** — execute creation, backend removal/replacement,
  deletion, restoration, Cilium BGP restart, PE restart and locator
  withdrawal; record timings and endpoint-policy behavior. Gate:
  deterministic deletion withdrawal and non-delivery, restoration, and
  a recorded interval for each transition; endpoint-driven behavior
  reported separately.
- **T5 PMTUD** — `scripts/h8/pmtud_lab.py`; evidence. Gate: exact
  sizes/MTUs, conditions A/B, PTB trace, first failing transition and
  defect-vs-harness classification.
- **T6 MTU qualification** — application-level TCP/UDP transfers,
  boundary, oversized disposition, underlay MTU reduction, recovery and
  isolation. Gate: each check has a recorded PASS/FAIL; a failure after
  underlay reduction is a valid FAIL, not a omitted result.
- **T7 ER-X/reproducibility** — preserve the capability matrix and
  FAILs; add optional legacy/selective integration notes and reusable
  manifests/configs. Gate: no promotion of stand-in/off-device results.
- **T8 publication** — results/evidence, separate H8-II verdict
  manifest/checker, `make check`, publication audit, `/review`, CI,
  commit and push without force. Register
  `scripts/ci/check-h8-ii-manifests.py` in the Makefile `check` target.
  Add `manifests/h8-ii/`, `docs/phase-h8-ii/` and `spec/h8-ii/` to
  `TEST_IPV6_PREFIXES` if any lab ULA/Docker address appears; the
  planned 2001:db8 pinning avoids new ULA space. Publication order:
  commit locally, audit the commit, amend if needed, push only a clean
  commit. Keep the historical H8 manifest/checker unchanged.

## Out of scope

Production Kubernetes/routing; physical ER-X mutations under D2; VRF
backport or kernel replacement; tag/release/merge; security waiver;
multi-tenant Kubernetes isolation claimed from a stand-in routing test.
