# H8-V target-tree reproduction

> This target-tree result was produced for the experimental full A+B
> series.  The submission candidate is the A-only two-patch series; an
> A-only target-tree rerun is still required.

## Tree

- Intended target: `net` at `e9d78fc6741ac06d438cf64e314c28e57014432a`
  (Linux 7.4.0-rc5).
- Snapshot path: `/home/vadim/linux-devel/net-target`.
- Series applied with `patch -p1`:
  - `0002` uses a three-line context offset in `net/ipv6/icmp.c`.
  - `0003` uses one-line offsets in the net selftests Makefile.
- Build: `/home/vadim/linux-devel/build-net-target`, same config SHA as the
  development build.

## Result

The target kernel built cleanly from the patched net snapshot and passed
the final selftest:

```
kernel=7.4.0-rc5
SRV6_LWT_PMTU_RESULT fail=0
H8V_VM_TEST_RC=0
68 PASS, 0 FAIL, 1 SKIP
```

Log: `evidence/selftest-target.log`.  The single SKIP is the known
fragmented-outer-packet decapsulation limitation, identical to the
development baseline.

This establishes that the series is appropriate for `[PATCH net]`, not
only for the net-next development snapshot.
