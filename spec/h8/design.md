# H8 design — two-site IPv6-only SRv6 service fabric

Status: **OFF-DEVICE DESIGN.** Disposable containers on the host kernel;
no production cluster or physical router. The two sites share one host
kernel, so this is not a real failure domain.

## 1. Topology

```text
 Site A (AS 65001)                                    Site B (AS 65002)

 speaker red (AS 65101)                             client red namespace
  2001:db8:aa:1::/64 (to GWA VRF red)                2001:db8:200::/64
  service 2001:db8:100::/64 (host ::1)               client 2001:db8:200::1
  decoy   2001:db8:dead::/64 (live, rejected)
 speaker blue (AS 65102)                            client blue namespace
  2001:db8:ab:1::/64 (to GWA VRF blue)               2001:db8:201::/64
  service 2001:db8:101::/64                          client 2001:db8:201::1

 GWA locator 2001:db8:a1::/64 ===== underlay 2001:db8:ff::/64 ===== GWB locator 2001:db8:b1::/64
   VRF red/blue SIDs; global table                     VRF red/blue SIDs; global table
   global service 2001:db8:300::/64 (host ::1)        global client 2001:db8:202::/64

 legacy envelope participant (no VRF), attached to GWA global table
   locator 2001:db8:c1::/64, classic End/End.X/End.DT6
   service host 2001:db8:301::/64 behind it
```

- Underlay `2001:db8:ff::/64`, MTU 1500. GWA `::1`, GWB `::2`.
- BGP router IDs: GWA `10.0.0.1`, GWB `10.0.0.2`, speaker red
  `10.0.0.3`, speaker blue `10.0.0.4`, legacy participant `10.0.0.5`.
- Locators are on dummy `sr0` interfaces and are reached by static
  underlay routes, not by a BGP `network` statement with SID export:
  GWA `2001:db8:a1::/64`, GWB `2001:db8:b1::/64`. This avoids H7's
  recorded pitfall where advertising the locator in an AF with
  `sid export auto` gives the locator a SID and the peer installs an
  encapsulation for the locator itself.
- GWA/GWB run FRR 10.7.1 with `segment-routing srv6`, VRF red (table
  100) and blue (table 200), per-VRF `End.DT6` SIDs, `sid vpn export
  auto`, `rd vpn export`, `rt vpn export/import`, `export vpn` and
  `import vpn` (the H7-proven VPNv6 form; `sid vpn import auto` is not
  used).
- The cluster speakers are separate containers. Each has a gateway-side
  veth in the corresponding GWA VRF and a service-side namespace. The
  speaker originates the service prefix with `network`; it does not
  own a connected route on GWA.
- Customer/client hosts are namespaces inside GWB, one per VRF, plus a
  global-table client namespace. The global service host is a namespace
  on GWA's global table. This follows the H7 two-PE lab pattern.

## 2. Service path and the new export hop

1. Speaker red advertises `2001:db8:100::/64` over eBGP to GWA's VRF
   red. The prefix is **not** connected on GWA; GWA learns it.
2. GWA imports it into VRF red. The new H8 mechanism is the export of
   this BGP-learned VRF prefix into VPNv6. The primary form is a VRF
   BGP instance with network import-check **enabled** (do not set `no
   bgp network import-check` in the VRF instance), `network
   2001:db8:100::/64` (conditional on the speaker-learned route in the
   VRF RIB), `export vpn` and `sid vpn export auto`. The conditional
   network statement is what makes a speaker withdrawal propagate.
3. If FRR does not export a BGP-learned prefix with that form, the
   recorded fallback is an explicit static route to the speaker plus
   `redistribute static`; the lab records the deviation and does not
   claim the BGP-learned export. The fallback cannot satisfy the
   discriminating withdrawal check and is therefore PARTIAL/FAIL for
   the BGP-learned-export requirement.
4. GWB imports the VPNv6 route into VRF red (RT match) and installs the
   dynamic `encap seg6` route with GWA's red SID. The service host is
   reached through the speaker; GWA never has the service /64 as a
   connected route.
5. The return path uses GWB's red service SID for
   `2001:db8:200::/64`. GWB exports its connected customer prefixes
   (`2001:db8:200::/64`, `2001:db8:201::/64`) with `redistribute
   connected` + `sid vpn export auto`, as in H7; the connected route is
   the source of the return service prefix.
6. The blue service follows the same pattern with its own
   speaker/VRF/SID and `2001:db8:101::/64`.

BGP prerequisites (from H7): `no bgp default ipv4-unicast`, `no bgp
ebgp-requires-policy`, and **unconditional**
`disable-connected-check`/`ebgp-multihop 2` on the GWA/GWB sessions:
the SRv6 SID next-hop is the locator, so an eBGP route whose next-hop
is not on a connected subnet stays invalid without it. The VRF
instances keep network import-check enabled; `net.vrf.strict_mode=1`
is set before VRF creation.

Mandatory discriminating check: withdraw the speaker advertisement
and require the GWA VRF RIB route, the GWB VPNv6 route and the GWB
encapsulation to disappear, with non-delivery. If any persist, the
"BGP-learned export" claim is FAIL.

## 3. Export and containment policy

- The speaker-to-GWA BGP import uses a prefix filter that admits the
  authorized service prefix and the live decoy (so the decoy is present
  in the VRF and its later rejection is meaningful).
- The decoy-rejection control is scoped to the GWB VPNv6 import filter:
  `neighbor <GWA> prefix-list H8-VPN-IN in` under
  `address-family ipv6 vpn`, permitting only the authorized service
  prefixes (`2001:db8:100::/64`, `2001:db8:101::/64`). GWA exports
  both the authorized prefix and the live decoy; GWB admits only the
  authorized one. The only export hook, `export vpn route-map`, is not
  used because a permit-only route-map suppressed advertisements in
  this FRR build; an export-side filter would need a permit-all
  fallback and explicit advertisement verification, which is not
  claimed here.
- GWB's VPNv6 import uses an explicit prefix filter permitting only the
  authorized prefixes.
- Positive controls: the authorized prefix is observed at GWB with a
  dynamic encapsulation; the decoy is live at the speaker/GWA VRF but
  absent at GWB. The global-table service is live as the main-table
  control.
- Red/blue isolation: red client -> red service PASS; red client ->
  blue service FAIL; blue client -> blue service PASS; blue client ->
  red service FAIL. Each negative has its positive counterpart.
- No global-table fallback for the VRF services: the VRF service
  prefixes are absent from the global table, and the blue client
  cannot reach the red service even though the global service is live.

## 4. Locator/service separation

The BGP sessions are sourced from the underlay `/64`, not the locator.
The lab will:

1. establish the service and delivery;
2. withdraw the static remote-locator route on GWA/GWB while the
   VPNv6 session (sourced from the underlay) and service route remain;
3. record the observed state — whether the service route remains at
   GWB, whether the dynamic encapsulation remains, and whether delivery
   fails because the remote SID is unreachable;
4. restore the locator and record delivery recovery.

The design does not assert the outcome in advance; the lab records it.

## 5. Global-table comparison

A live global-table service `2001:db8:300::/64` is configured on GWA's
global table with a global `End.DT6` SID and `sid export auto` in BGP
IPv6 unicast. GWB receives it in the global table and installs the
dynamic encapsulation. A global client at GWB reaches it. This is the
Option C shape already qualified off-device on the modern kernel.

| Model | Isolation | SID | Role |
|---|---|---|---|
| VRF VPNv6 red/blue | RT isolation, per-VRF SID | `End.DT6` per VRF | modern gateway, full service isolation |
| Global table | single namespace | global `End.DT6 table main` | constrained/legacy participant; no tenant isolation |

The global service is reachable from the global-table client; the VRF
services are reachable only from their matching VRF. This is a
behavioral comparison, not a production recommendation.

## 6. MTU and PMTUD

- Underlay MTU 1500. The 64-byte one-SID overhead is an **estimate**;
  the lab measures the actual outer packet length with a capture and
  derives the oversized payload from that measurement.
- An oversized UDP payload with DF set must produce an ICMPv6 Packet
  Too Big (observed on the underlay) and no delivery; a payload that
  fits must deliver.
- No manual MSS clamping is introduced as a substitute. If the PTB is
  not observable in the container topology, the result is FAIL/PARTIAL
  with the observed behavior.

## 7. ER-X selective participation (provenance-qualified)

The ER-X evaluation uses this provenance table and does not promote a
QEMU or host-container result to physical ER-X:

| Capability | Provenance | Verdict |
|---|---|---|
| Native `End`, `End.X`, classic `End.DT6`, static routes, boundary | physical ER-X H6-P2/P3 | PASS |
| SRv6 receive behavior (all four `seg6_enabled` combinations) | physical ER-X H7-P | PASS 22/22 |
| Dynamic locator reachability and bgpd restart | physical ER-X H7-C (old baseline) | PASS |
| Global-table service SID allocation, advertisement, containment | physical ER-X H7-P | PASS for those items (45/55 overall) |
| Global-table service TCP/UDP forwarding | physical ER-X H7-P | FAIL (`rx=0`) |
| Global-table service restart recovery | physical ER-X H7-P | FAIL (session/SID reallocate PASS; peer encapsulation and delivery FAIL) |
| Transparent IPv6 transit, full-length `End`, `End.X`, VPNv6 transport through a legacy node | QEMU Malta 4.14.54 off-device | PASS 49/49; not physical ER-X. An earlier in-guest `End.X` delivery was inconclusive before that run; the 49/49 run includes the `End.X` path. |
| Full VPNv6 service isolation | host-6.8 containers H7/H8 | reference, not ER-X |
| ER-X as a selective participant | synthesis of the above | can be a static/global-table endpoint or transit within the H6-P3 envelope; **cannot** terminate VPNv6/VRF; dynamic global-table service participation is **not qualified**; transit for a dynamic global-table service was **not physically demonstrated** |

The lab adds a "legacy envelope" container with no VRF and only
global-table classic `End`/`End.X`/`End.DT6` SIDs. It exercises a
global-table service endpoint/transit and records that it cannot
terminate the VRF service. This is explicitly an emulation of the
demonstrated envelope, not a physical ER-X run; the physical ER-X is
not contacted while D2 recovery is active.

## 8. Cilium attempt

The core lab uses a deterministic FRR cluster speaker so the gateway
behavior is measurable independently. A separate `cilium_lab.py`
attempts a representative kind + Cilium BGP control plane:

1. Record the active kubectl context before and after; never use a
   production context. kind writes its own context; remove it on exit.
2. Create a disposable IPv6 kind cluster if kind, Docker IPv6 and image
   pulls are available.
3. Install Cilium with the BGP control plane; create an IPv6
   LoadBalancer IP pool and a BGP advertisement for a `LoadBalancer`
   service; peer with GWA.
4. Observe the ordinary IPv6 service-prefix advertisement, import it at
   GWA, and repeat the service-path checks.

If kind/Cilium cannot run, record **BLOCKED** with the exact reason
(missing binary, image pull, Docker IPv6, kernel capability) and keep
the FRR stand-in result separately labelled. The stand-in is never
reported as a Cilium PASS.

## 9. Safety, evidence and publication

- All containers, veths, VRFs, SIDs, routes and namespaces are removed
  on exit. The production Kubernetes context is never used; the
  before/after context and cluster list are recorded.
- The ER-X is not contacted; the D2 state is recorded read-only.
- No service is exposed publicly. No IPv4/NAT64/DNS64 is used in the
  fabric data plane; management-plane IPv4 use is recorded. H8 evidence
  masks Docker/Kubernetes registry and bridge addresses and records
  only that the management plane used IPv4. The publication scanner
  receives a narrow H8 allowlist for the documented lab BGP router IDs
  (`10.0.0.1`–`10.0.0.5`) and Docker bridge gateways if they appear,
  scoped to `scripts/h8/`, `docs/phase-h8/`, `manifests/h8/` and
  `spec/h8/`; it does not admit arbitrary IPv4.
- Evidence: `manifests/h8/evidence/h8-fabric-lab.log` and
  `h8-cilium-lab.log`.
- Results: `docs/phase-h8/results.md` with a verdict-to-evidence
  traceability table covering every assignment evaluation item;
  `docs/phase-h8/capability-matrix.md` for the fabric vs ER-X envelope.
- Machine-checked manifest: `manifests/h8/verdicts.json` validated by
  `scripts/ci/check-h8-manifests.py` and added to `make check`.
- `docs/phase-h8` is registered in `scripts/ci/check-docs.py`.
- Publication gate: commit locally, run `check-publication.py` against
  the commit, amend locally if it finds an issue, and push only a clean
  commit. This closes the untracked-evidence blind spot (the audit
  scans refs, not the working tree).
