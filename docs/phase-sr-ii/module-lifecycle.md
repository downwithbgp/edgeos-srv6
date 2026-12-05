# SR-II module lifecycle and concurrency

Status: isolated legacy-guest observations; partial coverage.

## 1. Registration design

`init.c` performs:

1. `seg6_iptunnel_init()` — result checked.
2. `seg6_local_init()` — on failure, `seg6_iptunnel_exit()` is called.
3. On module exit, `seg6_local_exit()` then `seg6_iptunnel_exit()`.

The lwtunnel ops set `.owner = THIS_MODULE`. `lwtunnel_build_state()` takes a module
reference; `lwtstate_free()` drops it. Routes therefore pin the module. No forced unload
or symbol-address workaround is used.

The vendor `seg6.c` core remains untouched. Its own init/exit defects are recorded as
residual risk in the ledger; Strategy A cannot fix them.

## 2. Observed results

| Test | Result | Evidence |
|---|---|---|
| Initial load | PASS | `SRII_SRV6_LOADED`; `srv6_core` listed |
| Duplicate `insmod` | PASS (rejected) | `File exists` |
| Normal unload after route cleanup | PASS | `rmmod` succeeded |
| Unload with active SRv6 routes | PASS (refused) | `Resource temporarily unavailable` |
| Repeated load/unload | PASS | second `insmod`/`rmmod` succeeded |
| Route replacement under ping traffic | PASS (smoke) | 20 replacements + 10 pings, no crash |
| RCU/dst cache stress with debug instrumentation | NOT TESTED | no KASAN/lockdep run |
| Partial initialization failure | NOT TESTED | no fault-injection build |
| Netns teardown under traffic | NOT TESTED | no teardown fixture |
| Device removal during forwarding | NOT TESTED | no hot-unplug fixture |
| FRR restart/reconciliation | NOT TESTED | no FRR runtime |
| Deferred callback / module refcount tracing | NOT TESTED | no tracepoints collected |

The module refcount test is meaningful: while SID routes existed, `rmmod` returned
`Resource temporarily unavailable`. After deleting the SID and table routes, `rmmod`
succeeded. This is consistent with lwtunnel owner references, but it is not a proof of every
RCU/refcount path.

## 3. Unresolved lifecycle evidence

- No KASAN/lockdep/kmemleak kernel was built in this phase.
- No fault injection for `seg6_local_init()` failure.
- No concurrent netlink dump/route-change race harness.
- No namespace teardown while packets are in flight.
- No device hot-unplug while a cached dst is present.
- No FRR restart/reconciliation.

These are next-phase gates, not passes.
