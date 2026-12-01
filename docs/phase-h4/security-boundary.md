# H4 security boundary

Status: **PREPARED — OFF-DEVICE REHEARSAL PASS.** The boundary rules are designed and
rehearsed off-device; the kernel-generated authorized-SID positives pass. The raw
hand-built injections are recorded as UNSUPPORTED tool limitations, not security PASSes.
No physical execution is authorized.

## 1. Threat model and trust assumption

The experimental domain is reachable from Jayne over the existing isolated lab VXLAN. The
boundary must prevent:

- invocation of an experimental SID from a production, WAN or untrusted interface;
- invocation of an unauthorized SID from the trusted path;
- invocation of an authorized SID from an unexpected source;
- delivery of a decapsulated inner packet outside the intended service networks;
- SRH-less, fragmented or extension-header variants bypassing the policy;
- leakage of experimental locator prefixes into production routing.

The VXLAN is not authenticated. It is treated as a **single-peer trusted segment**; the
accepted outer source is restricted to the expected peer transfer/overlay address. The
owner must confirm that no other host or experiment can inject the VNI. This is risk
reduction, not peer authentication; the residual is recorded.

## 2. Effective enforcement point

SR-IV-B established that the outer encapsulated packet is not seen by the ordinary outer
`INPUT` or `FORWARD` hooks; the effective boundary is mangle `PREROUTING`. H4 therefore
uses mangle `PREROUTING` for the outer SID/locator policy and the filter `FORWARD` hook for
the decapsulated inner packet. This is **not** ordinary outer INPUT/FORWARD filtering.

## 3. ER-X boundary — temporary, production-table rules

A temporary `H4_BOUNDARY` chain is inserted first in mangle `PREROUTING`:

```
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-1>/128 -j ACCEPT
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-3>/128 -j ACCEPT
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-2>/128 -j ACCEPT
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 -d <erx-sid-4>/128 -j ACCEPT
-A H4_BOUNDARY -i <overlay> -d <erx-locator>/64 -j DROP
-A H4_BOUNDARY ! -i <overlay> -d <erx-locator>/64 -j DROP
-A H4_BOUNDARY -d <jayne-locator>/64 -j DROP
-A H4_BOUNDARY -d <overlay-local>/128 -j RETURN
-A H4_BOUNDARY -d <overlay-peer>/128 -j RETURN
# Service egress: visible only before seg6_input encapsulates the forwarded packet
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4000::/64 -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d ff00::/8 -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d fe80::/10
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4e01::/64 -j ACCEPT -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4000::/64 -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d ff00::/8 -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d fe80::/10
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4e02::/64 -j ACCEPT -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4000::/64 -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d ff00::/8 -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d fe80::/10
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4d00::/64 -j ACCEPT -j ACCEPT
-A H4_BOUNDARY -i h4e1i -j DROP
-A H4_BOUNDARY -i h4e2i -j DROP
-A H4_BOUNDARY -i h4decoyi -j DROP
-A H4_BOUNDARY -d 2001:db8:4000::/64 -j RETURN
-A H4_BOUNDARY -d 2001:db8::/32 -j DROP
```

The specific `ACCEPT` terminates the H4 chain for authorized experimental SIDs; the vendor
`PREROUTING` hooks are intentionally not invoked for that tuple. The underlay `RETURN`s are
defense in depth and require a pre-install check that the experimental catch-all contains no
underlay or production address.

A temporary `H4_INNER` chain is inserted first in filter `FORWARD`:

```
-A H4_INNER -i <underlay> -d 2001:db8:4000::/64 -o h4e1i -j ACCEPT
-A H4_INNER -i <underlay> -d 2001:db8:4000::/64 -o h4e2i -j ACCEPT
-A H4_INNER -i <underlay> -d 2001:db8:4000::/64 -o h4decoyi -j ACCEPT
-A H4_INNER -i <underlay> -d <erx-locator>/64 -j ACCEPT
-A H4_INNER -i <underlay> -d <jayne-locator>/64 -j ACCEPT
-A H4_INNER -i <underlay> -j DROP
-A H4_INNER -i h4u0 -j DROP
```

The decoy accept is required for the main-table SID self-test. The post-decap inner-chain
`-i` must be the real ingress (`eth0` on the legacy endpoint, `h4j0u` on the modern
endpoint), not the `End.DT6` route anchor (`h4a0`). The service-egress policy is enforced
in mangle `PREROUTING`, because the kernel's seg6 `ENCAP` input redirect encapsulates a
forwarded service packet before filter `FORWARD`; the PREROUTING policy allows the service
prefix and the ND/MLD/link-local control traffic, then drops other global service-egress
destinations. The H4-R1 rehearsal corrected both points.

The exact rule text, order, interfaces, sources, counters and removal sequence are in the
runbook. The rules are added with `ip6tables` directly; no EdgeOS configuration is committed
and no commit hook or persistence is installed.

## 4. Jayne boundary

SRv6 state, service tables, inner policy and the untrusted test are confined to `h4j0` and
the service namespaces. The host initial namespace carries two experimental locator routes,
the `h4j0` veth and a temporary `H4_HOSTFWD` filter chain. **The host production FORWARD
policy is DROP (Docker/tailscale); forwarding the experimental outer packets requires
temporary, prefix-scoped accepts. This is a physical-run prerequisite; the off-device
harness is namespace-confined and does not touch the host initial namespace.** The
physical chain is:

```
-A H4_HOSTFWD -s <erx-overlay>/128 -d <jayne-locator>/48 -j ACCEPT
-A H4_HOSTFWD -s <jayne-transfer>/128 -d <erx-locator>/48 -j ACCEPT
-A H4_HOSTFWD -s <erx-overlay>/128 -d <erx-locator>/48 -j ACCEPT   # End.X hairpin
```

This is a production-firewall change on Jayne and is part of the authorization package.
Enabling host forwarding (`all.forwarding=1`) is host-wide and can purge RA-learned default
routes; the runbook records the default route and `accept_ra`, verifies the default after
enabling and restores both. If Jayne's production default cannot be preserved, H4 must stop.

## 5. SRH-less, fragments and extension headers

- `-m rt ! --rt-type 4` does not match SRH-less traffic on the SR-IV-B x86-64 4.14.54
  guest; SRH-presence negation is not expressible with the stock matcher. H4 does not depend
  on it.
- An SRH-less packet to an authorized SID is accepted by the specific allow and processed
  by `End.DT6`; this is a recorded limitation, not a boundary failure.
- Destination Options forms may be delivered; a Hop-by-Hop header before the SRH is dropped
  by the native first forwarding router, not by the H4 firewall. The behavior is recorded,
  not claimed as a bypass.
- Sender-fragmented encapsulated datagrams are covered by the destination/ingress/source
  rules. A true outer non-first-fragment case remains a documented limitation.
- The post-decap inner `FORWARD` policy is counter-verified in the H4 rehearsal; the
  service-egress policy is enforced in mangle `PREROUTING` before the seg6 input redirect.

### H4-G pass criteria

| Case | Expected | PASS criterion |
|---|---|---|
| Trusted SRH-bearing to authorized SID | kernel-generated delivered; raw injection recorded | receiver + allow counter for H4-B/C/D; raw SRH frame UNSUPPORTED |
| Trusted SRH-less to authorized SID | recorded limitation | not decapped by the legacy End.DT6; not a security PASS |
| Trusted SRH-bearing to unauthorized locator SID | dropped | locator counter + no receiver |
| Trusted SRH-less to unauthorized locator SID | dropped | locator counter + no receiver |
| Untrusted SRH-bearing/SRH-less to authorized SID | dropped | untrusted counter + no receiver |
| Spoofed-source authorized SID | dropped | locator counter + no receiver |
| Sender-fragmented authorized/unauthorized | delivered / dropped | counters and receiver |
| Destination Options / Hop-by-Hop before SRH | recorded | behavior and counters |
| Inner permitted / unpermitted destination | delivered / dropped | inner counters |

The H4-R1 rehearsal passes the boundary negatives and the kernel-generated positive
End.DT6/inner delivery. The raw-injection trusted cases are recorded as `UNSUPPORTED`
tooling limitations; the kernel-generated H4-B/H4-C/H4-D paths are the positive controls.

## 6. Namespace containment and production-firewall authorization

- **Jayne:** off-device, SRv6 state and inner policy are namespace-confined. The physical
  run's host initial-ns forwarding requires the temporary `H4_HOSTFWD`
  production-firewall chain and host-wide forwarding changes. Separate authorization is
  required.
- **ER-X:** SIDs, the existing lab VXLAN and the SID routes are in the initial namespace;
  moving the VXLAN would change existing state. The temporary `H4_BOUNDARY`/`H4_INNER`
  rules touch the production firewall tables. The `all.seg6_enabled` value is the global
  gate; every interface's value is captured and all are 0 except the overlay in the planned
  run. Separate authorization is required.

If either production-firewall authorization is refused, H4 cannot proceed with the selected
transport. The fallback tunnel does not remove this requirement.

## 7. Stock-core validator residual

The module inserts the stock 4.14.54 SEG6 core. H4 is the first phase to expose that core to
packets from another system. The post-release validator and extension-header gaps remain
directly relevant and are not removed by the isolated topology. The residual remains
**unwaived**. The authorization gate must contain an explicit owner acknowledgement that
H4 exercises active SRv6 service with the unwaived residual; H4 acceptance is not a security
waiver.
