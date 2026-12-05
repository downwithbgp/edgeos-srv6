# H8-V broader regressions and debug kernels

> These selected selftests and debug-kernel results were produced for the
> experimental full A+B series.  The A code is unchanged; an A-only rerun is
> still required before submission.

## Selected existing network selftests

Run in the same disposable Debian/iproute2-next VM, same kernel image, with
the suite's own namespace cleanup between tests.

| Test | full candidate | unmodified baseline |
|---|---|---|
| `srv6_iptunnel_cache.sh` | RC 0 | RC 0 |
| `srv6_end_dt6_l3vpn_test.sh` | RC 0 | RC 0 |
| `srv6_encap_lookup_l3vpn_test.sh` | RC 1 (24 FAIL) | RC 1 (24 FAIL) |
| `srv6_hencap_red_l3vpn_test.sh` | RC 0 | RC 0 |

The `srv6_encap_lookup_l3vpn_test.sh` failures are identical on the
unmodified baseline (24 failures, same test lines), so they are
pre-existing/environmental for this VM and are not caused by the candidate.
They are preserved in the logs rather than suppressed.  The other three
tests pass on both kernels.

Logs: `evidence/suite-full.log`, `evidence/suite-baseline.log`.

## KASAN and lockdep

A minimal `defconfig`-derived kernel was built from the final `h8v` source
with:

```
CONFIG_KASAN=y
CONFIG_KASAN_GENERIC=y
CONFIG_KASAN_STACK=y
CONFIG_PROVE_LOCKING=y
CONFIG_LOCKDEP=y
CONFIG_DEBUG_ATOMIC_SLEEP=y
CONFIG_DEBUG_LIST=y
CONFIG_DEBUG_MUTEXES=y
```

The final selftest ran to completion: 68 PASS, 0 FAIL, 1 SKIP, exit 0.
No KASAN report, lockdep splat, sleeping-in-atomic warning or other
detector output appeared.  Debug config SHA-256:
`6b8c705095d1f6349bd4b9dde2370a2dd547f32de2719b8fec748141badba34e`.
Log: `evidence/selftest-kasan-lockdep.log`.

## Not executed

- `allyesconfig` / `allmodconfig` `W=1` builds.
- The complete kselftest net suite.
- IPv4-in-IPv6 PMTU, GSO/nonlinear skbs, HMAC TLVs and L2 encapsulation.
- The H8 two-site Cilium/FRR application run (see results).
