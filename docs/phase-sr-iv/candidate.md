# SR-IV exact H2 candidate

Status: **FROZEN.** The artifact is reproducible, but H2 remains blocked on security and
recovery prerequisites. Allocation-failure injection is **NOT TESTED**.

## Candidate artifact

| Item | Value |
|---|---|
| Source commit | `db57e5a8495936d2befaa7baa287425ccf1fa357` |
| Module SHA-256 | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` |
| Size | 19,452 bytes |
| Vermagic | `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Dependencies | `ipv6` |
| Imported symbols | 41 |
| ELF | ELF32, little-endian, REL, MIPS R3000, o32, mips32r2 |
| Kernel source | vendor kernel tree used by SR-III-B; source archive `5c190663...` |
| Kernel config | `c2008b1d...` (`research/kernel-config/4.14.54-UBNT.config`) |
| Compiler | GCC 6.3.0 20170516 (Debian 6.3.0-18) |

The module rebuilt byte-for-byte to the SR-III-B artifact from the same source and vendor
tree. Source hashes, ELF characteristics, imports and the init/exit order are recorded in
[`manifests/sr-iv/candidate.json`](../../manifests/sr-iv/candidate.json).

## Init and exit

- Init: `seg6_iptunnel_init()`; if it fails, return. Then `seg6_local_init()`; if that
  fails, unwind `seg6_iptunnel_exit()` before returning.
- Exit: `seg6_local_exit()` then `seg6_iptunnel_exit()`.

## Refreshed runtime evidence

Fresh modules were rebuilt from the frozen source for the KASAN and debug kernels, and the
lifecycle suites were rerun after the SR-III-C assertion hardening:

| Suite | Result | Evidence |
|---|---|---|
| KASAN lifecycle | **18/18 PASS**, negative 2/2, no dmesg issues, `SRIII_TEST_RC=0` | `manifests/sr-iv/evidence/lifecycle-kasan.log` |
| Debug lifecycle (lockdep/RCU/kmemleak) | **18/18 PASS**, negative 2/2, kmemleak clean, `SRIII_TEST_RC=0` | `manifests/sr-iv/evidence/lifecycle-debug.log` |

The runs cover registration conflicts, failed-init rollback, duplicate load rejection,
active-route reference ownership, unload refusal, 20 repeated load/unload cycles, invalid
End.DT6 rejection, insertion side effects, route replacement under traffic, namespace
teardown, device removal and deferred destruction.

## Allocation-failure injection

**NOT TESTED.** The debug kernel has `CONFIG_FAILSLAB=y`, `CONFIG_FAULT_INJECTION=y` and
`CONFIG_DEBUG_FS=y`. A development harness attempted:

- module initialization with `failslab` armed for 10 failures;
- route-state allocation with a proven baseline in an isolated table;
- cleanup and unload after the attempt.

Neither the module-load nor the route-state injection triggered a failure. The harness then
left route state that pinned the module, so it was not committed. The committed attempt log
also contains a transient 17/18 lifecycle timeout and a failed unload caused by that
harness-left route state; it is **not** a lifecycle pass. The clean lifecycle evidence is
the separate `lifecycle-kasan.log` and `lifecycle-debug.log` runs. The attempt log does
**not** constitute allocation-failure coverage. This remains a precise H2-relevant gap.

## H2 implication

Candidate reproducibility is **PASS**. H2 eligibility remains **false** because the
insertion-only security scope and recovery readiness are incomplete, and allocation-failure
injection was not exercised.
