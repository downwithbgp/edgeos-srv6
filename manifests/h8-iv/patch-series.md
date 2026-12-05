# H8-IV candidate upstream patch series

## Problem statement

An SRv6 LWT encapsulation route expands the packet inside
`seg6_input_core()` / `seg6_output_core()` before the generic IPv6 output
path performs the egress MTU check. When the encapsulated packet exceeds the
outer path MTU, `__ip6_finish_output()` / `ip6_fragment()` quote the outer
header and address the ICMPv6 Packet Too Big to the tunnel ingress itself.
The original sender never learns the reduced MTU. For a downstream
constriction, the transit reports the outer packet to the ingress, but the
ingress has no SRv6 LWT error handler and the report is discarded.

RFC 2473 sections 6.7, 7.1, 8 and 8.2 require the tunnel entry point to
report the effective inner MTU to the original sender, or to fragment the
tunnel packet when the original packet is at or below the IPv6 minimum link
MTU. RFC 8201 supplies the PMTU rules.

## Series

| # | Commit | Subject | Checkpatch |
|---|---|---|---|
| 1 | `42c40bb4b276bf37a2c28fd4a02255d8b4e0a865` | `seg6: report the effective inner MTU on LWT encapsulation failure` | 0 errors, 0 warnings |
| 2 | `594c28b17a7295663446acff97a7fcf3a844f4fe` | `seg6: relay ICMPv6 Packet Too Big for LWT encapsulation` | 0 errors, 0 warnings, 0 checks |
| 3 | `7c9f69f21ca9ad4c874442720cbe95ff784b9403` | `selftests: net: add SRv6 LWT PMTU regression tests` | 0 errors, 1 expected new-file MAINTAINERS warning |

Patch files (outside the EdgeOS repository, as required):

```
/home/vadim/linux-devel/patches-v2/0001-seg6-report-the-effective-inner-MTU-on-LWT-encapsula.patch
/home/vadim/linux-devel/patches-v2/0002-seg6-relay-ICMPv6-Packet-Too-Big-for-LWT-encapsulati.patch
/home/vadim/linux-devel/patches-v2/0003-selftests-net-add-SRv6-LWT-PMTU-regression-tests.patch
```

Both seg6 commits carry:

```
Fixes: 6c8702c60b88 ("ipv6: sr: add support for SRH encapsulation and injection with lwtunnels")
```

## Reproducer and tests

The standalone selftest `tools/testing/selftests/net/srv6_lwt_pmtu.sh`
reproduces Condition A, Condition B and the downstream PTB with the headend
in VRF 10. It asserts the corrected behavior and passes on the patched
kernel (`SRV6_LWT_PMTU_RESULT fail=0`). The same topology in defect mode
fails on the net-next 7.4.0-rc5 baseline. Evidence is in
`manifests/h8-iv/evidence/` (baseline-defect.log, fixed-conda.log,
fixed-condb.log, selftest.log).

## Stable backport assessment

The two corrections are small, target a long-standing defect in the original
LWT SRv6 support, and have a focused regression test. They are assessed as
stable-backport candidates **after** upstream acceptance; no `Cc: stable` was
added and no backport was attempted.

## Recipients and submission gate

From `MAINTAINERS`, `NETWORKING [SRv6]`:

- Andrea Mayer <andrea.mayer@uniroma2.it>
- netdev@vger.kernel.org

No patch was submitted and no maintainer or list was contacted. Before
submission, the remaining gates are: broad IPv6/SRv6/tunnel/VRF/PMTU
selftest runs, a debug-kernel pass (KASAN/lockdep), the two-site H8
integration rerun, and final `git format-patch`/`checkpatch` review. The
series is intentionally stopped at the submission-review gate.
