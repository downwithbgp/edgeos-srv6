# H7 standing-authorization status

Status: **FOREIGN-SID PROTECTION MODEL IMPLEMENTED AND VALIDATED OFF-DEVICE;
PHYSICAL EXECUTION ATTEMPTED AND BLOCKED BY HARNESS ENVIRONMENT ISSUES;
ROUTER RESTORED TO THE PRODUCTION BASELINE.** No production disruption, no
kernel change, no security waiver.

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

## Physical attempt

`scripts/h7/physical_boundary.py` prepares a bounded ER-X experiment: a
temporary SID on the experimental `vxlan900` underlay, the boundary installed
through SSH, trusted/untrusted senders from the host, limiter, withdraw
refusal, conflict scan, and full cleanup.

The attempt did not reach execution: the host-side source-address add ran
without root (`Operation not permitted`) and the router-side `srv6_core` load
reported 0. The `finally` cleanup ran and the router was verified afterwards:

- `/config/config.boot` = `92aaf640…74cd` (baseline unchanged),
- `srv6_core` module count 0,
- `H7-FRR` chain count 0,
- `seg6local` route count 0,
- experiment files removed.

The script remains as the ready harness; it needs `sudo` on the host-side
address/route commands and a corrected module staging path before a rerun.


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

## Remaining work (not executed in this session)

- Physical Option A campaign (FRR activation, coexistence, dynamic locator,
  delivery, restart, restoration).
- bgpd restart reconvergence root cause (the H7-C open FAIL).
- Modern RFC 9252 reference with the correct `show bgp ipv6 vpn` hierarchy.
- Legacy transport qualification and Option C evaluation.
- Reboot campaign remains gated on explicit approval for the save/reboot.

The production router is at the verified baseline; standing authorization
remains available for the physical campaign once the harness fixes are made.
