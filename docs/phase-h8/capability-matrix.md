# H8 capability and provenance matrix

Status: **OFF-DEVICE EVALUATION.** This matrix separates what was
actually executed from what the ER-X can be claimed to do. A
host-container or QEMU result is never promoted to a physical ER-X
result.

## 1. Fabric capabilities (executed off-device)

| Capability | Verdict | Evidence |
|---|---|---|
| Modern Linux gateway with VRF red/blue | **PASS** | `h8-fabric-lab.log` |
| Per-VRF classic `End.DT6` SID allocation | **PASS** | `h8-fabric-lab.log` |
| BGP-learned VRF prefix exported into VPNv6 | **PASS** | `h8-fabric-lab.log`; sender withdrawal removes the route |
| VPNv6 import and dynamic remote encapsulation | **PASS** | `h8-fabric-lab.log` |
| Inter-site IPv6 TCP/UDP delivery | **PASS** | `h8-fabric-lab.log` |
| Red/blue VRF isolation with paired positives | **PASS** | `h8-fabric-lab.log` |
| Explicit import policy / live decoy rejection | **PASS** | `h8-fabric-lab.log` |
| Service withdrawal and restoration | **PASS** | `h8-fabric-lab.log` |
| bgpd restart recovery | **PASS** | `h8-fabric-lab.log` |
| Locator/service reachability separation | **PASS** | `h8-fabric-lab.log` |
| Global-table service (single namespace) | **PASS** | `h8-fabric-lab.log` |
| MTU overhead measurement | **PASS** | 64 bytes measured |
| PMTUD / ICMPv6 PTB | **PARTIAL/FAIL** | oversized drop observed; PTB not observed |
| Real Cilium IPv6 service-prefix advertisement/import | **PASS** | `h8-cilium-lab.log` |
| Full Cilium service data path through SRv6 | **NOT_TESTED** | next increment |

## 2. ER-X per-capability provenance

| Capability | Provenance | Verdict |
|---|---|---|
| Native `End`, `End.X` (`nh6`), classic `End.DT6`, static routes, boundary | physical ER-X H6-P2/P3 | **PASS** |
| SRv6 receive behavior (`all`/ingress `seg6_enabled` combinations) | physical ER-X H7-P | **PASS 22/22** |
| Dynamic locator reachability and bgpd restart | physical ER-X H7-C (old baseline) | **PASS** |
| Global-table service SID allocation, advertisement, containment | physical ER-X H7-P | **PASS for those items** (45/55 overall) |
| Global-table service TCP/UDP forwarding | physical ER-X H7-P | **FAIL** (`rx=0`) |
| Global-table service restart recovery | physical ER-X H7-P | **FAIL** (session/SID reallocate PASS; encap/delivery FAIL) |
| Transparent IPv6 transit, full-length `End`, `End.X`, VPNv6 transport through a legacy node | QEMU Malta 4.14.54 off-device | **PASS 49/49**; not physical ER-X; an earlier in-guest `End.X` delivery was inconclusive before that run |
| Full VPNv6 service isolation | host-6.8 containers H7/H8 | **PASS off-device**; not ER-X |
| Global-table `End.DT6` service termination through a no-VRF participant | host-6.8 container H8 emulation | **PASS off-device**; not physical ER-X |
| ER-X as a selective participant | synthesis of the above | **Can** be a static/global-table endpoint/transit within the H6-P3 envelope; **cannot** terminate VPNv6/VRF; dynamic global-table service participation is **not qualified**; dynamic-service transit was **not physically demonstrated** |

## 3. Deployment-model comparison

| Model | Isolation | SID | Executed result |
|---|---|---|---|
| VRF-backed VPNv6 (modern gateway) | RT red/blue isolation; per-VRF SID | `End.DT6` per VRF | PASS: red/blue delivery and paired cross-VRF non-delivery |
| Global table | single namespace; no tenant isolation | global `End.DT6 table main` | PASS: global client delivery; no red/blue isolation claim |
| ER-X legacy envelope | no VRF; global table only | classic `End`, `End.X`, `End.DT6` | Global-table service endpoint/transit only; no VPNv6 termination |

## 4. What is not claimed

- VRF or `End.DT46` on the frozen ER-X kernel.
- Per-VRF dynamic VPN service on the ER-X.
- Dynamic global-table service forwarding by the ER-X.
- Transit for a dynamic global-table service by the ER-X as a physical
  result.
- Cilium end-to-end service delivery through the SRv6 fabric.
- PMTUD pass; the PTB was not observed.
- Production scale, HA, performance or security readiness.
