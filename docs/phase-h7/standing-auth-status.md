# H7 standing-authorization status

Status: **PHYSICAL BOUNDARY QUALIFICATION PASS (26/26); PHYSICAL OPTION A
PASS (46/46); ROUTER RESTORED TO THE OLD PRODUCTION BASELINE.** The
production configuration later changed during the continuation session (not
performed by this session); see
[`production-baseline-change.md`](production-baseline-change.md). One
owner-executed recovery power cycle was required after a retry left the
management plane unresponsive; no campaign reboot, startup save, production
routing replacement or security waiver occurred.

This record covers the work done under the standing physical authorization.
It does not change the H6-P/H5 PARTIAL verdicts.

## Foreign-SID protection model (the blocking defect)

`scripts/h7/frr_boundary.py` implements a dedicated FRR-domain protection and
ownership boundary, separate from the native edgeos-srv6 boundary:

- Own chains `H7-FRR-BOUNDARY` (mangle), `H7-FRR-LIMIT` (mangle) and
  `H7-FRR-INNER` (filter); every rule carries the `h7-frr-owned` marker and
  only marked rules are ever deleted.
- Registered FRR SIDs are accepted only from configured trust sources and
  ingress interfaces; the whole FRR locator is default-dropped, including
  untrusted sources that the native boundary ignores.
- One aggregate limiter chain covers every registered SID; decapsulated
  service traffic is accepted only for registered service prefixes.
- Configuration-time validation rejects a FRR locator overlapping a native
  locator, a SID colliding with a native SID, a SID outside the FRR locator,
  and overlapping service prefixes. Protocol numbers are treated as metadata.
- `withdraw` fails closed while any registered SID is still installed or any
  unregistered state exists inside the FRR locator; forwarding is removed
  before protection.
- The protection jump is asserted first in PREROUTING/FORWARD and displacement
  is detected and re-asserted once (bounded).
- `scan` reports unregistered FRR-domain state and foreign state inside native
  locators without touching it.

## Validation

- `test/h7/test_frr_boundary.py`: **15/15 PASS** (plan, marker, limiter,
  validation conflicts, withdraw refusal, conflict scan).
- `scripts/h7/scenarios/h9-boundary-live.py` (disposable host namespaces,
  modern VRF End.DT46 egress): **9 PASS / 0 FAIL** — install/verify, jump
  first, authorized delivery (rx=1), untrusted containment (no new rx),
  aggregate limiter (delta 8 of 40), withdraw refused while the SID is
  installed, unregistered-state detection, ordered withdrawal, chain removal.
  Evidence: [`../../manifests/h7/evidence/h9-boundary-lab.log`](../../manifests/h7/evidence/h9-boundary-lab.log).

## Physical boundary qualification (EXECUTED, 26/26 PASS)

`scripts/h7/physical_boundary.py` was corrected and executed on the ER-X.

Root causes of the earlier blocked attempt:

- the SSH helper prefixed only the first simple command with `sudo -n`; the
  module `insmod` and the route commands after `;` ran unprivileged, so the
  module count was legitimately 0 and the load error was discarded by
  `|| true`;
- the host address/route commands were not privileged;
- the staged module was not hash/size verified before the load;
- the inner receiver used port 4789, which the VXLAN underlay owns, and a
  route through `lo` is rejected by the legacy dataplane; the working anchor
  is a veth pair with the service address on the peer;
- SRv6 input requires `all.seg6_enabled=1` and `vxlan900.seg6_enabled=1`.

Executed evidence: [`../../manifests/h7/evidence/h9-physical-boundary.log`](../../manifests/h7/evidence/h9-physical-boundary.log).

| Case | Result |
|---|---|
| Protection installed and verified before the SID exists | PASS |
| Qualified module identity (SHA-256 `25488f45…a32`, 19,452 bytes) staged and verified | PASS |
| `insmod` exit status 0 and `/proc/modules` presence verified independently | PASS |
| Trusted source delivery on hardware | PASS (`rx=1`) |
| Untrusted source containment | PASS (no new delivery; locator DROP counted) |
| Aggregate limiter (40-packet burst) | PASS (9 returned, 32 dropped) |
| Withdraw refused while the SID is installed | PASS |
| Conflict scan reports unregistered hardware state | PASS |
| Production config hash unchanged; module/routes/chains/files removed | PASS |

## Physical Option A (EXECUTED, 46/46 PASS)

`scripts/h7/physical_option_a.py` executed the ten-item campaign on the ER-X
with the exact module, the qualified FRR 10.7.1 runtime under pathspace `h7`,
an isolated BGP peer (host FRR 10.7.1, port 1790) and bgpd on router port 1179.
The vendor bgpd on 179 was never restarted or replaced.

Executed evidence: [`../../manifests/h7/evidence/h9-physical-option-a.log`](../../manifests/h7/evidence/h9-physical-option-a.log).

| Objective | Result |
|---|---|
| 1. Isolated FRR daemon activation | PASS — pathspace `h7`, private config/run dirs, port 1179 |
| 2. Native (proto 99) and FRR (proto 196) coexistence | PASS — distinct SIDs and locator domains |
| 3. Dynamic locator advertisement/reception | PASS — IPv6 BGP session up in 4 s |
| 4. Actual kernel FIB installation | PASS — `2001:db8:9001:400::/64 … proto 186` |
| 5. SRv6 delivery over the learned locator | PASS — 3/3 datagrams through native End.DT6 → BGP locator → host End.DT6 |
| 6. Withdrawal and non-delivery | PASS — FIB route withdrawn, 0/5 delivered |
| 7. Restoration and recovery | PASS — route and 3/3 delivery return |
| 8. bgpd restart from persisted config | PASS — 7 s reconvergence, FIB and 3/3 delivery; `write memory` written only to the pathspace |
| 9. FRR boundary and aggregate limiter | PASS — protection installed before the FRR SID; trusted delivered, untrusted contained, 32/40 dropped, fail-closed withdraw, conflict scan |
| 10. Withdrawal, removal and restoration | PASS — production hash unchanged, module/routes/chains/packages/runtime removed |

Ownership conflict prevention: an overlapping FRR locator
(`2001:db8:9001:300::/64`) is refused before mutation because the controller
now derives native ownership from the actual proto-99 kernel state; the
existing boundary remains intact.

Recovery note: one retry left the management plane unresponsive while the
isolated FRR set was starting (ICMP answered; SSH and HTTP did not). The owner
power-cycled the router. The post-boot audit showed the production
configuration hash unchanged, no module/routes/chains, a dangling runtime
symlink under `/usr/lib` (removed), and packages in the baseline `rc` state.
The final 46/46 campaign was then executed from that clean boot. The harness
now gates on `MemAvailable >= 100 MB` and load <= 2.0 before mutation and
uses bounded logging.

Restoration audit after the campaign:

- `/config/config.boot` = `92aaf640…74cd`;
- `srv6_core` module count 0; `seg6local`/proto-99 route count 0;
- `H7-FRR` chain count 0; no `/usr/lib/edgeos-frr` symlink or `/tmp/h7opt`;
- native packages back to `rc` (files removed); vendor bgpd still on 179.


## Modern RFC 9252 reference (h9_06 status)

The documented hierarchy is correct: `show bgp ipv6 vpn` works (it is not an
unknown command), and the VPN address family is `address-family ipv6 vpn`
(not `vpnv6 unicast`). The earlier "unknown command" result was a CLI-name
error, not evidence that VPNv6 is unsupported. A session with
`address-family ipv6 vpn` established.

The per-VRF SRv6 configuration
`router bgp <AS> vrf <VRF>` / `address-family ipv6 unicast` /
`segment-routing srv6` / `locator <locator>` is accepted and stored, but in
the minimal test no per-VRF SID was allocated (`show segment-routing srv6
sid` empty, no kernel seg6local route), because the VRF BGP instance had no
route-target import/export or explicit SID export and no VPNv6 route
exchange. Bidirectional VPNv6 SRv6 service delivery is therefore still
unproven. Evidence: `manifests/h7/evidence/h9-modern-vpn.log`.

## Remaining work (status updated by Continuation 2)

- Physical Option A campaign — **executed** (46/46) on the old baseline.
- bgpd restart reconvergence — **executed** physically and off-device.
- Modern RFC 9252 reference — **executed off-device** (43/43); physical
  per-VRF service SID remains blocked by the frozen kernel.
- Legacy transport — **executed off-device** (49/49); Option C feasibility —
  **executed off-device** (17/17).
- Reboot campaign remains gated on explicit approval for the save/reboot.

The production router was at the verified old baseline at the end of the
physical campaign. The baseline changed during the continuation session
(not by this session); any further physical work must re-baseline with the
owner. See [`production-baseline-change.md`](production-baseline-change.md).

## Continuation 2 — off-device execution and baseline change

The modern RFC 9252 positive control (43/43), legacy transport (49/49),
resource-aware lifecycle lab (23/23) and Option C global-table feasibility
were executed off-device. The physical receive matrix was not executed
because the production configuration changed during the session:

- new `/config/config.boot` SHA-256
  `de58ca9955423d733c7d5a84f8f80f1c73751e66191c6bab4947fc681089a2cc`
  at 2026-12-04 04:47:30 UTC;
- backup `/config/config.boot.pre-legacyless-20261204T044522Z`;
- the change was not performed by the H7 harness and contains no
  `srv6`/`segment-routing`/`edgeos-frr` keyword;
- no physical mutation was performed after the change; the read-only state
  is `all=0`, `default=0`, underlay `seg6_enabled=0`, no module, no
  `seg6local` route and no H7 chain.

The old 26/26 and 46/46 records remain valid for the old baseline. The
router is no longer at that baseline; physical work must re-baseline with
the owner. See
[`production-baseline-change.md`](production-baseline-change.md).
