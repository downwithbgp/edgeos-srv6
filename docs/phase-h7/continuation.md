# H7 continuation — executed off-device results

Status: **PHYSICAL BOUNDARY PASS (26/26); PHYSICAL OPTION A PASS (46/46);
H7-B EXECUTED (19/0/1); H7-C OFF-DEVICE restart FAIL SUPERSEDED BY THE
PHYSICAL RESTART PASS; LEGACY TRANSPORT NOT RE-EXECUTED THIS SESSION;
MODERN RFC 9252 SERVICE-SID PATH NOT DEMONSTRATED; ROUTER RESTORED.**

This record continues [`results.md`](results.md) from published HEAD
`adbc158`. H6-P3 and H7-A are accepted within their recorded scopes. H5 and
H6-P remain PARTIAL. No production readiness is claimed.

## H7-B — executed control-plane ownership

Environment: Malta 4.14.54 reference guest with the Malta-vermagic
`srv6_core` build, the exact 0.1.8 reconciler and FRR 10.7.1
(mgmtd/zebra/staticd). Topology: `wan0` underlay, `sr0` anchor, `remote`
(trust peer), `rogue` (untrusted), `dst` service namespace. Evidence:
[`../../manifests/h7/evidence/h7b-ownership.log`](../../manifests/h7/evidence/h7b-ownership.log).

| Case | Result |
|---|---|
| Independent native (proto 99) and FRR (proto 196) SIDs/routes | PASS — both installed with distinct identities; native End.DT6 delivery verified |
| Conflicting destination prefix | PASS — native encap route retained; FRR static route did not replace it |
| Conflicting SID definition | PASS — native proto-99 identity retained; FRR replacement + native reassert also verified |
| Native reconciliation with FRR state present | PASS — FRR SID identity preserved byte-for-byte |
| FRR withdrawal with native state present | PASS — only FRR state removed |
| FRR daemon restart | PASS — native state undisturbed |
| Native reconciler re-run (restart) | PASS — idempotent |
| Unsupported SID attributes | PASS — uDT46 not installed; uDT6 silently resolves to classic End.DT6 |
| Protection before forwarding | PASS — a boundary-install failure left zero proto-99 forwarding |
| Withdrawal before protection removal | PASS — forwarding removed first; boundary retained on injected failure |

**FINDING (recorded, not waived):** a foreign FRR SID placed outside the
native locator is contained for configured trust peers, but reachable from an
untrusted source that the boundary does not enumerate. Foreign SIDs therefore
need an explicit protection model (an allowlist inside a protected locator or
a separate FRR-domain boundary) before any exposure. This constrains the
integration design and must be closed before physical FRR activation.

End.X delivery was inconclusive in-guest (installation verified; the H6-P3
physical campaign covers its forwarding). Route protocol identifiers were
measured: native 99, staticd/zebra 196, BGP `proto bgp` (186) — protocol
numbers are metadata, not ownership proof.

## H7-C — executed dynamic locator reachability

Three routers: R1 legacy Malta (AS 65001), R2 modern FRR transit (AS 65002),
R3 modern locator originator/egress (AS 65003). Evidence:
[`../../manifests/h7/evidence/h7c-locator.log`](../../manifests/h7/evidence/h7c-locator.log).

- BGP IPv6-unicast sessions established; R3 advertises `2001:db8:300::/48`,
  R2 relays it, R1 installs it in the kernel FIB with `proto bgp` (186).
- Recursive next-hop resolution verified (`route get` via the BGP next hop).
- **Actual SRv6 delivery over the dynamically learned locator:** R1's static
  service SID encapsulates to `2001:db8:300::1`; the receiver on R3 logged
  `H7C-D1` and, after restoration, `H7C-D3`.
- Locator withdrawal removed the FIB route; delivery failed (send rc=1).
- Locator restoration reinstalled the route; delivery recovered.
- **bgpd restart reconvergence: FAIL.** The restarted bgpd registered with
  mgmtd and the saved configuration was re-applied, but the session did not
  reconverge within the 120 s window (short 3/9 timers were set on the peer).
  This is an open item for the physical campaign; it is not claimed as PASS.

The egress endpoint uses the modern VRF/End.DT46 path (below); the ingress
service SID is static/native. No dynamic VPN service provisioning is claimed.

## Modern RFC 9252 reference attempt

A two-PE topology was attempted with FRR 10.7.1 containers, Linux VRF
devices, `vrfred`, per-VRF BGP instances and VPNv6 sessions. Observed:

- The VRF **dataplane is qualified**: with `net.vrf.strict_mode=1`, a
  `End.DT46 vrftable 300 dev vrf300` SID decapsulates correctly and a
  VRF-bound UDP receiver delivered the payload (`RX VRFRX-0/1` in the
  disposable probe). Table-based `End.DT6` without a VRF did not deliver on
  the modern kernel, and a VRF-bound receiver needs SO_BINDTODEVICE (or a
  VRF execution context).
- The **FRR service-SID control plane did not allocate** a per-VRF SRv6
  service SID in this build: `show segment-routing srv6 sid` stayed empty and
  no kernel seg6local route appeared after the attempted
  `router bgp <AS> vrf <VRF> / address-family ipv6 unicast /
  segment-routing srv6 / locator` configuration. `show bgp vpnv6 unicast
  summary` was rejected as an unknown command in this build, so the VPNv6
  AF could not be confirmed at the CLI either.

Classification: **LOCAL/IN-VRF SERVICESID PATH: BLOCKED (unproven FRR
build/config)**; **VRF End.DT46 DATA PLANE: PASS**; **RFC 9252 dynamic
service SID provisioning: NOT DEMONSTRATED**. The next step is a source-level
check of the FRR VPNv6/SRv6 build options and the exact per-VRF SID command
path; no fake VRF or manual-route substitution is acceptable.

## Legacy transport (intermediate endpoint)

The in-guest topology (left/right netns through the legacy guest) failed at
the plain IPv6 transit step before any SRv6 processing: the host could not
reach the right namespace (`H7TRANS_RESULT pass=1 fail=1`, evidence
[`../../manifests/h7/evidence/h7-transport.log`](../../manifests/h7/evidence/h7-transport.log)).
The test is therefore **INCONCLUSIVE / NOT_TESTED** for legacy SRv6 transit;
the failure is in the disposable veth/netns topology, not in a proven SRv6
behavior. This must be re-attempted with a corrected topology before any
transport claim.

## Refined compatibility matrix (executed observations)

| Capability | CLI | Netlink | Installed behavior |
|---|---|---|---|
| uN / End | accepted | accepted | End; delivery verified on the legacy kernel |
| uA / End.X | accepted | NH6 accepted; OIF silently ignored | End.X installed; delivery inconclusive in-guest |
| uDT6 / End.DT6 | accepted with `vrf default` | table attribute accepted; flavor ignored | **classic End.DT6, table main** (legacy kernel) |
| uDT46 | accepted by FRR? not allocated in the attempted VPN config | vrftable accepted on modern kernel with VRF strict mode | End.DT46 vrftable works in the VRF dataplane probe |
| uDX6/uDX4/uDX2/uB6ENCAPS | accepted by FRR | accepted where the action exists | not re-executed in this phase; previous SR-IV-B matrix retained |
| NEXT_CSID / compressed flavors | not represented | not represented | silent ignore; no compressed-SID support claim |

`ACK is not proof` remains the rule: the uDT6 flavor is accepted and silently
installed as classic End.DT6; the End.X OIF is accepted and ignored.

## Integration architecture decision

- **Option A (dynamic locator + native static SIDs)** is the qualified minimum
  viable path: H7-C demonstrates dynamic locator reachability and delivery.
  It is selected as the first physical target.
- **Option B (modern PEs + legacy transport)** remains viable in principle but
  is blocked on the modern-service-SID control plane (above) and on the
  legacy transport test; it is the preferred architecture for a distributed
  IPv6 Kubernetes fabric once the service SID path is qualified.
- **Option C (explicit service-to-table translation)** stays a feasibility
  investigation: the legacy dataplane can realize classic table End.DT6, but
  no translator is implemented; the ownership/protection finding above is a
  precondition. No FRR fork or proprietary BGP stack is proposed.
- **Option D (VRF-capable kernel)** remains deferred; the minimum change set
  (NET_VRF, End.DT4/DT46, VRF table action) is documented but not implemented.

## Physical campaign package

See [`physical-campaign.md`](physical-campaign.md): daemon set, memory and
isolation requirements, lifecycle/restoration and the exact authorization
boundary. No physical FRR activation, startup save or reboot was performed.

## Physical execution (this session)

Two bounded campaigns were executed on the ER-X under the standing
authorization; both restored the router to the production baseline.

- **Boundary qualification: 26/26 PASS.** Evidence:
  [`../../manifests/h7/evidence/h9-physical-boundary.log`](../../manifests/h7/evidence/h9-physical-boundary.log).
  Authorized delivery, untrusted containment, aggregate limiting, fail-closed
  withdraw, unregistered-state detection and full removal all have packet
  evidence. The earlier blocked attempt was a harness defect: `sudo -n`
  applied only to the first simple command, so `insmod` ran unprivileged and
  the error was discarded; the host mutations were unprivileged; port 4789
  was already owned by the VXLAN underlay; and the legacy End.DT6 action
  rejects a `lo` anchor (a veth pair is required).
- **Option A: 46/46 PASS.** Evidence:
  [`../../manifests/h7/evidence/h9-physical-option-a.log`](../../manifests/h7/evidence/h9-physical-option-a.log).
  The ten-item campaign covers isolated FRR activation, native/FRR
  coexistence with proto 99/196 identities, dynamic locator reception as
  proto 186, SRv6 delivery over the learned locator, withdrawal/non-delivery,
  restoration, bgpd restart from the persisted pathspace configuration with
  renewed delivery, the FRR-domain boundary/limiter, and complete removal.
  An overlapping-locator configuration is refused before mutation using the
  actual proto-99 kernel state; the existing boundary is untouched.

The off-device H7-C restart FAIL is superseded by the physical restart pass
(persisted config, ~7 s reconvergence, FIB and delivery restored). The modern
RFC 9252 VPNv6 service-SID positive control and the legacy transport
qualification were not re-executed in this session and remain open; no result
is claimed for them.
