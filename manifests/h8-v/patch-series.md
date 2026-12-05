# H8-V final submission candidate

## Scope

Only **Condition A** is in the upstream submission candidate.  Condition B
is experimental and **must not be submitted** until the routing-context
ambiguity in the supplementary review is resolved.  The experimental
Condition B analysis is recorded in `experimental-condition-b.md`.

## Target

| Item | Value |
|---|---|
| Tree | `net` (bug-fix tree), Linux 7.4.0-rc5 |
| Target commit | `e9d78fc6741ac06d438cf64e314c28e57014432a` |
| Development baseline | net-next `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d` (local snapshot `02c5f0a67`) |
| Subject prefix | `[PATCH net]` |
| Development branch | `h8v-a` in `/home/vadim/linux-devel/net-next` |

The A-only series applies to both the development baseline and the `net`
target.  The target-tree build/test recorded in `target-tree.md` was run
for the experimental full series; an A-only target-tree rerun is still
required before posting.

## Series

| # | Commit | Subject | Checkpatch |
|---|---|---|---|
| 1 | `637d69b1e` | `seg6: report the effective inner MTU on LWT encapsulation failure` | 0 errors, 2 expected warnings |
| 2 | `4935c1921` | `selftests: net: add SRv6 LWT encapsulation PMTU test` | 0 errors, 2 expected warnings |

The canonical artefacts are the regenerated `git format-patch` output:

```
/home/vadim/linux-devel/patches-h8v-a3/0001-seg6-report-the-effective-inner-MTU-on-LWT-encapsula.patch
/home/vadim/linux-devel/patches-h8v-a3/0002-selftests-net-add-SRv6-LWT-encapsulation-PMTU-test.patch
```

Patch file SHA-256:

```
521c84f2e07cc0a42cd974c89d37dc58497b16baae883e0c7575c60c738f75a3  0001
9980fd2a212dc896819e20436fe4e2d86ecb3bf09bbd5fbed81d91714526e3f5  0002
```

Checkpatch warnings are expected and are not errors:

- `Unknown commit id '6c8702c60b88'` — the local net-next snapshot does not
  contain the v4.10 commit object; the `Fixes:` tag itself is correct.
- `Non-standard signature: Assisted-by:` — this 7.4.0-rc5 checkpatch
  predates the current `Assisted-by` disclosure tag.  The owner should
  verify the exact current tag format before posting.
- The test patch also has the standard new-file `MAINTAINERS` warning.

## Authorship and disclosure

The commits are authored by the owner (`Vadim Petrov
<vadim@vadimpetrov.com>`).  No `Signed-off-by` was added.  Both commits
carry:

```
Assisted-by: Reasonix (deepseek-flash) <reasonix@deepseek.invalid>
```

The address is a non-routable tool identifier, not a human attribution.
The owner remains the sole human author and must add the DCO
`Signed-off-by` personally after review.

## Fixes attribution

Patch 1 carries:

```
Fixes: 6c8702c60b88 ("ipv6: sr: add support for SRH encapsulation and injection with lwtunnels")
```

The commit is in v4.10 and introduced the LWT encapsulation path.  The
historical evidence is in `historical.md`: v4.10 source inspection, v6.1
execution reproducing the defect, and the local source-history check.  No
claim is made that every intermediate release was executed.

## Organization

- Patch 1 is the independently useful Condition A correction.
- Patch 2 is its regression test.  It is intentionally a separate commit,
  following netdev's convention of keeping tests in the series but out of
  the code patch.
- The test passes on the A-only kernel and fails on the unmodified
  baseline (see `selftest.md`).
- Condition B is not included.  It remains an experimental series with
  unresolved routing-context ambiguity; see `experimental-condition-b.md`.

## Recipients

Generated with `scripts/get_maintainer.pl` against the final A-only
patches:

```
Andrea Mayer <andrea.mayer@uniroma2.it>          (NETWORKING [SRv6])
"David S. Miller" <davem@davemloft.net>          (NETWORKING [GENERAL])
Eric Dumazet <edumazet@kernel.org>               (NETWORKING [GENERAL])
Jakub Kicinski <kuba@kernel.org>                 (NETWORKING [GENERAL])
Paolo Abeni <pabeni@redhat.com>                  (NETWORKING [GENERAL])
Simon Horman <horms@kernel.org>                  (NETWORKING [GENERAL])
Willem de Bruijn <willemb@google.com>            (NETWORKING [GENERAL])
Shuah Khan <shuah@kernel.org>                    (KERNEL SELFTEST FRAMEWORK)
netdev@vger.kernel.org
linux-kselftest@vger.kernel.org
linux-kernel@vger.kernel.org
```

## Stable backport

Condition A is a focused bug fix with a regression test and is a
stable-backport candidate **after** upstream acceptance.  No
`Cc: stable@vger.kernel.org` was added to the draft, and no backport was
attempted or qualified.

## Submission gate

Nothing was submitted and no maintainer or list was contacted.  Remaining
owner actions:

1. Review the A-only diff and the standalone test.
2. Confirm the current `Assisted-by` tag format and add the owner's
   `Signed-off-by` (DCO).
3. Rerun the A-only series on the intended `net` target and the broader
   selected selftests (the existing records were produced for the
   experimental full series).
4. Post as `[PATCH net]` only after review.
