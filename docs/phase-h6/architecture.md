# H6 architecture

## Layers

```text
EdgeOS configuration
  service srv6 ...          templates/service/srv6/**
        |
        | end: reconcile-working
        | commit:expression: validate-working
        v
my_cli_shell_api / JSON config source
        |
        v
normalization -> validation -> plan -> owned state/journal -> argv runner
        |                                        |
        |                                        +-- EdgeOS::SRV6 boundary/inner
        +-- service tables, local SIDs, encapsulation routes, optional tunsrc
        v
kernel: srv6_core, routes/SIDs/tables, ip6tables
```

The implementation is self-contained in `src/h6/vyatta-srv6`; the native
templates dispatch to it. The `commit:expression` validates the working
configuration without mutation; the `end:` action applies it after the commit,
so a runtime failure fails the `end` command and rolls the owned state back.
The commit post-hook at
`/config/scripts/commit/post-hooks.d/90-edgeos-srv6` reconciles the working
configuration inside a configuration session (the active configuration is not
yet readable from the post-hook) and the active configuration outside one. On
boot, the vendor configuration system applies
`/config/config.boot` and runs the post-hooks; the exact vendor boot hook is
verified during physical integration.

## Ownership

- Routes and SIDs carry `proto 99` and are removed by exact prefix/table/SID.
- The firewall owns only `EDGEOS-SRV6-BOUNDARY` (mangle PREROUTING),
  `EDGEOS-SRV6-INNER` (filter FORWARD) and, when configured,
  `EDGEOS-SRV6-LIMIT` (mangle), with the `edgeos-srv6-owned` marker.
- The exact jump and rule argv is saved in the owned state and used for
  removal in reverse order. Owned-chain reset deletes only marked rules and
  refuses foreign rules in the owned names. `status` canonicalizes live and
  saved rules and reports `out_of_sync`; a failed apply records residue and
  fails closed.
- The tunnel source is optional and router-global. If configured, its previous
  value is snapshotted and a conflicting owner is refused.
- The module is loaded only from the exact artifact and removed only at
  reference count zero; forced removal is never used.

## Boundary order

The boundary reproduces the measured H4 chain order with a shared limiter:

1. authorized ingress/source → local SID: jump to `EDGEOS-SRV6-LIMIT`, then
   ACCEPT;
2. local-locator DROP;
3. remote-locator DROP;
4. underlay-local and peer RETURNs;
5. per service-route pair: service-prefix and multicast/link-local/link
   ACCEPTs;
6. one `-i <service-if> DROP` per unique service device;
7. service-prefix RETURN;
8. scoped ND solicitation RETURN;
9. peer source-containment DROP.

`EDGEOS-SRV6-LIMIT` contains one `xt_limit` token bucket and one DROP rule.
All authorized SID rules jump to the same chain, so the allowance is aggregate
across SIDs, ingress interfaces and peers. Matching is by destination `/128`
only, independent of SRH presence; unauthorized traffic is dropped by the
locator rules without consuming the bucket. The inner chain accepts only the
configured service prefixes and locators on the real underlay ingress, then
drops that ingress.

## H4 deviations carried explicitly

- The H4 test-only `h4u0` untrusted-interface drop has no H6 analogue; H6 does
  not create a test inject veth.
- H6 has no `LOCAL`/filter-INPUT chain. Local delivery to a router address is
  not part of the qualified profile; service tables route to interfaces.
- The outer non-first-fragment case was never qualified.

## Known implementation boundary

The off-device tests replace the command runner and configuration API. They
prove the model, command graph, ownership and lifecycle; they do not prove
hardware forwarding or the exact vendor API active-family names. The minimum
physical integration test is in
[`../../spec/h6/requirements.md`](../../spec/h6/requirements.md).
