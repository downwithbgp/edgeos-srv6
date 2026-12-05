# H8-V final upstream candidate series

## Target

- Tree: `net` (bug-fix tree), Linux 7.4.0-rc5
- Target commit: `e9d78fc6741ac06d438cf64e314c28e57014432a`
- Development baseline: net-next `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d`
  (local snapshot commit `02c5f0a67`)
- Subject prefix for submission: `[PATCH net]`
- The series applies to both trees.  `0002` needs a three-line offset in
  `net/ipv6/icmp.c` on the `net` snapshot; no semantic conflict.

## Series

| # | Commit | Subject | Checkpatch |
|---|---|---|---|
| 1 | `e28bc681aad211544bffd7af779d189b3707b4b1` | `seg6: report the effective inner MTU on LWT encapsulation failure` | 0 errors, 0 warnings, 0 checks (with `--no-signoff`) |
| 2 | `a4b9f11e316f692998ecd65b9e7a37f1e118ab7e` | `seg6: relay ICMPv6 Packet Too Big for LWT encapsulation` | 0 errors, 0 warnings, 0 checks (with `--no-signoff`) |
| 3 | `5e624fa5ecdf71856db0418bf48d51650275bbf7` | `selftests: net: add SRv6 LWT PMTU regression tests` | 0 errors, 1 expected new-file MAINTAINERS warning |

The commit IDs in this table are the local development commits.  The
canonical artefact is the regenerated `git format-patch` output:

```
/home/vadim/linux-devel/patches-h8v/0001-seg6-report-the-effective-inner-MTU-on-LWT-encapsula.patch
/home/vadim/linux-devel/patches-h8v/0002-seg6-relay-ICMPv6-Packet-Too-Big-for-LWT-encapsulati.patch
/home/vadim/linux-devel/patches-h8v/0003-selftests-net-add-SRv6-LWT-PMTU-regression-tests.patch
```

Patch file SHA-256:

```
209ddfe27041b1a308f0834c06d7f58043836744f61623becf43deb42565c477  0001
d6fb332131ef85b173daefb68fbf17d7f5cbebf17fccfc0c4d510f9f327acdfd  0002
d991761dfc5e4f196f7708dddcf1d27315774a2680fffacbd7b0897da4ca65df  0003
```

`0001` and `0002` are intentionally free of `Signed-off-by` tags.  The
owner must review both and add their own `Signed-off-by` to certify the DCO.
No `Tested-by`, `Reviewed-by`, `Acked-by` or `Reported-by` tags were added.

## Fixes attribution

Both code patches carry:

```
Fixes: 6c8702c60b88 ("ipv6: sr: add support for SRH encapsulation and injection with lwtunnels")
```

Independent source-history check:

- `6c8702c60b88` is in v4.10 and introduced the LWT encapsulation input and
  output paths.
- v4.10's `seg6_input()` encapsulates, calls `ip6_route_input()` and
  `dst_input()` without an MTU check; `seg6_output()` does the same.  There
  is no LWT error handler in the v4.10 ICMPv6 path.
- v6.1 has the same structure (`seg6_input_core()`/`seg6_output_core()`)
  and no LWT error handler.
- The v6.1 kernel built from that source reproduces both failures in the
  disposable VM.  The exact v4.10 build did not reach the console with the
  current toolchain; that attempt is recorded as a limitation.

The claim is limited to "present in the first release containing the
feature (v4.10) and reproduced on v6.1 and 7.4.0-rc5".  It does not claim
that every intermediate configuration was executed.

## Organization

- `0001` is independently useful.  It has an exact, narrow Condition A
  selftest in the final test and can be submitted alone with only the
  Condition A cases if that is preferred.
- `0002` depends on no part of `0001` for compilation, but the two-VRF
  and downstream PTB tests exercise both.  The series keeps them separate
  so each correction can be reviewed and backported on its own.
- `0003` is the regression test for both and is intentionally a separate
  commit, following netdev's "tests in the same series, not mixed into the
  code patch" convention.

## Recipients

Generated with `scripts/get_maintainer.pl` against the final patches:

```
Andrea Mayer <andrea.mayer@uniroma2.it>          (NETWORKING [SRv6])
David Ahern <dsahern@kernel.org>                 (NETWORKING [IPv4/IPv6])
Ido Schimmel <idosch@nvidia.com>                 (NETWORKING [IPv4/IPv6])
"David S. Miller" <davem@davemloft.net>          (NETWORKING [GENERAL])
Eric Dumazet <edumazet@kernel.org>               (NETWORKING [GENERAL])
Jakub Kicinski <kuba@kernel.org>                 (NETWORKING [GENERAL])
Paolo Abeni <pabeni@redhat.com>                  (NETWORKING [GENERAL])
Willem de Bruijn <willemb@google.com>            (NETWORKING [GENERAL])
Simon Horman <horms@kernel.org>                  (NETWORKING [GENERAL])
Shuah Khan <shuah@kernel.org>                    (KERNEL SELFTEST FRAMEWORK)
netdev@vger.kernel.org
linux-kselftest@vger.kernel.org
linux-kernel@vger.kernel.org
```

The SRv6 maintainer and netdev are not the complete recipient set; the
generated list above is the one to use after the owner signs off.

## Stable backport

The corrections are small, have a focused regression test, and address a
long-standing defect in the original LWT SRv6 support.  They are assessed
as stable-backport candidates **after** upstream acceptance.  No
`Cc: stable@vger.kernel.org` was added to the draft, and no backport was
attempted or qualified.

## Submission gate

Nothing was submitted and no maintainer or list was contacted.  Remaining
owner actions:

1. Review the final diffs and the selftest.
2. Add the owner's `Signed-off-by` (DCO) and any tags the owner personally
   received; none are fabricated here.
3. Decide whether to post `0001` alone or the three-patch series.
4. Post as `[PATCH net]` after the owner's review.
