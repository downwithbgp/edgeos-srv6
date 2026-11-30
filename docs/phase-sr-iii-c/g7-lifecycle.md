# SR-III-C module lifecycle and instrumentation (G7)

## Builds used

| Build | Instrumentation | Result |
|---|---|---|
| `.work/sr-iii/linux-kasan` + `module-kasan` | KASAN, `REFCOUNT_FULL`, `DEBUG_OBJECTS` | `SRIII_lifecycle_RESULT pass=18 fail=0` |
| `.work/sr-iii/linux-debug` + `module-debug` | `PROVE_LOCKING`, `LOCKDEP`, `DEBUG_OBJECTS_RCU_HEAD`, `DEBUG_KMEMLEAK` | `SRIII_lifecycle_RESULT pass=18 fail=0`; `SRIII_KMEMLEAK_CLEAN` |

No KASAN report, lockdep splat, RCU-debug finding, kmemleak object, refcount warning or module oops appeared. Allocation-failure injection was **not exercised**. The debug/lockdep build enables `CONFIG_FAULT_INJECTION` and `CONFIG_FAILSLAB`; the KASAN build does not. The subgate remains NOT TESTED rather than claimed.

## Executed properties

Existing coverage retained: registration conflicts for SEG6/SEG6LOCAL, failed
init rollback, normal load, duplicate-load rejection, active-SID unload refusal,
route cleanup then unload, 20 repeated load/unload cycles, and invalid-route
ownership.

Added:

- **Insertion side effects**: loading the module created no routes and changed
  no forwarding sysctls.
- **Traffic path**: a three-namespace veth path with an End.DT6 SID delivered a
  decapsulated UDP packet.
- **Route replacement under traffic**: 40 sends overlapped 20 table-100 route
  replacements; the SID reference remained held and no warning appeared.
- **Namespace teardown under traffic**: deleting the routing namespace while a
  sender was active released every module reference; the refcount returned to
  zero.
- **Device removal**: deleting the SID's veth discarded the SID route without a
  warning.
- **Deferred destruction**: after a grace period the module refcount was zero
  and `rmmod` succeeded.
- **No forced removal**: only normal `rmmod` was used; an active SID correctly
  refused it.

The `srv6_core` reference count is read from the exact `/proc/modules` line;
the `ipv6` dependency line is not used. BusyBox `rmmod` can return zero even
when the kernel refuses the removal, so the module list is authoritative.

The unload-refusal assertion now reads `/proc/modules` after the attempt; the committed evidence logs predate that hardening but show the same retained-module state.
