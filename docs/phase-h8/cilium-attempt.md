# H8 Cilium BGP service-prefix attempt

Status: **EXECUTED — PASS for the ordinary IPv6 service-prefix
advertisement and gateway import. NOT a full Cilium service-path
qualification.** This is a separate result from the deterministic FRR
stand-in used by the core fabric lab; the two must not be conflated.

## 1. Environment

| Item | Value |
|---|---|
| Cluster | disposable kind v0.24.0, node image `kindest/node:v1.31.0` |
| Cluster networking | IPv6-only (`fd00:10:96::/112` services, `fd00:10:244::/56` pods), default CNI disabled |
| Cilium | 1.20.3, installed with `ipv4.enabled=false`, `ipv6.enabled=true`, `ipam.mode=kubernetes`, `routingMode=native`, `ipv6NativeRoutingCIDR=fd00:10:244::/56`, `bgpControlPlane.enabled=true` |
| Gateway | disposable `evpn-frr-lab:10.7.1` container on the kind Docker network, IPv6 `fc00:f853:ccd:e793::100`, FRR AS 65001 |
| Host kernel | 6.8.0-149-generic |
| Production cluster | not used; the active kubectl context was `admin@homelab-k8s` before and after |

The kind network was `fc00:f853:ccd:e793::/64` (Docker/kind lab
addressing, not deployment addressing). Cilium's BGP speaker ran in the
agent on the kind node `fc00:f853:ccd:e793::2`, AS 65100.

## 2. Executed sequence

1. Created the IPv6-only kind cluster with `disableDefaultCNI: true`.
2. Installed Cilium with the BGP control plane. The first attempt
   failed with `ipv6NativeRoutingCIDR must be set when routingMode is
   native`; the retry set `ipv6NativeRoutingCIDR=fd00:10:244::/56` and
   succeeded. The agent reached `1/1 Running`, the node became Ready,
   and the Cilium BGP CRDs were present.
3. Started the gateway container on the kind network and configured FRR
   AS 65001 with an IPv6-unicast eBGP neighbor at the kind node.
4. Applied:
   - `CiliumLoadBalancerIPPool` `h8-pool` with block
     `2001:db8:500::/64`, selecting services labeled `h8: advertise`;
   - `CiliumBGPAdvertisement` `h8-service` for `Service` /
     `LoadBalancerIP`, selecting `h8: advertise`;
   - `CiliumBGPPeerConfig` `h8-peer` with IPv6/unicast and the
     `h8-service` advertisement label selector;
   - `CiliumBGPClusterConfig` `h8-bgp`, local ASN 65100, peer
     `fc00:f853:ccd:e793::100` AS 65001, node selector
     `kubernetes.io/hostname=h8cilium-control-plane`;
   - a `LoadBalancer` service `h8-lb` labeled `h8: advertise`.
5. The pool allocated `2001:db8:500::` to `h8-lb`. Cilium logged
   `Cilium BGP Control Plane Controller now running`, `Registering BGP
   instance`, and `Peer Up`. The gateway session established.
6. The gateway BGP RIB contained exactly:
   `*> 2001:db8:500::/128  fc00:f853:ccd:e793::2  0 65100 i`
   — an ordinary IPv6 BGP service-prefix advertisement originated by
   Cilium, received and selected by the gateway.

## 3. Result

| Check | Verdict |
|---|---|
| Disposable IPv6 kind cluster | **PASS** |
| Cilium install with BGP control plane | **PASS** (after the `ipv6NativeRoutingCIDR` correction) |
| LoadBalancer IPv6 allocation | **PASS** (`2001:db8:500::`) |
| Cilium BGP session to the gateway | **PASS** (AS 65100 -> 65001, `Peer Up`) |
| Ordinary IPv6 service-prefix advertisement | **PASS** (`2001:db8:500::/128` in the gateway RIB) |
| Gateway import | **PASS** (selected, next hop the kind node) |
| Full service data path through the Cilium-advertised prefix | **NOT_TESTED** in this attempt |

The core fabric lab (`scripts/h8/fabric_lab.py`, 53/54) is the
end-to-end SRv6 service-path evidence; it uses a deterministic FRR
cluster speaker so the gateway behavior is measurable independently.
This Cilium attempt proves the advertisement/import step with a real
Cilium BGP control plane; it does not replace the core fabric result and
is not a Cilium service-delivery PASS.

## 4. Limitations

- The `h8-lb` service had no backing deployment; only the IP allocation
  and advertisement were tested.
- The Cilium-advertised prefix was not carried through the SRv6 VPNv6
  service path in this attempt. That integration is the next H8
  increment.
- The cluster was disposable and was deleted; the kind kubeconfig
  context was removed and the production context restored.
- Management-plane IPv4 was used for image pulls/registry access. The
  fabric data plane and cluster addressing were IPv6-only; no
  NAT64/DNS64 was used. The public IPv4 router ID observed in the
  Cilium log was redacted from the committed evidence.
- The kind network `fc00:f853:ccd:e793::/64` is lab addressing, not a
  deployment network.

## 5. Evidence

[`../../manifests/h8/evidence/h8-cilium-lab.log`](../../manifests/h8/evidence/h8-cilium-lab.log)
contains the captured service, pool, BGP config, gateway session/RIB and
Cilium agent log lines. The public IPv4 address was replaced with
`<redacted-public-ipv4>`.
