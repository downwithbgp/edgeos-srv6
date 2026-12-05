# H7 Option C — legacy-compatible service provisioning feasibility

Status: **PASS 17/17 OFF-DEVICE** — feasibility demonstrated for a single
global-table SRv6 service plane on a VRF-less FRR PE. This is **not** a VPNv6/VRF
implementation and not a physical ER-X service qualification.

Evidence:
[`../../manifests/h7/evidence/h9-option-c-global-table.log`](../../manifests/h7/evidence/h9-option-c-global-table.log).

## 1. Question

Can the stock ER-X participate as a dynamic IPv6 service PE even though the
frozen kernel has no Linux VRF/End.DT46? Separate ingress encapsulation from
local service termination and trace the actual BGP/Zebra/kernel programming
path.

## 2. Paths traced

| Path | Finding |
|---|---|
| Per-VRF `sid vpn export` | Requires a BGP VRF instance and a VRF-backed `End.DT6`/`End.DT46` service SID. The modern reference proves it works on a VRF-capable kernel; the frozen kernel has no VRF. |
| Global-table `sid export` | Works without a VRF. `bgp_srv6_unicast_ensure_afi_sid()` requests a SID; `bgp_srv6_unicast_sid_endpoint()` installs `End.DT6` on `sr0` with the default table (`table main`); the route is advertised in IPv6 unicast with the Prefix-SID attribute when the neighbor has `encapsulation-srv6`. |
| Ingress encapsulation | The peer's `bgp_zebra_update_srv6_encap_routes()` installs `encap seg6 mode encap segs <SID>` in the global table when it receives the Prefix-SID. This is dynamic; no manual remote encap route is used. |
| Local termination | The legacy kernel's classic `End.DT6 table main` action decapsulates into the global table. H6-P3 already qualified the classic table-based End.DT6 on the frozen module; the global-table prototype exercises the same action on the modern host kernel. |
| Per-VRF service on a VRF-less kernel | Not available without a narrow FRR dataplane adaptation that maps a BGP VRF instance to a plain table and advertises a table-based SID. No such change was implemented; this remains the blocker for multi-tenant VPN on the stock kernel. |

## 3. Executed prototype

Two disposable containers, no fake VRF:

- PE: global IPv6 unicast, `sid export auto`, service prefix
  `2001:db8:c100::/64`, locator `2001:db8:c1::/64`, `sr0` anchor, a `svc0`
  veth to a customer namespace.
- Peer: IPv6 unicast peer, static locator reachability (`2001:db8:c1::/64`
  via the PE underlay), no service SID export.
- Both neighbors: `encapsulation-srv6`; `disable-connected-check`.

Observed:

- PE allocates `2001:db8:c1:0:1::`, behavior `End.DT6`, context
  `VRF 'default'`.
- Kernel installs `2001:db8:c1:0:1::  encap seg6local action End.DT6 table
  main dev sr0 proto bgp`.
- PE's local service route carries `Local SID`.
- Peer receives `Remote SID: 2001:db8:c1:0:1::` and installs
  `2001:db8:c100::/64  encap seg6 mode encap segs 1 [ 2001:db8:c1:0:1:: ]
  ... proto bgp`.
- UDP delivery from the peer to `2001:db8:c100::1` through the SID.
- Withdrawal removes the peer route/encapsulation and non-delivery follows;
  restoration reinstalls it and delivery recovers.
- `bgpd` restart reallocates the SID, reinstalls the endpoint and the peer
  encapsulation, and delivery recovers.

## 4. Result summary

17/17 checks passed: session, SID allocation, `End.DT6 table main` endpoint,
local SID on the route, peer remote SID and dynamic encapsulation, UDP
delivery, withdrawal/non-delivery, restoration/delivery, bgpd restart and
renewed delivery.

## 5. Pitfalls found

1. **Do not advertise the locator in the same SRv6 export AF.** With
   `sid export auto`, a `network <locator>` route also receives a SID; the
   peer then installs an encap route for the locator itself, causing
   recursion and `ENETDOWN`. Use static/IGP locator reachability, as the
   prototype does. (The locator is underlay state, not a service route.)
2. **A permit-only `sid export ... route-map` suppressed advertisements in
   this build** when combined with `encapsulation-srv6`; the prototype does
   not use the route-map filter. A correct future filter needs a permit-all
   fallback and explicit verification of the advertisement.
3. **A harness defect, not an FRR behaviour:** an earlier version of the
   harness generated a literal `{peer}` in the config instead of the neighbor
   address, so the startup `encapsulation-srv6` flag was never exercised.
   With the corrected f-string the flag is effective from the startup config;
   the runtime re-application was removed. No FRR defect is claimed.
4. The SID may be allocated after the first UPDATE; a soft re-advertisement
   is used to make the test deterministic.

## 6. Verdict

- **Global-table SRv6 service signaling: FEASIBLE** on a VRF-less FRR 10.7.1
  PE with the frozen kernel's classic `End.DT6 table main`.
- **Remote VPNv6 import / per-VRF service SID: BLOCKED on the frozen kernel**
  because there is no VRF/End.DT46 and no table-only BGP VRF mapping.
- **Multi-service isolation:** not provided by the global-table path without
  separate prefixes/route policy; it is not a tenant VPN.
- **Narrow FRR change:** a table-only BGP VRF mapping could make per-VRF
  service signaling possible, but it was not implemented or prototyped in
  this session. The existing FRR VRF abstractions do not cover it without a
  Linux VRF device.

## 7. Scope

The prototype runs on the modern host kernel. The frozen legacy kernel's
classic End.DT6 table termination is separately qualified by H6-P3. A full
Malta end-to-end Option C run was not executed in this session. No fake VRF,
manual remote encapsulation route, cross-service fallback or proprietary BGP
implementation is used.


## 8. Physical execution on the ER-X (2026-12-04)

Status: **EXECUTED — CONTROL PLANE AND CONTAINMENT PARTIAL; PEER DATA
PLANE BLOCKED.** Baseline `d5dc3a0b…`; evidence
[`../../manifests/h7/evidence/h7p-physical-option-c.log`](../../manifests/h7/evidence/h7p-physical-option-c.log);
result **45 pass / 10 fail**. No full data-plane or VPN/VRF claim is made.

Passed: the preflight/staging/guard; the dynamic global-table End.DT6 SID
`2001:db8:9001:a00:1::`; the classic `End.DT6 table 254` (the main table
by number); the locator-wide boundary before SID activation; the
unregistered-SID block; the boundary refresh with the allocated SID; the
Prefix-SID attribute and `Remote SID` at the isolated peer; the explicit
import/export prefix filters; the unauthorized-prefix rejection; the
inner decoy containment; the aggregate limiter counters; `withdraw`
refusing while the SID is installed; the service withdrawal/non-delivery;
the bgpd restart/SID reallocation; the complete withdrawal and boundary
removal; the experiment-state removal; the unchanged production
configuration; the vendor BGP and management listeners.

Blocked: the peer's dynamic `encap seg6` installation. The peer bgpd
reports the next hop `fd42:900::1` inaccessible even though its zebra
has the connected route and a host `/128` route; consequently the peer
route is not installed and UDP/TCP delivery, reverse import and
restore/restart delivery are not proven. The positive boundary probe was
accepted by the outer per-SID and inner chains (counters incremented),
but the receiver-log check was an inode artifact; the service data plane
is therefore not claimed. The off-device 17/17 remains the data-plane
reference. The physical run proves the control plane, protection
ordering and containment inputs; it does not prove end-to-end delivery.
