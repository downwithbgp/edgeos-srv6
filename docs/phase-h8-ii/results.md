# H8-II results — real Cilium datapath and PMTUD root cause

Status: **FIRST INCREMENT EXECUTED OFF-DEVICE.** One-cluster real Cilium
service datapath **31/31 PASS**; PMTUD conditions A and B **FAIL** with
the first failing transition at the SRv6 headend egress; two-site,
lifecycle/convergence and application-level MTU qualification are
**NOT_TESTED** in this increment. Historical H8 53/54 is preserved.

## 1. Independent verdicts

| Area | Verdict | Evidence |
|---|---|---|
| Control-plane reachability | **PASS** | Cilium LB IPAM VIP, Cilium BGP to the site PE VRF, BGP-learned VIP into VPNv6 with a SID, GWB dynamic SRv6 encapsulation |
| Data-plane delivery | **PASS** | Real TCP and UDP to the Kubernetes backend and back through the fabric |
| Source behavior | **PASS (recorded)** | Backend sees a pod-network source; consumer sees the VIP; Cilium IPTables IPv6 masquerading + native routing |
| PMTUD | **FAIL** | 1400-byte DF probe dropped; no ICMPv6 PTB at the sender; conditions A and B |
| Application recovery / lifecycle | **NOT_TESTED** | Service deletion/restoration, endpoint policy, Cilium/PE restart, locator withdrawal |
| Two-site Kubernetes connectivity/isolation | **NOT_TESTED** | Second cluster/PE and cross-domain policy |
| Application-level MTU qualification | **NOT_TESTED** | TCP/UDP boundary, underlay MTU reduction; blocked by the PMTUD defect |

## 2. Real Cilium datapath — 31/31

Environment: kind `v1.31.0`, IPv6-only, Cilium 1.20.3 with BGP control
plane, `ipv4.enabled=false`, `ipv6.enabled=true`, `ipam.mode=kubernetes`,
`routingMode=native`, `ipv6NativeRoutingCIDR=2001:db8:e7a2::/64`,
`bgpControlPlane.enabled=true`, `devices=eth0`,
`directRoutingDevice=eth0`. Site network `2001:db8:e7a1::/64`; pod CIDR
`2001:db8:e7a2::/64`; VIP `2001:db8:500::`; Cilium AS 65100, site PE AS
65001; underlay `2001:db8:ff::/64`.

Executed:

- Cilium LB IPAM allocated `2001:db8:500::` to the LoadBalancer service.
- Cilium advertised it to the site PE; the PE's VRF red learned it.
- The PE exported it into VPNv6 with a dynamic service SID
  (`sid vpn export auto`; `network VIP` + import-check enabled).
- The remote PE imported the VPNv6 route and installed a dynamic
  `encap seg6` route to the site-PE SID.
- A remote consumer namespace sent TCP and UDP to the VIP; the
  Kubernetes backend received the markers and replied; the consumer
  received the replies.
- The return consumer prefix was exported by the remote PE and imported
  by the site PE; the site PE installed the return encapsulation.
- The kind node carried the client-side steering/return route for the
  consumer prefix.
- Packet traces covered the consumer, GWB/GWA underlay and GWA site
  interface; the underlay capture carried the SRv6 service SID. The
  kind-node capture was attempted but recorded no packets in this run.
- No manual remote-PE service/encap route was installed.

Source behavior: the backend logged peer
`2001:db8:e7a2::<pod-network>` rather than the consumer address, while
the consumer received replies from `2001:db8:500::`. Cilium reported
`Masquerading: IPTables [IPv6: Enabled]` and `Routing: Native`. The
consumer source is therefore not preserved at the backend; Cilium
masquerades the external LB flow and reverse-NATs the reply to the VIP.

## 3. PMTUD root cause — conditions A and B

The independent lab uses static SRv6 SIDs/routes, no Cilium and no FRR.

**Condition A — headend egress MTU.** GWB encapsulates a 1400-byte DF
ICMPv6 probe. The client capture shows the inner echo request
(payload 1408 bytes). GWB/GWA captures show the 1200-byte outer probes
(outer payload 1272 bytes) but no outer packet for the 1400-byte probe
(the outer would be 1512 bytes: 1408 inner + 64 SRv6 overhead). The
client receives 100% loss and **no ICMPv6 PTB**.

**Condition B — downstream smaller MTU.** The same headend drop occurs
before the transit node is reached, so the transit PTB path cannot be
exercised. Condition B is **not independently evaluable** until the
headend drop is fixed.

**First failing transition:** the SRv6 headend's encapsulation/egress
path. The oversized outer packet is dropped before leaving the headend,
and no ICMPv6 PTB is generated for the original sender. This is a
functional defect/behavior, not a capture artifact: the inner request
is captured at the client, the outer packet is absent at the headend
underlay, and no PTB appears at the client. The H8 first-increment 53/54
failure is the same PTB assertion; the original result remains
unchanged.

## 4. What is not claimed

- No two-site Kubernetes application connectivity or isolation.
- No service lifecycle/convergence result.
- No application-level MTU qualification (TCP/UDP boundary or underlay
  MTU reduction).
- No PMTUD pass; no claim that smaller pod MTUs or MSS clamping fix the
  network-layer defect.
- No physical ER-X mutation, VRF backport or kernel replacement.
- No production, release, tag or merge.

## 5. Remaining work

1. Fix or mitigate the SRv6 headend oversized-packet/PTB behavior and
   re-run conditions A/B; then application MTU qualification.
2. Establish two disposable IPv6 Kubernetes sites with independent
   Cilium BGP speakers/PEs, bidirectional application connectivity,
   explicit import policies and PE-level isolation.
3. Exercise service lifecycle/convergence: deletion/restoration,
   backend removal/replacement, Cilium BGP restart, PE restart and
   locator withdrawal independently of service withdrawal.
4. Preserve the ER-X capability/FAIL matrix; optional legacy/selective
   integration only after D2 recovery.

## 6. Evidence and boundaries

- Cilium datapath 31/31: [`../../manifests/h8-ii/evidence/h8ii-cilium-datapath.log`](../../manifests/h8-ii/evidence/h8ii-cilium-datapath.log)
- PMTUD A: [`../../manifests/h8-ii/evidence/h8ii-pmtud-a.log`](../../manifests/h8-ii/evidence/h8ii-pmtud-a.log)
- PMTUD B: [`../../manifests/h8-ii/evidence/h8ii-pmtud-b.log`](../../manifests/h8-ii/evidence/h8ii-pmtud-b.log)
- Verdicts: [`../../manifests/h8-ii/verdicts.json`](../../manifests/h8-ii/verdicts.json)

The D2 state remains `RECOVERY_REQUIRED`. No physical ER-X mutation was
performed. No IPv4/NAT64/DNS64 is used in the fabric data plane;
management-plane IPv4 was used for image pulls and is recorded. No
release, tag, merge, production deployment or security waiver is made.
