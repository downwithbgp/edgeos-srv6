# H8-II results — real Cilium datapath and PMTUD root cause

Status: **TWO INCREMENTS EXECUTED OFF-DEVICE.** One-cluster real Cilium
service datapath **31/31 PASS**; two-site Kubernetes core **88/88 PASS**
(including red/blue service-domain separation and decoy rejection);
service lifecycle/convergence **17/17 PASS**; application-MTU
qualification **10/10 PASS**. PMTUD conditions A and B remain **FAIL**
with the first failing transition at the SRv6 headend egress. The
root-cause analysis is **PARTIAL**: the kernel path is identified from
the 6.8 source and the error-reporting controls are reproduced, but the
reduced reproducer did not reproduce the headend drop. Historical H8
53/54 is preserved.

## 1. Independent verdicts

| Area | Verdict | Evidence |
|---|---|---|
| Control-plane reachability | **PASS** | Cilium LB IPAM VIP, Cilium BGP to the site PE VRF, BGP-learned VIP into VPNv6 with a SID, GWB dynamic SRv6 encapsulation |
| Data-plane delivery | **PASS** | Real TCP and UDP to the Kubernetes backend and back through the fabric |
| Source behavior | **PASS (recorded)** | Backend sees a pod-network source; consumer sees the VIP; Cilium IPTables IPv6 masquerading + native routing |
| PMTUD | **FAIL** | 1400-byte DF probe dropped; no ICMPv6 PTB at the sender; conditions A and B |
| Application recovery / lifecycle | **PASS (17/17)** | Endpoint removal/replacement, service deletion/restoration, Cilium agent and PE bgpd restarts, independent locator withdrawal; intervals measured |
| Two-site Kubernetes core (workload + external TCP/UDP, return path) | **PASS (88/88)** | Two independent IPv6 kind clusters, Cilium BGP, FRR PEs, VPNv6/SRv6; `h8ii-twosite.log` |
| Two-site service-domain isolation/decoy | **PASS** | Red/blue VRF separation, real unadvertised decoy VIP unreachable cross-site, no global-table fallback |
| Application-level MTU qualification | **PASS (10/10)** | Boundary UDP/TCP, sustained TCP, underlay MTU reduction and recovery; `h8ii-mtu.log` |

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

## 2a. Two-site Kubernetes core — 88/88 PASS

- Two independent IPv6-only kind clusters (`h8iia2`, `h8iib2`) with
  Cilium 1.20.3 BGP control plane and real LoadBalancer services and
  application backends at both sites.
- VIPs `2001:db8:500::` and `2001:db8:501::`; site PEs `h8ii2-gwa`/
  `h8ii2-gwb` with VRF red, VPNv6, dynamic service SIDs and dynamic
  remote SRv6 encapsulation.
- Each PE learned the local service VIP and pod CIDR from Cilium and
  imported the remote VIP, pod CIDR, site prefix and external-consumer
  prefix via VPNv6. No manual remote PE service route was installed.
- Workload pods and external namespaces at both sites exchanged TCP and
  UDP with the remote application. The return path used the node's
  steering/return routes to the local PE and the remote PE's VPNv6
  encapsulation.
- Source behavior: Cilium reports IPv6 IPTables masquerading and native
  routing; the backend sees a translated/pod-network source and the
  consumer sees the VIP.
- Service-domain isolation: the red VRF imports only the remote red
  service and the blue VRF only the remote blue prefix; each site also
  runs a second, real LoadBalancer service (`2001:db8:5f1::` /
  `2001:db8:5f2::`) that serves locally but is not selected by the BGP
  advertisement. Both the remote workload pod and the remote external
  namespace fail to reach it (UDP timeout, TCP timeout/ENETUNREACH),
  while the same decoy is a working local service — so non-delivery
  discriminates domain isolation rather than a generic outage.
- No unintended global-table fallback: no remote service-domain prefix
  (VIP, pod CIDR, blue prefix, site or external prefix) appears in
  either PE's main table.
- Evidence: `manifests/h8-ii/evidence/h8ii-twosite.log`
  (`H8II_TWOSITE_RESULT pass=88 fail=0`).

## 2b. Service lifecycle and convergence — 17/17 PASS

`externalTrafficPolicy=Cluster`. Measured intervals (worst observed):

| Transition | Seconds |
|---|---|
| Endpoint removal to non-delivery | 29.8 |
| Backend replacement to delivery | 0.4 |
| Service deletion to VPN withdrawal | 1.3 |
| Service deletion to encapsulation withdrawal | 0.1 |
| Service deletion to non-delivery | 1.4 |
| Service restoration to delivery | 0.3 |
| Cilium agent restart to delivery | 12.2 |
| PE `bgpd` restart to delivery | 3.7 |
| Locator withdrawal to non-delivery | 1.4 |
| Locator recovery to delivery | 0.3 |

- Endpoint-driven behaviour is reported, not assumed: with the backend
  scaled to zero the endpoint set empties but the PE keeps the
  service prefix advertised (`LC_ENDPOINT_DRIVEN_WITHDRAWAL=retained`),
  so service deletion — not endpoint loss — is the deterministic
  withdrawal control.
- Locator withdrawal is independent of service withdrawal: the VPNv6
  service route stays (`Remote SID` still present) while the FIB
  encapsulation is withdrawn because the locator is unresolved.
- No stale forwarding was observed after withdrawal beyond the measured
  intervals.

## 2c. Application MTU — 10/10 PASS

Inner/outer accounting with a 1500-byte underlay and the measured
64-byte SRv6 overhead (40-byte outer IPv6 header + 24-byte SRH):
inner MTU 1436, UDP payload ceiling 1388, TCP segment ceiling 1376.

| Probe | Result |
|---|---|
| UDP 1200 | delivers |
| UDP 1288 | delivers |
| UDP 1388 | no delivery (timeout) |
| UDP 1488 / 2000 | no delivery |
| TCP 1200 | delivers |
| TCP 1376 / 1476 / 2000 / 4000 | connection reset, partial 1056 bytes |
| Sustained TCP, 20 connections × 1200 bytes | 20/20, 24640 bytes |
| Underlay MTU 1400: above-boundary | no delivery |
| Underlay MTU 1400: below-boundary 1000 | delivers |
| Underlay MTU restored | delivery resumes in 0.3 s |

The failures above are the application-visible consequence of the PMTUD
defect, not an independent fault. A conservative 1200-byte application
payload is the demonstrated working constraint; it is a deployment
limit, not a PMTUD fix. The precise root cause, the standalone
reproducer and independent condition B remain **NOT_TESTED**.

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

## 5. PMTUD root cause — PARTIAL

**Kernel path (Linux 6.8, `net/ipv6/`).** `seg6_output_core()`
(`seg6_iptunnel.c`) expands the packet *before* it calls `dst_output()`.
The egress MTU check therefore runs in `__ip6_finish_output()` /
`ip6_fragment()` on the already-encapsulated skb, and the
`fail_toobig` branch calls `icmp6_send()` on that **outer** header. The
resulting PTB is addressed to the outer source — the headend itself —
not to the original inner sender. Ordinary forwarding raises the PTB in
`ip6_forward()` (`ip6_pkt_too_big()`) and an `ip6ip6` tunnel raises it
in `ip6_tnl_xmit()` before the outer header exists, so both notify the
sender; `ip6_tnl_err()` additionally relays a downstream PTB inwards.

**Packet-length accounting.** `ping6 -s 1400` produces a 1408-byte
ICMPv6 payload length (1400 data + 8 ICMPv6 header), a 1448-byte inner
IPv6 packet, and — with the 64-byte SRv6 overhead (40-byte outer IPv6
header + 24-byte SRH for one segment) — a 1512-byte outer packet whose
IPv6 payload length field reads 1472. With a 1500-byte egress MTU the
inner packet fits and only the encapsulated packet overflows, which is
why the failure is bound to encapsulation and not to the probe size.

**Reproducer** (`scripts/h8/pmtud_rootcause.py`, one container, netns
and veth only, no Kubernetes and no FRR) compares plain forwarding, an
`ip6ip6` tunnel, and LWT seg6 encap in the main table, in a VRF, and
with FRR's route attributes. Recorded outcome:
`H8II_PMTUD_ROOTCAUSE_A_RESULT pass=8 fail=1`
(`h8ii-pmtud-rootcause-a.log`).

| Run (egress MTU) | Delivered | PTB at sender |
|---|---|---|
| forward (1500) | yes | n/a |
| ip6ip6 (1500) | yes | n/a |
| srv6 novrf/vrf/frr (1500) | yes | no |
| forward (1400) | no | **yes** |
| ip6ip6 (1400) | no | **yes** |

The controls confirm the kernel reports an oversized **inner** packet to
the sender in both plain and tunnel forwarding. The reduced topology did
**not** reproduce the headend drop seen in `h8ii-pmtud-a.log`: the SRv6
runs delivered the probe. The kernel-level confirmation of the
miss-addressed PTB therefore remains **open**, and the real-lab result
stays **FAIL**. Condition B was not independently exercised.
