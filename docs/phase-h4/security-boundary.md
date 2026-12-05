# H4 security boundary

Status: **EXERCISED IN THE BOUNDED PHYSICAL H4 RUN.** The boundary rules were installed,
counter-verified and removed under the qualified procedure. The four raw-injection and
extension-header observations remain classified, not security PASS results; the stock-core
residual is unwaived. See [`results.md`](results.md).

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
-A H4_BOUNDARY -i h4e1i -d fe80::/10 -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4e01::/64 -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4000::/64 -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d ff00::/8 -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d fe80::/10 -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4e02::/64 -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4000::/64 -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d ff00::/8 -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d fe80::/10 -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4d00::/64 -j ACCEPT
-A H4_BOUNDARY -i h4e1i -j DROP
-A H4_BOUNDARY -i h4e2i -j DROP
-A H4_BOUNDARY -i h4decoyi -j DROP
-A H4_BOUNDARY -d 2001:db8:4000::/64 -j RETURN
-A H4_BOUNDARY -i <overlay> -p ipv6-icmp --icmpv6-type 135 \
    -m comment --comment h4-nd-solicit -j RETURN
-A H4_BOUNDARY -i <overlay> -s <jayne-transfer>/128 \
    -m comment --comment h4-source-contain -j DROP
```

The specific `ACCEPT` terminates the H4 chain for authorized experimental SIDs; the vendor
`PREROUTING` hooks are intentionally not invoked for that tuple. The underlay `RETURN`s are
defense in depth; the earlier broad documentation-prefix catch-all is removed, so there is
no catch-all to pre-check. The final source-scoped containment follows the exact allows.

Two rules were added by the R2 review and are counted for the negative tests:

- `h4-nd-solicit` returns ICMPv6 Neighbor Solicitation on the overlay interface only. A
  solicitation is sent to the solicited-node multicast group, not to the unicast underlay
  address, so the underlay `RETURN`s cannot exempt it; without this rule the transport's own
  neighbor discovery is dropped by the source containment.
- `h4-source-contain` is the **final** containment: traffic from the trusted experimental
  source that matches no exact allow is dropped and counted. Traffic from outside that
  source returns to the parent production policy instead of being dropped by a broad
  documentation-prefix rule. The earlier `-d 2001:db8::/32 -j DROP` is removed.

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

## 4. Jayne boundary — namespace-confined macvlan attach

SRv6 state, service tables, inner policy and the untrusted test are confined to `h4j0` and
the service namespaces. **There is no initial-namespace forwarding change, no
`accept_ra` change, no production default-route change, no initial-namespace locator route
and no `H4_HOSTFWD` chain.** The `H4_HOSTFWD` plan of the earlier design is eliminated.

The only initial-namespace mutations are the attach itself and its move:

```
ip link add link vxlan900c name h4j0u type macvlan mode private
ip link set h4j0u netns h4j0
```

The macvlan has a **distinct MAC**; it does not share the parent's address or link-local.
While it exists the parent reports `promiscuity 1`; the flag returns to 0 when the attach is
deleted and the rehearsal asserts both states. The VXLAN VNI, remote, local, port, MTU,
addresses and permanent FDB entry are never changed.

The experimental namespace can inject arbitrary L2/L3 frames into the lab segment with the
attach MAC, and the macvlan path runs below the parent netfilter, so the host firewall does
not inspect it in either direction. This is bounded by the single-peer lab trust, the
experimental namespace and the exact `h4j0` boundary; it is recorded as a residual and is
not claimed to be bounded by the host policy.

IPvlan was rejected for this transport on runtime evidence: it dispatches ingress by
destination L3 address, so SID-addressed transit frames are passed to the parent stack. The
selection is recorded in `spec/h4-r2/design.md` §2.1–§2.2 with the measurement in
`manifests/h4/evidence/r2-transport-selection.log`.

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

- **Jayne:** off-device and physical, SRv6 state and inner policy are namespace-confined to
  `h4j0`. The physical run needs only the temporary macvlan attach and its transient parent
  promiscuity. No initial-ns forwarding, `accept_ra`, default-route or `H4_HOSTFWD` change
  is required.
- **ER-X:** SIDs, the existing lab VXLAN and the SID routes are in the initial namespace;
  moving the VXLAN would change existing state. The temporary `H4_BOUNDARY`/`H4_INNER`
  rules touch the production firewall tables. The matrix measured `all.seg6_enabled` and
  the ingress `seg6_enabled` as **not required** (S0 0/0 passes every path); the reviewed
  invocation pins `H4_ALL_SEG6=0 H4_UL_SEG6=0 H4_SKIP_TUNSRC=1`: `seg6_enabled` is
  written to 0 for the run and restored to the recorded value, so no global SRH-reception
  exposure is introduced. IPv6
  forwarding **is** required (`all.forwarding=1` and the overlay `forwarding=1`) and is a
  separate authorization.

If either production-firewall authorization is refused, H4 cannot proceed with the selected
transport. The fallback tunnel does not remove this requirement.

## 7. Stock-core validator residual

The module inserts the stock 4.14.54 SEG6 core. H4 is the first phase to expose that core to
packets from another system. The post-release validator and extension-header gaps remain
directly relevant and are not removed by the isolated topology. The residual remains
**unwaived**. The authorization gate must contain an explicit owner acknowledgement that
H4 exercises active SRv6 service with the unwaived residual; H4 acceptance is not a security
waiver.
