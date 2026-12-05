# H8-V upstream refresh and exact H8-IV before/after

Date: 2026-12-05.  Status: upstream survey refreshed; the preserved H8-IV
series was run against the current net-next baseline; the final submission
candidate remains the improved Condition A-only series.  Condition B is
experimental and is not submitted.  Nothing was submitted and no maintainer
was contacted.

## 1. Refreshed upstream survey

- Current authoritative tips:
  - `net`: `e9d78fc6741ac06d438cf64e314c28e57014432a` (the intended target).
  - `net-next`: `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d` (the H8-IV
    baseline).
- The local target and baseline snapshots exactly match these tips.
- Patchwork `netdevbpf` searches for `PMTU`, `SRv6`, `seg6`, `ICMPv6` and
  `Packet Too Big` found no pending correction or series for the SRv6 LWT
  encapsulation PMTU defects.  The closest related work is:
  - the 2021-12/2022-01 "Fix traceroute in the presence of SRv6" series
    (accepted; ICMP/SRH handling, not LWT PMTU);
  - the 2022-03 "Discuss seg6 potential wrong behavior" RFC;
  - generic ICMPv6 PTB hardening series (2021).
  The 2026-11-10 IPv4 cached-PMTU series is a different defect.
- Direct lore HTML/Atom searches were refused by the Linux Foundation bot
  challenge; the Patchwork API was used as the pending-proposal source.
  This is a survey limitation, not evidence that no discussion exists.
- Conclusion: at the current tips, neither defect has an upstream
  correction or a pending proposal.  The local baseline/target are current.

## 2. Recommended target and baseline

- Condition A submission candidate: `net`
  `e9d78fc6741ac06d438cf64e314c28e57014432a`, two-patch series
  `637d69b1e` + `4935c1921`.
- H8-IV reproduction baseline: `net-next`
  `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d`, local snapshot `02c5f0a67`.
- Condition B: experimental only; no target recommendation until the
  routing-context ambiguity is resolved.

## 3. Verified originating commits

`6c8702c60b88` (`ipv6: sr: add support for SRH encapsulation and injection
with lwtunnels`, 2016-11-08, David Lebrun) introduced the SRv6 LWT
encapsulation feature.  GitHub commit metadata and the v4.10 source were
checked independently of the Fixes tags.

- Condition A defect: the new encapsulation input/output path has no outer
  MTU check; the first release with the feature (v4.10) therefore has the
  black-hole behaviour.
- Condition B defect: the same feature introduces the LWT encapsulation
  state without an ICMPv6 LWT error handler or association.  The generic
  IPv6-in-IPv6 `ip6ip6_err()` path predates the feature, but before the
  feature there was no SRv6 LWT state to relay.  The observable defect
  therefore also starts with the feature in v4.10.

The two defects are distinct omissions in the same feature commit; they are
not assumed to have different introduction points.  v4.10 source inspection
and the v6.1 execution recorded in `historical.md` support the first-affected
release.  No later upstream correction was found.  The claim is limited to
the first release containing the feature, not every intermediate release.

## 4. Exact H8-IV selftest before/after

Test artefact (the actual proposed H8-IV test):
`7c9f69f21:tools/testing/selftests/net/srv6_lwt_pmtu.sh`,
SHA-256 `aae172f38e6baefef2220cd4326d5a0682228baf0a23bb53f94645bc5b39482d`.

| Kernel | Identity | Condition A | Condition B main | Condition B VRF | Result |
|---|---|---|---|---|---|
| unmodified baseline | `02c5f0a67`, bzImage `0abd3777...` | FAIL: no PTB / no 1436 | FAIL: no PTB / no 1336 | FAIL | `fail=1` |
| first correction only | `42c40bb4b`, bzImage `eceec591...` | PASS: PTB 1436 | FAIL: no PTB / no 1336 | FAIL | `fail=1` |
| both corrections | `594c28b17`, bzImage `45fdda1b...` | PASS: PTB 1436 | PASS: PTB 1336 | PASS | `fail=0` |

The kernel config SHA-256 is
`b8f7b18d62e8262905921afdf6b1986f3eb41ef72977df9f23699fcf5690b581`
for all three kernels.  The same test file, rootfs, userspace tools and QEMU
parameters were used.  The A+B kernel is the complete final-series kernel;
the test commit `7c9f69f21` is userspace-only, so the A+B run is also the
complete-series run.  The A-only run confirms Condition A does not hide
Condition B.

Evidence: `evidence/selftest-h8iv-baseline.log`,
`evidence/selftest-h8iv-a-only.log`, `evidence/selftest-h8iv-ab.log` and
`evidence/h8iv-exact-summary.txt`.  The A-only console result line is split
by a `veth-r1` kernel message; the final `H8V_VM_TEST_RC=1` and the A/B
assertions are intact in the log.

## 5. Effective MTU review

The final Condition A candidate (H8-V `637d69b1e`) computes the exact
encapsulation length as `skb->len - inner_len`, reports
`max(outer MTU - encapsulation length, 1280)`, and clamps the advertised
value to the IPv6 minimum.  There is no fixed 1436/1336 overhead constant
and no subtraction underflow (`mtu > encap_len ? mtu - encap_len : 0`).

The original H8-IV `42c40bb4b` used the same arithmetic but had reviewed
issues that the final candidate fixes:

- the output-path hunk cannot emit an ICMPv6 for locally generated traffic
  (`skb->dev` is NULL on the LWT output redirect);
- the clone + `memset(IP6CB(inner), 0, ...)` destroys `iif` and breaks
  source selection;
- `dst_mtu()` is replaced by `ip6_dst_mtu_maybe_forward(dst, true)`;
- the `ignore_df` branch needs `frag_max_size` handling for
  conntrack-defragmented packets;
- the gate uses the configured mode and protocol fields rather than the
  stale `skb->inner_protocol`.

Regression matrix from the final A-only test:

| Case | Encapsulation | Advertised inner MTU |
|---|---|---|
| full, 1 segment | 64-byte outer header | 1436 |
| full, 3 segments | 96-byte outer header | 1404 |
| reduced, 3 segments | 80-byte outer header | 1420 |
| reduced, no SRH, 1 segment | 40-byte outer header | 1460 |
| minimum-MTU fragmentation | reduced, no SRH | 1280 |

The exact boundary probes are 1400/1388 for full-1 and 1422/1412 for
reduced-1.  Coverage includes full/reduced/no-SRH, one and three segments,
VRF same/split/main, local output and minimum-MTU fragmentation.

Not covered and not reported as PASS: IPv4-in-IPv6 original packets (the
path is gated to IPv6 inner), GSO skbs, nonlinear skbs, arbitrary extension
headers and an exact one-byte-over probe for every mode.  The H8-IV test
also covers only the single-SID full-encapsulation case.

## 6. VRF and routing-domain correctness

- The final A-only test covers a headend with both interfaces in one VRF,
  separate inner/outer VRFs and an outer route in main; all pass on A-only.
- The H8-IV test covers Condition B in the main table and one VRF; both
  pass on the A+B kernel.
- The experimental H8-V test covers two overlapping VRFs with distinct
  segment lists and with identical policies.  The distinct case relays to
  the matching VRF only; the identical case is dropped.
- The supplementary review's fundamental ambiguity remains: identical
  inner addresses, first SID and tunnel source across VRFs cannot be
  uniquely associated from the quote.  The all-candidate scan drops the
  error, which is safe but is rejection, not a complete association.
  Condition B is therefore not submitted.

## 7. ICMPv6 negative controls

The experimental H8-V combined test exercises short quotes, truncated and
invalid SRHs, wrong outer source/destination/SRH, MTU 1000, and 20 repeated
valid PTBs.  On the experimental full series it reports 68 PASS / 0 FAIL /
1 SKIP; rejected errors preserve the route MTU and repeated errors are
bounded one-for-one.  The H8-IV exact test has no crafted negatives; it
covers the baseline PTB failure and the main/VRF B paths only.

## 8. All-table lookup review and performance

The H8-IV `seg6_lwt_err_dst()` returns the first matching route across all
IPv6 FIB tables.  That is the cross-domain and iteration-order hazard
identified by the review.  The H8-V experimental rework scans all
candidates, matches the full SRH, source, receiving domain and inner route,
and drops a second match.  It is safer, but it is still O(number of
administrator-created FIB tables) per validated PTB, under RCU.

A registry was evaluated and rejected for the experimental fix; no actual
CPU or latency measurement was performed in this increment.  The cost is
not justified merely because the path is an ICMP error path, and the
performance/scalability question remains a Condition B blocker.

## 9. Broad existing kernel selftests

For the experimental full series, the selected SRv6 selftests were:
`srv6_iptunnel_cache.sh` and `srv6_end_dt6_l3vpn_test.sh` pass on both
kernels; `srv6_encap_lookup_l3vpn_test.sh` has 24 identical pre-existing
failures on the baseline and candidate; `srv6_hencap_red_l3vpn_test.sh`
passes on both.  These results were not rerun for the H8-IV exact A-only or
A+B kernels; that rerun remains pending.

## 10. KASAN and lockdep

The experimental full series ran the combined selftest on a
KASAN+lockdep kernel: 68 PASS / 0 FAIL / 1 SKIP, no detector output.  The
H8-IV exact A-only and A+B kernels were not rerun on the debug kernel;
that remains pending.

## 11. Disposable H8 integration

The candidate kernel booted in a disposable Docker-capable QEMU VM and the
H8 images loaded, but `runc` failed the first privileged container on
initramfs procfs/user-namespace setup
(`openat2 fsmount:fscontext:proc/self/setgroups`).  The two-site Cilium/FRR
application run is **NOT_EXECUTED**, not PASS.  The historical 1436-byte
deployment mitigation is unchanged.  No production Kubernetes change or
kernel deployment was performed.

## 12. Independent review findings and resolutions

The original H8-V reviews and the supplementary review are in `review.md`.
The A-only submission resolves the independent-test and hygiene findings:
the standalone test uses `lib.sh`, checked setup, secure temporary state,
capture synchronization and exact PTB MTU assertions.  The H8-IV exact run
confirms the original A and B corrections in their recorded scope.  The
Condition B findings remain open and B is not submitted.

## 13. Final proposed patch series

Condition A only:

| # | Commit | Subject |
|---|---|---|
| 1 | `637d69b1e` | `seg6: report the effective inner MTU on LWT encapsulation failure` |
| 2 | `4935c1921` | `selftests: net: add SRv6 LWT encapsulation PMTU test` |

Patch files: `/home/vadim/linux-devel/patches-h8v-a3/`.
SHA-256: `0001` `521c84f2e07cc0a42cd974c89d37dc58497b16baae883e0c7575c60c738f75a3`,
`0002` `9980fd2a212dc896819e20436fe4e2d86ecb3bf09bbd5fbed81d91714526e3f5`.
Checkpatch: 0 errors; expected warnings (local snapshot lacks the ancient
Fixes object, this 7.4.0-rc5 checkpatch predates `Assisted-by`, and the
test has the new-file MAINTAINERS warning).  Both commits carry
`Assisted-by: Reasonix (deepseek-flash) <reasonix@deepseek.invalid>` and no
`Signed-off-by`.

The H8-IV series is preserved on its original commits; the H8-V experimental
B series `e28bc681a` + `a4b9f11e3` + `5e624fa5e` remains reference-only.

## 14. Recipients and cover letter

The A-only recipient list and cover letter are in `patch-series.md` and
`review-package.md`.  They were generated with `scripts/get_maintainer.pl`
against the A-only patches.  No submission or maintainer contact was made.

## 15. Stable backport

Condition A is a focused bug fix with a regression test and is a
stable-backport candidate after upstream acceptance.  No `Cc: stable` was
added and no backport was attempted.  Condition B is not assessed until its
design is settled.

## 16. Fresh full verification

The fresh full project `make check`, publication audit and documentation
check result is recorded in `evidence/make-check-refresh.txt`.  The previous
full run was RC 0 at `9f95e70`; the new survey/report and evidence require
this fresh run.

## 17. Remaining blockers before submission

1. Rerun the A-only series on the intended `net` target.
2. Rerun the broader selected selftests and KASAN/lockdep on the A-only or
   H8-IV exact kernels.
3. The disposable H8 two-site Cilium/FRR run remains NOT_EXECUTED.
4. Condition B's routing-context ambiguity, all-table cost and
   `ip6tnl`/no-SRH interception remain unresolved; B is not submitted.
5. The owner must confirm the current `Assisted-by` format and add the DCO
   `Signed-off-by`.

No upstream patch was submitted, no maintainer was contacted, and no
production, ER-X, vendor-module, release, tag or merge change was made.
D2 `RECOVERY_REQUIRED` remains binding.
