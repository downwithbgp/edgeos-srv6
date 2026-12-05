# SR-III evidence index

Primary gate evidence:

- `qemu-kasan-functional-2.log` — KASAN lifecycle 10/10, functional 70/0/2,
  `SRIII_TEST_RC=0`.
- `qemu-debug-functional-8.log` — lockdep/debug lifecycle 10/10, functional 70/0/2,
  kmemleak clean, `SRIII_TEST_RC=0`.
- `kernel-kasan-build.log`, `kernel-debug-build.log`, `kernel-nf-build.log` — kernel
  build receipts.
- `module-kasan-build.log`, `module-debug-build.log`, `module-nf-build.log` — module
  build receipts.
- `sr-ii-baseline-reproduction.log` — SR-II 19/19 reproduction.

`qemu-debug-functional-3.log`, `qemu-debug-functional-4.log`,
`qemu-debug-functional-7.log` and `qemu-debug-lifecycle-1.log` are retained audit
artifacts from harness iterations. They are superseded by the primary logs above and are
not gate evidence; their `FAIL`/`SRIII_TEST_RC=1` content belongs to the audit trail, not
to a PASS claim.
