# H6-P — physical campaign design

## 0. Review resolution (blocking findings)

This revision resolves the independent review's blocking findings:

- **Topology:** the campaign uses the H4 two-endpoint plan: ER-X locator
  `2001:db8:9001:100::/64` (End.DT6 `.1`, End.X `.2`, End `.4`), Jayne
  locator `2001:db8:9001:200::/64` with peer SID `.1`, service prefix
  `2001:db8:4000::/64` on `h4e1i` (link `2001:db8:4e01::/64`), and a distinct
  encapsulation prefix `2001:db8:5000::/64` in table 200. `remote-locator`
  and the peer SID are explicit; the H4 host `h4j0` is the client.
- **Restoration:** product withdrawal now deletes jumps with the correct
  rule-spec form, audits the live owned route/SID/chain/jump set, preserves
  state when the module is referenced, and fails closed on residual state.
  The campaign pass criterion is the independent live audit, not the
  reconciler's exit status.
- **Watchdog:** the design is specified in §2a below: device-local arming,
  heartbeat, hard deadline, restore scope, evidence and disarm. `reassert`
  now takes the mutation lock.
- **Recovery readiness:** the first authorized mutation is install → minimal
  native apply → disable/withdraw → independent live audit → clean reinstall;
  no forward work starts before that cycle passes.
- **Confirmation:** the consolidated record carries owner presence, wired
  recovery access, exact rule-set approval, duration/packet caps, abort
  authority, single-peer confirmation and Jayne-side invariants.
- **seg6 reception:** enabling the underlay `seg6_enabled` is an explicit
  owned change with prior-value restore and an SRH-present/absent control.
- **Commit failure:** each commit fingerprints owned state before/after,
  treats a refused commit as potentially mutating, and compares working vs
  active. A cross-subtree failure-after-`end:` case is included.
- **Route collisions:** preflight captures every planned prefix/table and
  refuses a non-`proto 99` collision before mutation.
- **Rate limit:** enforcement uses SRv6 routing-header traffic (`-p
  ipv6-route`); plain IPv6 traffic is the preservation control.
- **Upgrade/reboot:** no 0.1.1 artifact and no boot unit exist. Upgrade/
  rollback and physical reboot are **NOT_TESTED**; the vendor loader's
  `end:` path is named and the missing boot-time full reconcile is a
  prerequisite/residual.
- **Missing owned state:** missing rule/jump/flushed-chain/absent-state
  behavior is tested; if reconciliation cannot restore rules, the campaign
  records the residual and uses explicit withdraw/reconcile.

## 2a. Device-local watchdog

The controller stages `/tmp/h6p/recover.sh` and arms a device-local
`systemd-run --on-active=<hard-stop>` timer (or a recorded `nohup` fallback)
before the first mutation. The controller writes a heartbeat containing the
generation, boot identity and a device-local monotonic timestamp. The
watchdog triggers on a stale heartbeat, the hard deadline or an explicit
abort, runs the same restore script, and records its own log. The restore
script refuses foreign objects, removes only experiment-owned native state
and packages, never forces a module or package removal, and preserves
evidence on failure. The controller disarms the watchdog only after a
verified clean restore.


## 1. Campaign architecture

The campaign is a bounded, evidence-producing physical qualification of the
already-qualified H6 implementation. It reuses the H4 macvlan/VXLAN topology
and the EdgeOS device itself, but native `service srv6` state is created only
through the EdgeOS configuration engine.

Layers:

```text
Jayne host                          EdgeOS ER-X
  controller / evidence               native configuration engine
  independent observer                /opt/vyatta/sbin/vyatta-srv6
  h6j0 client namespace               kmod + config packages
  vxlan900c macvlan                   H4-derived experiment topology
        |                                   |
        +---------- VXLAN 900 underlay -----+
```

The controller is the only mutation entry. It holds a single-authorization
record, a bounded wall/monotonic window, a device-local watchdog and a
fail-closed restore path. The independent observer is outside the controller
and the router.

## 2. Authorization and safety

Before mutation the controller verifies and records:

- exact device fingerprint and package identities;
- package hashes and platform gate;
- a private production configuration/package/invariant snapshot;
- recovery ownership, restore commands and package artifacts;
- an independent observer with a clean readiness sample;
- a single authorization record containing the approved scope, test IDs,
  window bounds, restoration deadline, controller/harness hashes and the
  maintainer confirmation;
- package-manager idleness and resource gates.

The window starts at the first authorized mutation, not at a clock time. A
hard stop ends forward work with a restoration reserve. The device-local
watchdog can restore only experiment-owned state; it refuses foreign objects
and never uses forced package/module removal. Forward mutation is serialized
by a lock. The controller installs an EXIT/INT/TERM trap that runs restore
once.

## 3. Topology and native configuration

Reuse the H4 topology names and interfaces (`vxlan900`, `h4e1i`, `h4a0`,
`h4e1`/`h4e2` service namespaces and the H4 host client namespace) without
using the H4 firewall/routes/SIDs as forwarding truth.

Native configuration is applied with
`/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper` (begin/set/commit/end), never by
directly creating the SRv6 routes/SIDs. The configuration model is:

```text
service {
    srv6 {
        underlay vxlan900
        underlay-local <private>
        locator lab { prefix 2001:db8:9001:100::/64 }
        segment-list one { segment 2001:db8:9001:100::1 }
        segment-list two { segment 2001:db8:9001:100::2
                           segment 2001:db8:9001:100::1 }
        route 2001:db8:4000::/64 { segment-list one table 100 device vxlan900 }
        local-sid 2001:db8:9001:100::1 { behavior end-dt6 table 100 device h4a0 }
        local-sid 2001:db8:9001:100::2 { behavior end-x nh6 <private> device vxlan900 }
        local-sid 2001:db8:9001:100::4 { behavior end device h4a0 }
        service-table 100 {
            route 2001:db8:4e01::/64 { device h4e1i via 2001:db8:4e01::2 }
        }
        trust { source <private-peer>/128 }
        rate-limit { pps <low> burst <low> }
    }
}
```

The exact private underlay/peer values come from the private environment and
are never committed. The public documentation uses 2001:db8 addresses.

## 4. Native lifecycle and transaction checks

1. Install both packages; verify no module, routes/SIDs, chains or config
   change.
2. Verify native template load and operational command registration.
3. Apply a minimal native configuration and commit.
4. Verify working/active API visibility, kernel module, SIDs, routes, tables,
   firewall ownership, head jumps, `seg6_enabled` and operational output.
5. Repeated identical commit is a no-op.
6. Incremental changes: segment list, route, SID, service-table, trust,
   rate-limit.
7. Invalid configuration is rejected before mutation.
8. Disable, re-enable and delete; verify withdrawal ordering and protection
   while forwarding remains.
9. Off-device failure injection covers partial apply/rollback/interrupted
   recovery.

A failed commit must not save configuration. A committed deletion is treated
as a withdrawal by the root `end:`/post-hook path.

## 5. Functional test matrix

| Test | Native state | Observation |
|---|---|---|
| underlay | no SRv6 service | bidirectional IPv6 to peer |
| single segment | End.DT6 SID1 + service-table 100 | inner UDP/TCP delivered to service namespace |
| multi-segment | End.X SIDX + End.DT6 SID1 | chained forwarding delivered |
| End | End SID4, no service route | local behavior reachable; no unintended service |
| isolation | decoy prefix/service | no delivery outside configured service route |
| withdrawal | delete route/SID/service-table | traffic stops, unrelated traffic preserved |
| restoration | re-commit | forwarding returns |

The packet source is the H4 host client; packets are not injected from a
production interface. Captures and counters are taken independently on the
service endpoint and the router.

## 6. Security matrix

Positive/negative controls for trusted/untrusted ingress and source, each
locator, each authorized SID, SRH-less packets to an authorized SID (accepted
by design), unauthorized SID invocation, pre-encapsulation service egress,
post-decapsulation FORWARD, ND/ICMPv6, ACCEPT/RETURN interaction, LOCAL/
INPUT behavior, fragments including non-first fragments, and HBH limits.
Each result is either a measured packet/counter observation or
**NOT_TESTED**, never inferred from the off-device model. No malformed
security-research traffic is sent to production interfaces.

## 7. Rate-limit matrix

Configure a low pps/burst; offer a slightly higher independently bounded rate
from the experimental host. Record rule counters, delivered/offered packets,
burst behavior, scope and production-traffic preservation. Repeat the same
policy to prove idempotence; remove it and verify ordinary traffic. No
saturation campaign.

## 8. Boot/upgrade and reboot runbook

Off-device: vendor template parsing, post-hook installation, `/var/lib`
persistence assumptions and package upgrade/rollback fixtures. Physical
reboot is **NOT_TESTED** and requires separate owner approval. The runbook
covers saved experiment configuration, boot ordering, boundary reassertion,
module activation, forwarding restoration, failure recovery and final
removal of experiment startup configuration.

## 9. Restoration ordering

1. Stop traffic/test processes and remove host experiment state.
2. Disable/delete the native `service srv6` subtree and commit; verify the
   post-hook/reconciler withdraws.
3. Remove forwarded routes/SIDs/tables, then owned firewall rules/jumps in
   reverse order; restore `seg6_enabled` and tunsrc if owned.
4. Drain module references; remove the module only at zero, never forced.
5. Remove both packages; verify templates/hooks absent.
6. Restore topology/sysctls and compare pre/post production invariants.

A failed restoration preserves recovery tooling and private evidence; it is
never reported as a pass. The stock-core validator residual remains
unwaived.
