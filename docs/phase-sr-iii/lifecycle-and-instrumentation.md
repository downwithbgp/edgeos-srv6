# SR-III instrumented lifecycle and concurrency status

## 1. Instrumented kernels

| Kernel | Facilities | Artifact |
|---|---|---|
| KASAN | `KASAN_INLINE`, `DEBUG_LIST`, `DEBUG_OBJECTS`, `REFCOUNT_FULL`, `SLUB_DEBUG`, `STACKTRACE` | `bzImage 8f7ed5f6…`, config `manifests/sr-iii/kernel-config-kasan.txt` |
| Debug | `LOCKDEP`, `PROVE_LOCKING`, `PROVE_RCU`, `DEBUG_ATOMIC_SLEEP`, `DEBUG_LIST`, `DEBUG_OBJECTS`, `REFCOUNT_FULL`, `DEBUG_KMEMLEAK`, `SLUB_DEBUG_ON`, `DEBUG_PAGEALLOC`, `FAILSLAB` | `bzImage 586f3acc…`, config `kernel-config-debug.txt` |
| Netfilter/interop | IPv6 netfilter, xtables, nftables, VXLAN, bridge, e1000; no KASAN/lockdep | `bzImage d2c57da1…` |

KASAN and lockdep are intentionally separate builds: KASAN’s shadow memory and lockdep’s
object tracking are both expensive and the two configurations are not used as one proof.

## 2. Lifecycle result

KASAN and debug guests both report:

```
SRIII_lifecycle_RESULT pass=10 fail=0 skip=0
```

Covered:

- A test-only `seg6_conflict.ko` reserves `LWTUNNEL_ENCAP_SEG6`; `srv6_core` fails
  without leaving a second registration.
- The helper reserves `LWTUNNEL_ENCAP_SEG6LOCAL`; `srv6_core` successfully registers
  SEG6, fails SEG6LOCAL, and rolls back. A subsequent SEG6 route add is rejected,
  proving the rollback.
- Duplicate `srv6_core` load is rejected.
- An active SID route pins the module; `rmmod` is refused. After route deletion `rmmod`
  succeeds.
- Twenty repeated load/unload cycles.
- Invalid `End.DT6` attributes are rejected on the error path.

Kmemleak was enabled in the debug kernel; the functional run reported
`SRIII_KMEMLEAK_CLEAN`. The KASAN kernel is not configured with kmemleak.

## 3. Not tested

- Seeded concurrent route install/replace/delete while forwarding.
- Namespace creation/destruction under live traffic.
- Device removal while forwarding.
- Fault injection of allocation/initialization failure via `failslab` (the debug kernel
  has the facility, but the suite does not yet contain a deterministic injection case).
- Deferred RCU callback and destination-cache destruction focused checks.
- Long-duration stress, CPU hotplug and PREEMPT_RT.

These omissions are why G7 is not reported as a full PASS. No warning was observed in the
tested subset, but absence of a warning in a short run is not proof of correctness.
