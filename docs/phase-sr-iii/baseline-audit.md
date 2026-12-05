# SR-III baseline and evidence audit

- Phase: SR-III
- Baseline branch: `sr-ii/hardened-standalone-module`
- Baseline HEAD: `a06f2a385590c11c42a2da83fb4727002e4b16c7`
- SR-III branch: `sr-iii/gate-closure`
- Audit date: 2026-11-30
- Host: Jayne (off-device), Linux 6.8.0-149-generic, QEMU 8.2.2

This audit was performed before any SR-III implementation change. It reproduces the
SR-II result and separates recorded evidence from stale build-tool output.

## 1. Worktree and source provenance

`git status --porcelain` was empty at the baseline HEAD. The SR-II source tree
(`src/sr6/`), harness (`test/sr-ii/`), scripts (`scripts/sr-ii/`), manifests
(`manifests/sr-ii/`) and evidence (`manifests/sr-ii/evidence/`) are all committed at
`a06f2a3`. No SR-II evidence was rewritten or deleted.

## 2. Recorded artifact hashes

All hashes below were recomputed on Jayne from the baseline worktree.

| Artifact | Recorded | Recomputed | Result |
|---|---|---|---|
| `bzImage` | `595fb051e7b63e4a287c96585c93d51c9427cb93682b839d9390ea0918bf0efd` | same | MATCH |
| `kernel-config-a.txt` | `b40cbb274298672ddd663c7354fbe231f5a4a39830a41e366841911e19bdaf09` | same | MATCH |
| `initramfs-a.cpio.gz` | `33aba2973be35bc6a5ea43ffcb6038eeac7280187745f4d0b503caf6d526584e` | same | MATCH |
| `qemu-a-15.log` | `60bdb5ed6515a0875e0a317ca4257a47b25b9c726ddd290a66ab08997970d449` | same | MATCH |
| x86 `srv6_core.ko` | `44c0e70bfdf140f1fe70a61472601698eb115961f059cfdd7bb2fde347ab97b5` | same in `module-x86-4` and in the initramfs | MATCH (see note) |
| MIPS `srv6_core.ko` | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` | same in `build-mips3` | MATCH |

### Note — stale build directory

`.work/sr-ii/module-x86/srv6_core.ko` contains an older build
(`06ac4c5559b6aa25ef260a4b66809de3816a701fae1ba117b6ca49a3dc1cf5ef`, timestamp
19:20). It is not the artifact used by the recorded initramfs. The recorded artifact is
`module-x86-4/srv6_core.ko`; extracting `lib/modules/4.14.54/srv6_core.ko` from the
recorded initramfs produced byte-identical `44c0e...`. A fresh rebuild from the committed
source against the recorded kernel tree produced exactly `44c0e...` as well. The stale
directory is a worktree hygiene defect, not evidence substitution. SR-III scripts
therefore always name an explicit immutable output directory and record its hash.

## 3. Reproduction of the SR-II runtime suite

Command:

```sh
QEMU_USE_SUDO=1 TIMEOUT=150 \
  OUT=.work/sr-iii/baseline-qemu.log \
  KERNEL_IMAGE=.work/sr-ii/linux-4.14.54/arch/x86/boot/bzImage \
  INITRAMFS=.work/sr-ii/initramfs-a.cpio.gz \
  scripts/sr-ii/run-qemu.sh
```

Result: `SRII_RESULT pass=19 fail=0 skip=0`; QEMU exited 0. The boot log is preserved at
`manifests/sr-iii/evidence/sr-ii-baseline-reproduction.log` (copied from the work log).
This confirms the recorded runtime result is reproducible on the current host.

## 4. Harness false-positive audit

The SR-II suite is useful but has the following gaps. SR-III tests must not inherit them
as proof of stronger claims.

1. **Negative controls are not gated.** `test/sr-ii/init` runs `/test/negative.sh` but
   ignores its exit status. A regression in the stock negative control would not fail the
   SR-II suite. SR-III must require `SRII_NEGATIVE_FAIL=0`.
2. **Installation is not forwarding.** `check_install()` only proves that rtnetlink
   accepted the action. It does not prove End, End.X, End.T, End.DX6 or End.DX4 forward.
   The labels say installation-only, but the gate table must not count them as forwarding.
3. **The one positive forwarding path is narrow.** It proves a single UDP datagram from
   `left` to `right` through one End.DT6 SID with an outer SRH. It does not prove
   multi-segment transit, terminal service SID behavior, TCP, ICMPv6, PMTUD, failure
   handling or checksum correctness beyond kernel UDP acceptance.
4. **SRH capture is not correlated with the test datagram.** `sniff6` returns the first
   SRH packet on the interface; it does not match payload, flow label or inner addresses.
   The capture is real but the correlation is weak.
5. **`rmmod` refusal is not uniquely attributed.** The refusal is consistent with active
   routes, but no independent refcount/error-path test separates route ownership from
   other references.
6. **Table isolation is one negative case.** A single `unreachable` route in table 200
   does not establish empty-table behavior, main-table fallback prevention, overlapping
   prefixes, namespace identity isolation or teardown safety.
7. **No instrumentation.** The recorded kernel has no KASAN, lockdep, PROVE_RCU,
   DEBUG_ATOMIC_SLEEP, DEBUG_LIST, DEBUG_OBJECTS, REFCOUNT_FULL, kmemleak or slab
   debugging. Silent memory errors or lock inversion are outside the evidence.
8. **Reference tests are not interoperability.** The modern native test is a separate
   host netns smoke test; it never exchanges a packet with the legacy guest. G5 cannot
   pass from it.
9. **No netfilter fixture.** The kernel has no SRv6 netfilter hooks and the suite does not
   measure ip6tables counters for outer, transit, decap or inner traversal.
10. **MIPS is build-only.** The MIPS artifact is a cross-build result; no MIPS kernel
    booted, and the MT7621 target was never represented by the Malta build.

These are test-strength findings, not evidence that the SR-II PASS results are false.
They define what SR-III must add.

## 5. Requirement-to-test traceability

The machine-readable matrix starts at
`manifests/sr-iii/traceability.csv`. It is updated as each SR-III gate acquires evidence.
No gate is marked PASS merely because a test name exists; the matrix points at a raw log
or a reproducible command.

## 6. Baseline conclusion

The SR-II evidence is internally consistent and reproducible at `a06f2a3`, with one
worktree-hygiene mismatch that does not affect the recorded artifact. The original gate
statuses in `manifests/sr-ii/gates.json` remain the baseline; SR-III reassesses them
without reinterpreting installation-only or disconnected tests as stronger evidence.
