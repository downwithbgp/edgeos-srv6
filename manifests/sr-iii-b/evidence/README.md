# SR-III-B evidence notes

Primary evidence:

- `qemu-isolation-kasan.log` — 7 PASS / 2 FAIL isolation execution.
- `qemu-netfilter.log` — 9 PASS / 0 FAIL restricted PREROUTING boundary execution.
- `qemu-regression-kasan.log` — 3 PASS / 2 SKIP stock regression.
- `qemu-malta-3.log` — Malta boot, IPv4/IPv6, module load, SID route installation.
- `qemu-malta-frr-6.log` — exact FRR 10.7.1 package, daemons and locator, empty SID table.
- `frr-config/` — the exact FRR configuration used in the FRR run.
- `kernel-malta-build.log`, `module-malta-build.log`, `module-*-build.log` — build receipts.
- `malta-artifacts.txt` — Malta artifact hashes.

Superseded/iterative logs (retained, not primary evidence): `qemu-malta.log`,
`qemu-malta-boot-1.log`, `qemu-malta-frr.log`, and `kernel-malta-build2.log`
(byte-identical to `kernel-malta-build.log`). They document earlier dependency/ordering
iterations and are not used for a PASS claim.
