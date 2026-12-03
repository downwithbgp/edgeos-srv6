# H6-P physical results

## Environment

- EdgeRouter ER-e50, EdgeOS 3.0.1 (`EdgeRouter.ER-e50.v3.0.1.5862409`),
  kernel `4.14.54-UBNT`, taint 4097 before the campaign.
- H4 macvlan/VXLAN transport; the H4 harness was used for interfaces,
  namespaces and endpoints only. SRv6 forwarding state was created by the
  native EdgeOS configuration engine.
- Independent observer on Jayne: router/internet probes every 2 s; one
  internet-DOWN sample during the campaign, current state up.

## Package lifecycle

1. Verified package hashes and the exact module artifact on the target.
2. Installed `edgeos-srv6-kmod` and `edgeos-srv6` with `dpkg -i`; both
   configured successfully.
3. After installation, `srv6_core` was absent, no `proto 99` routes, no
   `EDGEOS-SRV6` chains, the production `config.boot` hash was unchanged,
   and the native `service srv6` subtree was absent. **PASS**.
4. Native templates loaded only after the tag-hierarchy and container
   definitions were corrected (below).
5. Removal and purge were executed after restoration. **PASS**.

## Native configuration

Configured through `/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper` under the
`vyattacfg` group, with the helper loading the vendor session environment:

- underlay and underlay-local;
- local locator, remote locator and segment list;
- an encapsulation route in a non-conflicting table;
- End, End.X and End.DT6 local SIDs;
- a service-table route to the service interface;
- a trusted peer source.

The commit succeeded after the template/API corrections. Active status
reported `configured: 1`, `config_valid: 1`, the module loaded, three owned
SIDs, one encapsulation route and one service route, 16 boundary rules,
4 inner rules and two head jumps. **PASS**.

## Forwarding

- Single-segment End.DT6: one UDP datagram was delivered to the service
  namespace (`RECEIVED 7 bytes`).
- Multi-segment End.X + End.DT6: one UDP datagram was delivered
  (`RECEIVED 9 bytes`).
- The native package owned the SIDs, routes, service-table routes and
  firewall chains; the H4 harness was not used to install forwarding state.

## Rate limit

A `rate-limit { pps 10; burst 5; }` policy was committed and the rule was
installed at the boundary head. The kernel reported:

```text
Warning: never matched protocol: ipv6-route. use extension match instead.
```

Thirty SRv6-encapsulated UDP datagrams were offered; the rule's packet
counter remained zero. **The rate limit is not qualified.** The match must be
replaced with a supported routing-header/extension match (for example the
`rt` match with the SRH type) and re-tested.

## Security boundary

The installed chains and head jumps were present and in the expected order;
the trusted source's SID traffic was accepted and delivered. Negative
controls (untrusted ingress/source, unauthorized SID, locator containment,
SRH-less traffic, fragments/non-first-fragments, HBH, LOCAL/INPUT) were not
executed and are **NOT_TESTED**. The stock-core validator residual remains
unwaived; no public SID exposure was performed.

## Lifecycle and restoration

- Native deletion and commit withdrew owned routes/SIDs/chains; the module
  drained normally and no owned state remained. **PASS**.
- Both packages were removed and purged. **PASS**.
- The production `config.boot` hash remained
  `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.
- H4 topology, namespaces, experiment links and host macvlan state were
  removed; host forwarding/Accept-RA baseline was restored and the parent
  promiscuity returned to 0.
- `show configuration commands` contains no `service srv6`; no startup
  configuration was saved.
- Physical reboot, upgrade/rollback and `/var/lib` persistence were not
  tested.

## Defects found and corrected during H6-P

1. `type: ipv6addr` is not a vendor type; use `ipv6`.
2. `multi:` must precede `type:`, not follow it.
3. Tag-node definitions belong at the tag parent's `node.def`, not
   `node.tag/node.def`; nested `service-table route` follows the same rule.
4. Container nodes `rate-limit`, `trust` and `service-table route` need
   `node.def` definitions.
5. `listNodes` emits space-separated, single-quoted tag names;
   `returnValue(s)` may quote leaf values. The adapter now strips and parses
   these forms.
6. Native commit expressions need the vendor configuration session
   environment; the helper now loads it from `getSessionEnv`.
7. Packages built with zstd could not be read by EdgeOS dpkg; the builder now
   uses deterministic gzip.
8. Withdrawal now audits the live owned set and fails closed; `reassert`
   takes the mutation lock.

## Open defects / residuals

- Rate-limit match (`ipv6-route`) is unsupported and currently ineffective.
- Firewall health reports `out_of_sync` because the saved/live rule
  normalization differs; the installed chains/jumps were present and
  forwarding worked. This must be normalized before a health claim.
- Operational status outside a configuration session defaults to the working
  API; `--source active` reports the committed state. The show template
  should use the active source or the helper should select it when no
  session exists.
- Security, upgrade, boot/post-hook and reboot qualification remain
  incomplete.
