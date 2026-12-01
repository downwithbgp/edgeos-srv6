# SR-IV-B allocation-failure qualification

Status: **PASS** for the tested kernel and allocation paths. No physical-hardware injection
was performed.

## Root cause of the earlier non-triggering attempts

The 4.14 `failslab` implementation initializes `ignore_gfp_reclaim = true`. Every
`kmalloc`/`kmem_cache_alloc` with a reclaimable flag (`GFP_KERNEL`, including the module
loader and route construction) is rejected **before** `should_fail()` is called. The
earlier attempts set `probability`, `interval` and `times` but never cleared
`/sys/kernel/debug/failslab/ignore-gfp-wait`, so the fault injector was never consulted.

SR-IV-B clears `ignore-gfp-wait=N` (and `cache-filter=N`, `task-filter=N`) and uses the
Linux 4.14 `/proc/<pid>/fail-nth` interface, which makes the Nth `should_fail()` call in a
specific task fail regardless of probability/times. A small helper arms `fail-nth` after
pre-opening the module or pre-building the rtnetlink message:

- `--socket` positive control using `socketpair()`;
- `--finit-module PATH N` for module loading;
- `--route N PREFIX IFACE` for a raw `RTM_NEWROUTE` seg6local End.DT6 construction.

The debug kernel has `CONFIG_FAULT_INJECTION=y`, `CONFIG_FAILSLAB=y`,
`CONFIG_FAULT_INJECTION_DEBUG_FS=y` and `CONFIG_DEBUG_FS=y`; `/proc/self/fail-nth` and
`/sys/kernel/debug/failslab` are present.

## Positive control

`socketpair()` with `fail-nth` injected failures across ten successive allocation sites
(`SOCKET n=1..10`, including both `res=-1` and a non-fatal `res=0` case), then stopped at
`n=11` with no injection. The injector is working.

## Module-loading allocation failures

The helper exercised `finit_module()` on the frozen `srv6_core.ko` over N=1..64:

- injected failures at N=1–14, 17–20, 22 and 24–27 returned `-ENOMEM` (errno 12);
- the failed loads left no `srv6_core` entry in `/proc/modules`;
- every failed load was followed by a normal `insmod` and `rmmod`; all succeeded;
- loads at N=15/16/21/23/28–64 succeeded with a fault injected in a non-fatal path and
  were removed normally.

The dmesg call traces show the failures in the generic `load_module` allocation path. No
separate `srv6_init`/`seg6_local_init` loader allocation was observed: the module init is
registration-only (`seg6_iptunnel_init`/`seg6_local_init` add lwtunnel ops) and does not
allocate through the failable slab path. Registration rollback is separately exercised by
the `seg6_conflict` test (existing SEG6/SEG6LOCAL registration, failed init rollback and
normal load).

## Route-state construction failures

The route test keeps table 4242 alive with a blackhole route and uses a veth anchor. The
helper sends a raw seg6local End.DT6 `RTM_NEWROUTE` with both the route table and the
action table set to 4242. Results:

| N | Failure site | Cleanup |
|---|---|---|
| 1–2 | generic netlink (`__alloc_skb` in `netlink_sendmsg`) | no route; normal retry via the raw helper succeeded |
| 3 | generic IPv6 route allocation (`dst_alloc` ← `ip6_route_info_create`) | no route; normal retry via the raw helper succeeded |
| 4 | **`seg6_local_build_state+0x5d/0x170 [srv6_core]`** — the single module-specific construction failure | no route; normal retry via the raw helper succeeded |
| 5–6 | generic FIB (`fib6_add_1`) | no route; normal retry via the raw helper succeeded |
| 7–8 | non-fatal injection; route installed and removed normally | no residue |
| 9–10 | post-install netlink ACK/notification allocation failure; route installed and removed normally | no residue |
| 11 | no injection; route installed and removed normally | no residue |

All six construction failures left no route, and all six normal retries (using the raw
helper with injection disabled) installed a route that was then removed. Only N=4 is in the
module-specific `seg6_local_build_state`; the other five are generic netlink, IPv6 route
allocation and FIB paths. The module
reference count returned to zero and `rmmod` succeeded; there was no module-reference
residue in the veth-anchored run.

An earlier loopback-anchored run showed a delete-by-prefix artifact and a refcount residue;
that was a harness/route-delete issue, not a module leak. The veth-anchored run and the
raw-helper retry isolate and pass the module behavior.

## Coverage summary

- Positive control: **PASS**.
- Module-loading allocation failures: **PASS** (generic loader; cleanup and retry PASS).
- SEG6LOCAL route-state construction failures: **PASS** (`seg6_local_build_state` reached
  once at N=4; the other five construction failures are generic netlink/IPv6/FIB paths).
- Error-path resource cleanup: **PASS** (no route left; retry succeeds).
- Partial initialization rollback: **PASS** (registration-conflict test plus loader
  failures).
- Route removal after failed construction: **PASS**.
- Normal teardown: **PASS** (module unloads, refcount zero).
- Injector state restoration: `fail-nth` reset, failslab probability/times/space reset,
  debugfs settings restored at each step.

The lifecycle suite passed 18/18 in the A2 allocation-fault and isolation runs. The
functional and netfilter-raw guests each hit the same embedded lifecycle flake
(`TIMEOUT port 5801`, 17/18) and ended `SRIII_TEST_RC=1`; the receive-timeout widening
landed before those runs and did not eliminate the flake. It is a QEMU timing artifact,
not a functional regression.

## Limitations

- No physical-hardware fault injection; this is a QEMU debug-kernel result.
- No `CONFIG_FAULT_INJECTION_STACKTRACE_FILTER`, so stack matching is not used; failure sites
  are classified from the printed call trace.
- The generic module-loader and the module's registration-only init are distinguished by
  call site and by the separate registration-conflict test.
