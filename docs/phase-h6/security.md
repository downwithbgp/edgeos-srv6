# H6 security boundary

The H6 policy is the measured H4 boundary reproduced as two owned chains. It
is an off-device implementation of that measured policy, not a complete
production security model.

## Owned objects

- `EDGEOS-SRV6-BOUNDARY` in mangle `PREROUTING`.
- `EDGEOS-SRV6-INNER` in filter `FORWARD`.
- Two head jumps: `-I PREROUTING 1 -j EDGEOS-SRV6-BOUNDARY` and
  `-I FORWARD 1 -j EDGEOS-SRV6-INNER`.
- Encapsulation routes, local SIDs and service-table routes with `proto 99`.
- Optional router-global `ip sr tunsrc` if `tunnel-source` is configured.

Every owned rule carries the `edgeos-srv6-owned` marker. The exact jump and
rule argv is saved in the owned state and used for removal in reverse order.
`status` compares live chains and jumps with the saved set and reports
`out_of_sync`; a failed apply records immutable residue and fails closed.
Unrelated firewall rules, routes and tables are never flushed.

## Boundary order

`EDGEOS-SRV6-BOUNDARY` (mangle PREROUTING), optional rate limit first:

1. trusted ingress/peer → each local SID ACCEPT;
2. local-locator DROP (underlay and non-underlay);
3. remote-locator DROP;
4. underlay-local RETURN and trusted-peer RETURN;
5. per service-route pair: service-prefix, multicast, link-local and derived
   service-link ACCEPT;
6. one `-i <service-if> DROP` per unique service device;
7. service-prefix RETURN;
8. scoped ICMPv6 ND solicitation RETURN;
9. trusted-peer source-containment DROP.

`EDGEOS-SRV6-INNER` (filter FORWARD):

1. per service-route pair: `-i <underlay> -d <service-prefix>
   -o <service-if>` ACCEPT;
2. each local and remote locator on the underlay ACCEPT;
3. `-i <underlay>` DROP.

The RETURNs resume the vendor parent policy. The chains are scoped to the
configured experiment underlay and service interfaces; they do not drop
production interfaces that are not configured.

## Fail-closed behavior

- Invalid configuration is rejected before mutation; the committed
  configuration stays committed and status reports the error.
- A failed apply removes new forwarding first, restores the firewall snapshot
  in forward order, restores an owned tunnel source, and records immutable
  residue.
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
