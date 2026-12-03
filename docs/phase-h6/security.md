# H6 security boundary

The H6 policy is the measured H4 boundary reproduced as two owned chains. It
is an off-device implementation of that measured policy, not a complete
production security model.

## Owned objects

- `EDGEOS-SRV6-BOUNDARY` in mangle `PREROUTING`.
- `EDGEOS-SRV6-INNER` in filter `FORWARD`.
- `EDGEOS-SRV6-LIMIT` in mangle, when `rate-limit` is configured.
- Two head jumps: `-I PREROUTING 1 -j EDGEOS-SRV6-BOUNDARY` and
  `-I FORWARD 1 -j EDGEOS-SRV6-INNER`.
- Encapsulation routes, local SIDs and service-table routes with `proto 99`.
- Optional router-global `ip sr tunsrc` if `tunnel-source` is configured.

Every owned rule and head jump carries the `edgeos-srv6-owned` marker. The
exact jump and rule argv is saved in the owned state and used for removal in
reverse order. `status` canonicalizes live and saved rules and reports
`out_of_sync`; a failed apply records immutable residue and fails closed.
Unrelated firewall rules, routes and tables are never flushed.

## Boundary order

`EDGEOS-SRV6-BOUNDARY` (mangle PREROUTING):

1. for each authorized ingress/source pair and local SID: jump to
   `EDGEOS-SRV6-LIMIT`, then ACCEPT (the jump is omitted when no rate limit is
   configured);
2. local-locator DROP (underlay and non-underlay);
3. remote-locator DROP;
4. underlay-local RETURN and trusted-peer RETURN;
5. per service-route pair: service-prefix, multicast, link-local and derived
   service-link ACCEPT;
6. one `-i <service-if> DROP` per unique service device;
7. service-prefix RETURN;
8. scoped ICMPv6 ND solicitation RETURN;
9. trusted-peer source-containment DROP.

`EDGEOS-SRV6-LIMIT` (mangle), when configured:

1. one `-m limit --limit <pps>/sec --limit-burst <burst>` RETURN rule;
2. one DROP rule.

`EDGEOS-SRV6-INNER` (filter FORWARD):

1. per service-route pair: `-i <underlay> -d <service-prefix>
   -o <service-if>` ACCEPT;
2. each local and remote locator on the underlay ACCEPT;
3. `-i <underlay>` DROP.

The RETURNs resume the vendor parent policy. The chains are scoped to the
configured experiment underlay and service interfaces; they do not drop
production interfaces that are not configured.

## Packet-rate contract

- **Enforcement point:** mangle `PREROUTING`, at the first matching authorized
  ingress/source → local SID `/128` rule, before routing and `seg6_local`.
- **Aggregate:** every authorized SID rule jumps to the same
  `EDGEOS-SRV6-LIMIT` chain. That chain contains one `xt_limit` token bucket,
  so the allowance is shared across all SIDs, ingress interfaces and peers.
- **Independent of SRH:** the jump matches the destination `/128` only.
  SRH-bearing, SRH-less, Hop-by-Hop/Destination-Options and fragment traffic
  reach the same bucket.
- **Authorized-source interaction:** untrusted ingress/source traffic never
  enters the limiter; the local/remote locator DROP rules reject it without
  consuming the shared bucket.
- **Accounting:** the allow and drop rules carry distinct
  `edgeos-srv6-owned limit-allow` / `edgeos-srv6-owned limit-drop` comments.
  The boundary jump rule counts offered authorized SID traffic.
- **Burst:** `--limit-burst` grants the initial token allowance; `--limit pps`
  is the sustained rate.
- **Control traffic:** ND/RS/RA use link-local or multicast destinations, not
  a service SID, and bypass the limiter. ICMPv6 sent to a SID is service
  traffic and is limited with it.
- **No double count:** the exact `/128` match and the jump-then-ACCEPT pair
  guarantee one limiter traversal per authorized invocation. A decapsulated
  inner destination is a service prefix, not a SID.
- **Local/pre-encapsulation traffic:** locally originated and pre-encapsulation
  service traffic use the OUTPUT path and are not covered by this ingress
  limiter; local root is outside the qualified threat model.
- **Production policy:** only configured experiment SID destinations match;
  production firewall rules and counters are not modified.

## Fail-closed behavior

- Invalid configuration is rejected before mutation. The `commit:expression`
  validates only; the `end:` action applies the working configuration, and a
  runtime apply failure fails the `end` command and restores the previous
  owned state. The committed configuration stays committed and status reports
  the error.
- An apply withdraws old forwarding while the old boundary is still installed,
  then replaces the boundary once no owned forwarding is reachable, then
  installs new forwarding. A failed apply removes new forwarding, restores
  the boundary snapshot, and only then restores previous forwarding. If the
  boundary cannot be restored, forwarding stays withdrawn.
- Owned-chain reset deletes only rules carrying the ownership marker and
  refuses foreign rules in the owned chain names; no built-in chain is
  flushed. Jumps carry the marker and are re-inserted at the head.
- An interrupted journal is recovered by rollback or withdrawal; a new apply
  refuses while residue or an open journal exists.
- The module is loaded only from the exact artifact and is never
  force-removed; removal waits for reference count zero.

## Residual risks carried by name

- **SRH presence** is not expressible in the measured policy; an SRH-less
  packet to an authorized SID is accepted.
- **HBH subgates** were not re-run in H6; no extension-header subgate claim is
  made.
- **Outer non-first-fragment** behavior was not qualified. `CONFIG_NF_DEFRAG_IPV6=m`
  reassembles before mangle, so a working fragment-drop claim is not made
  without a counter-backed test.
- The H4 test-only **`h4u0`** untrusted-interface drop has no H6 analogue; H6
  does not create a test inject veth.
- There is **no `LOCAL`/filter-INPUT chain**; local delivery to a router
  address is not part of the qualified profile.
- The **stock-core validator residual** remains unwaived.
- H6 does not expose a SID externally, does not authorize a physical
  installation, and does not claim production security readiness or general
  SRv6 standards compliance.
