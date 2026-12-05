# H6-P2 closure physical results

Status: **PASS for the automated closure campaign; PRODUCTION RESTORED.**
This is the H6-P2 closure evidence; H6-P remains PARTIAL and its original
record is preserved separately. The separate verdicts are in
[`closure.md`](closure.md). Physical reboot, saved startup configuration, a
direct 0.1.8 multi-segment packet, TCP, and the residual security controls
listed below remain **NOT_TESTED**. No production activation, external SID
exposure, firmware or kernel change, security waiver, H7, merge, tag or
release was performed.

## Environment

- EdgeRouter ER-e50, EdgeOS 3.0.1 (`EdgeRouter.ER-e50.v3.0.1.5862409`),
  kernel `4.14.54-UBNT`.
- H4 macvlan/VXLAN transport for interfaces, namespaces and endpoints only.
  All SRv6 SIDs, routes and firewall state were created by the native EdgeOS
  package through `vyatta-cfg-cmd-wrapper`; no H4 forwarding state was used
  as truth.
- The production `config.boot` hash, host forwarding/Accept-RA, promiscuity
  and package/configuration state were compared before and after. Teardown
  passed the independent residual-state and physical-resource gates.

## Exact identities

- Qualified package source commit: `bb7a17006355c3cc63a0b76e979d0a51a0b231a2`.
- Campaign execution HEAD: `971cb7c` (H6-P2 harness).
- Module `srv6_core.ko`: 19,452 bytes; SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.
- `edgeos-srv6-kmod` 0.1.8 (`mipsel`): 10,132 bytes; SHA-256
  `97d14c1f3e1a0ad302500130ca62c7bac04f536bca5f278919aa2fdbdc7a8115`.
- `edgeos-srv6` 0.1.8 (`all`): 34,292 bytes; SHA-256
  `9edbdad08d7a9d60cd344aa1b1fbed7957d1283cca954acfbc0441cb6fb2eef1`.
- Production `config.boot` before and after:
  `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.
- The rejected 0.1.6 and 0.1.7 identities remain archived in
  `manifests/h6/package-0.1.6.json` and `package-0.1.7.json`.

## Package lifecycle

- The preserved 0.1.0 pair installed and a repeated install was inert: no
  module, proto-99 routes, EDGEOS-SRV6 chains or `service srv6` subtree.
- The 0.1.8 config package refused to configure against the 0.1.0 kmod
  (`dpkg -i` rc=1), then the 0.1.0 pair upgraded to the exact 0.1.8 pair.
  **PASS**.
- Native templates and opmode registered; all seven `show srv6` commands
  passed. **PASS**.
- Upgrade/rollback: 0.1.8 -> 0.1.0 -> 0.1.8. **PASS**.
- Removal and purge after verified withdrawal. **PASS**.

## Native configuration and lifecycle

The initial 0.1.8 apply reported `health: ok`, `configured: 1`,
`config_valid: 1`, three owned SIDs, one encapsulation route, one service
route, 19 boundary rules, four inner rules, two limit rules, two head jumps,
module references 4, `seg6_enabled: 1`, 5/5 observed routes, firewall
`in_sync: 1`, and configuration source `active`. **PASS**.

The transactional campaign then exercised, with every commit succeeding:

- a repeated identical commit as a no-op (limiter counters unchanged);
- a two-segment segment-list change, with the kernel route showing both
  segments in order in table 200;
- route-table replacement (table 200 to 201 and back);
- local-SID, service-route and trust-source additions and removals;
- disable/re-enable (state withdrawn, re-applied) and full subtree deletion.

**PASS**.

## Forwarding

- Single-segment End.DT6: a real UDP datagram was delivered to the service
  namespace (`RECEIVED 7 bytes` on 0.1.8; the 0.1.0 baseline path delivered
  `RECEIVED 10 bytes`).
- The two-segment encapsulation route was installed in table 200 with the
  segments in order, and the End.X SID was installed. A direct 0.1.8
  multi-segment End.X + End.DT6 packet was not re-sent; the earlier H6-P
  manual run on 0.1.0 delivered a multi-segment datagram (`RECEIVED 9
  bytes`). This is retained as prior evidence, not as a 0.1.8 packet claim.
- TCP was not exercised; the campaign used UDP.
- Withdrawal through disable, delete and package removal left no owned
  routes, SIDs, chains, module or state.

## Rate limit

The aggregate, destination-based limiter passed:

| Check | Offered | Allowed | Dropped |
|---|---|---|---|
| Below limit (10 pps) | 30 | 30 | 0 |
| Above limit | 120 | 85 | 35 |
| Burst | 12 | 9 | 3 |
| Aggregate over SID1/SID4 | 20 | 14 | 6 |
| 10 -> 5 pps update | 40 | 24 | 16 |

SRH-less and destination-option packets were counted (1 each); the HBH
probe produced zero limiter counters and is recorded as an observation, not
a pass. Removal left no limiter chain and the restored 10 pps policy was
re-applied. **PASS**.

## Security boundary

Counter-based controls passed:

- trusted SID traffic was accepted and delivered;
- an unauthorized source and an unauthorized SID were contained at the
  locator drop rule;
- remote-locator traffic was contained;
- untrusted ingress from the host-side namespace was dropped;
- the service-ingress pre-encapsulation policy dropped the dead-prefix send;
- underlay-local and host-to-router control pings passed.

Firewall health reported `in_sync: 1`; deleting a boundary rule and moving
the head jump each produced `out_of_sync`, and `reconcile-active` restored
the boundary. **PASS** for these controls.

## Closure security and fragment probes

A separate closure probe on the same 0.1.8 identities exercised the remaining
controls:

| Probe | Observation |
|---|---|
| SRH-less authorized SID | allow 1 / jump 1 |
| SRH-less unauthorized SID | locator drop 0→1 |
| Destination Options | allow 1 / jump 1 |
| Hop-by-Hop | 0/0/jump 0; rejected before the boundary; no policy claim |
| h4u1 → h4u0 untrusted ingress | generic rule counter 0→1 |
| Local End SID invocation | allow 1 / jump 1 in PREROUTING |
| Local non-SID delivery | vendor INPUT; limiter unchanged |
| Control and pre-encapsulation traffic | limiter unchanged |
| Missing owned state | state removed; reconcile restored health ok, 3 SIDs, 5 routes |
| Sender-fragmented inner datagram | delivered 1800 bytes; allow 2 / jump 2 |
| Unauthorized SID fragments | timeout; locator 0→1; limiter jump 0 as expected |
| Outer-fragment attempt | sent, not delivered; first fragment 1/1; residual |

The probe recovered cleanly, the production config hash was unchanged, and
the teardown/resource gate passed. The full private transcript is retained
outside the repository. The stock-core validator residual remains unwaived;
no public SID exposure was performed.

## Restoration and evidence

The campaign disabled/deleted the native subtree, withdrew the owned state,
removed and purged both packages, and verified that no `service srv6`
configuration, module, chain, route, namespace or `/var/lib/edgeos-srv6`
state remained. The production `config.boot` hash stayed
`92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`;
the host forwarding/Accept-RA/promiscuity baselines and production
invariants were restored, and the teardown resource gate passed. The full
console log and private evidence remain outside the repository.

## Defects found and corrected

Product defects:

1. **0.1.6 commit lifecycle.** The `commit:expression` applied the working
   configuration, then the commit post-hook read the still-unreadable active
   configuration, found the subtree absent and withdrew the state the commit
   had just installed. 0.1.7 made the expression validate only, applied the
   working configuration from `end:`, and made the post-hook select the
   working source inside a session and the active source outside one.
2. **0.1.7 active multi-value readback.** The active API returned a
   two-segment segment list as one space-separated quoted token; validation
   rejected the list. 0.1.8 parses multi-value leaves with `shellwords`,
   accepting both vendor layouts.

Earlier H6-P corrections remain fixed: `ipv6addr` -> `ipv6`, `multi:`
ordering, tag-node `node.def` placement, container `node.def` files,
`listNodes`/`returnValue(s)` quoting, commit-session environment loading,
deterministic gzip packaging, and fail-closed withdrawal with an audited
owned set and locked `reassert`.

H6-P2 harness corrections (not product defects): matching the live
`segs 2 [ ... ]` route format, offering a bounded rate above the updated
limiter, setting service-route `device` and `via` as separate Vyatta
commands, using a fresh wrapper session id per apply so a failed run cannot
be resumed as a stale partial delta, and using an explicit relative watchdog
window rather than a fixed wall-clock deadline.

## Residuals / non-claims

- Physical reboot, saved experimental startup configuration and `/var/lib`
  persistence across boot are **NOT_TESTED**; see
  [`reboot-runbook.md`](reboot-runbook.md).
- A direct 0.1.8 multi-segment End.X + End.DT6 packet and TCP delivery are
  **NOT_TESTED**. The earlier 0.1.0 manual multi-segment UDP delivery is the
  only multi-segment packet evidence.
- Outer non-first fragments were not delivered; inner fragments passed and
  unauthorized fragments were contained. HBH was rejected before the boundary
  (no policy claim); decoy non-delivery and external SID exposure remain
  **NOT_TESTED**. Local non-SID delivery is vendor INPUT; no additional INPUT
  chain is required for SID invocation.
- The limiter is aggregate/destination-based; HBH counters were zero
  (observation, not a pass); SRH presence remains inexpressible.
- The stock-core validator residual remains unwaived. No production
  readiness, standards-compliance, hardware-performance or security-waiver
  claim is made.
