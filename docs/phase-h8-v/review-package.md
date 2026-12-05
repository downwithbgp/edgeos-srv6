# H8-V owner review package — Condition A submission candidate

## 1. Exact target and baseline

- Upstream target: `net` `e9d78fc6741ac06d438cf64e314c28e57014432a`,
  Linux 7.4.0-rc5.
- Development baseline: net-next
  `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d`, imported locally as
  `02c5f0a6722b80ed50f0fb81a762d48654ac5d31`.
- EdgeOS evidence HEAD: `bf716a1`.
- Submission series: `637d69b1e` + `4935c1921` (Condition A only).
- Patch files: `/home/vadim/linux-devel/patches-h8v-a3/`.
- The target-tree build/test in `manifests/h8-v/target-tree.md` was
  produced for the experimental full A+B series.  An A-only target-tree
  rerun is still required before posting.
- Condition B is **not submitted**.  Its experimental record and open
  issues are in `manifests/h8-v/experimental-condition-b.md`.

## 2. Final diffstat and series

```
 637d69b1e seg6: report the effective inner MTU on LWT encapsulation failure
  net/ipv6/seg6_iptunnel.c | 67 ++++++++++++++++++++++++++++++++++++++++++++++

 4935c1921 selftests: net: add SRv6 LWT encapsulation PMTU test
  tools/testing/selftests/net/Makefile         |   1 +
  tools/testing/selftests/net/srv6_lwt_pmtu.sh | 447 +++++++++++++++++++++++++++
```

Patch file SHA-256:

```
521c84f2e07cc0a42cd974c89d37dc58497b16baae883e0c7575c60c738f75a3  0001
9980fd2a212dc896819e20436fe4e2d86ecb3bf09bbd5fbed81d91714526e3f5  0002
```

Checkpatch: **0 errors**.  The warnings are expected: the local snapshot
does not contain the ancient `Fixes:` commit object, this 7.4.0-rc5
checkpatch predates the `Assisted-by` tag, and the test patch has the
standard new-file `MAINTAINERS` warning.

## 3. Plain-language explanation

An SRv6 encapsulation route makes a forwarded packet larger before the
router checks the egress MTU.  When the enlarged packet does not fit,
Linux tells the tunnel ingress itself, not the original sender.  The fix
checks the enlarged packet against the outer route at the point where the
outer route is known, rewinds the original packet, and sends the sender a
PTB with the effective inner MTU.

Condition B (relaying a downstream PTB received for the outer tunnel
packet) is not part of this series.  It remains an experimental design
with unresolved routing-context ambiguity.

## 4. Function-by-function walkthrough

### `seg6_lwt_mtu_error()`

Input: the already-encapsulated skb, the original inner length, and the
outer route MTU.  It computes the exact encapsulation length from the skb,
reports `max(outer MTU - encapsulation length, 1280)` against the rewound
inner packet, and returns `-EMSGSIZE` so the caller drops the original.
For an inner packet at or below 1280 it sets `ignore_df` and clears the
inner `frag_max_size`, allowing the tunnel packet to fragment.  It also
updates the `INTOOBIGERRORS` and `FRAGFAILS` counters that the generic
path used to update.

### Call site in `seg6_input_core()`

The outer route has just been resolved.  The helper runs only for
`ENCAP`/`ENCAP_RED` states, only for IPv6-in-IPv6 forwarding, and only for
non-GSO skbs.  It uses `ip6_dst_mtu_maybe_forward(dst, true)`, matching
the check it pre-empts.  On `-EMSGSIZE` the existing `drop:` label releases
the outer dst and frees the skb.

### Why no new helper is needed for the local output path

`ip6_xmit()` already checks `dst6_mtu(dst)` and subtracts
`lwtstate->headroom`, so the locally generated path reports the inner MTU
before the LWT output redirect.  The earlier output-path hunk was removed
as dead code.  The standalone test verifies both the local rejection and a
fitting local delivery.

## 5. skb lifetime and reference counts

The forwarded skb is owned by the input path.  The helper rewinds it in
place, sends an ICMPv6 error that only reads it, and returns `-EMSGSIZE`.
The caller's `drop:` releases the outer dst and frees the skb.  There is
no clone and no extra dst reference.  `IP6CB(skb)->iif` is preserved so
the ICMPv6 source is selected in the original forwarding domain.

## 6. Standards rationale

- RFC 2473 sections 6.7, 7.1, 8 and 8.2: the tunnel entry point reports
  the effective inner MTU or fragments when the original packet is at or
  below the IPv6 minimum link MTU.
- RFC 8201: PMTU discovery for the original sender.
- RFC 8200: the IPv6 minimum link MTU is 1280; the advertised inner MTU is
  clamped to it.
- The PTB is sent against the original inner packet, not the outer header.

## 7. Historical Fixes justification

`6c8702c60b88` ("ipv6: sr: add support for SRH encapsulation and injection
with lwtunnels") is in v4.10 and introduced the encapsulation path and the
absence of an outer-MTU check.  v4.10 and v6.1 source inspection confirms
the same gap; the v6.1 kernel reproduces the failure.  The v4.10 image did
not reach the console with the current toolchain, so no v4.10 execution
result is claimed.  The claim is limited to the first release containing
the feature, not to a decade of exact execution.

## 8. Selftest before/after

Submission candidate, same test file and environment:

| Kernel | Result |
|---|---|
| unmodified baseline `02c5f0a67` | 23 PASS, 17 FAIL, exit 1 |
| Condition A only `637d69b1e` | 40 PASS, 0 FAIL, exit 0 |

The baseline fails every Condition A case; the A-only kernel passes all
40 assertions.  Logs: `manifests/h8-v/evidence/selftest-baseline-standalone.log`
and `selftest-a-only-standalone.log`.  Details: `manifests/h8-v/selftest.md`.

The experimental combined A/B test (not the submission test) produced
44/24/1 on the baseline, 57/11/1 on A-only, and 68/0/1 on the complete
experimental candidate.

## 9. Broader regressions and debug kernel

The selected existing SRv6 selftests and the KASAN/lockdep selftest were
run for the experimental full series and are recorded in
`manifests/h8-v/regressions.md`: the selected tests match the baseline,
`srv6_encap_lookup_l3vpn_test.sh` has 24 identical pre-existing failures
on both, and the debug kernel produced no detector output.

These runs were **not** repeated for the A-only candidate.  The A code is
identical; an A-only broader rerun is a remaining pre-submission action.

## 10. Condition B excluded

Condition B is not submitted.  The supplementary review found that
identical inner addresses, first SID and tunnel source across two VRFs
cannot uniquely identify the originating routing context.  The
experimental H8-V rework rejects a second match, but that is safe
rejection, not a complete association.  The open issues are:

- the legacy first-match lookup and the remaining ambiguity;
- the encapsulation-length check after candidate selection;
- generic IPv6-in-IPv6 interception, including `ip6tnl` and no-SRH
  reduced encapsulation;
- multiple overlapping VRFs, different insertion orders and route
  withdrawal/replacement in the B test;
- older B test hygiene.

## 11. Known limitations

- Condition B is parked; the experimental three-patch series must not be
  submitted.
- The A-only candidate has not yet been rerun on the intended `net` target
  or against the broader selected selftests; those records were produced
  for the experimental full series.
- Fragmented outer SRv6 packets are not decapsulated by the baseline; the
  test reports SKIP.
- IPv4-in-IPv6 PMTU, GSO/nonlinear skbs and L2 encapsulation are outside
  the demonstrated defect and are not covered.
- The H8 two-site Cilium/FRR application run is **NOT_EXECUTED**.  The
  candidate booted in a disposable Docker VM and loaded the H8 images, but
  `runc` could not create the first privileged container because of an
  initramfs procfs/user-namespace setup failure.  This is recorded as a
  limitation, not PASS; the namespace PMTUD conditions are covered by the
  selftest.

## 12. Proposed cover letter

```
Subject: [PATCH net 0/2] seg6: report the effective inner MTU on LWT encapsulation failure

This series fixes the SRv6 LWT encapsulation forwarding PMTU defect.

Patch 1 reports the effective inner MTU when an encapsulation route makes
a forwarded packet exceed the outer route MTU.  The original sender now
receives a Packet Too Big with the correct inner MTU instead of the error
being addressed to the tunnel ingress.  The forwarding path rewinds the
original packet, preserves the ingress interface for source selection,
and fragments the tunnel packet when the original packet is at or below
the IPv6 minimum link MTU.

Patch 2 adds a namespace-only regression test covering full, reduced and
no-SRH encapsulation, one and three segments, VRF and non-VRF headends,
separate inner/outer routing contexts, local output and IPv6 minimum-MTU
fragmentation.

The test fails on the unmodified baseline and passes on the patched
kernel.  A downstream PTB relay for the outer tunnel packet is not
included in this series; it remains under investigation for a separate
submission.
```

## 13. AI-assistance disclosure

The diagnosis, reproducer, kernel change, selftest and test execution were
developed with an AI coding assistant (Reasonix, model `deepseek-flash`)
under human direction.  The commits are authored by the owner and carry:

```
Assisted-by: Reasonix (deepseek-flash) <reasonix@deepseek.invalid>
```

The address is a non-routable tool identifier, not a human attribution.
No `Signed-off-by`, `Tested-by`, `Reviewed-by`, `Acked-by` or other
attribution was added.  This 7.4.0-rc5 checkpatch predates the
`Assisted-by` tag and reports it as non-standard; the owner should confirm
the exact current format before posting.

## 14. Remaining human review

1. Read patch 1 and the standalone test.
2. Confirm the current `Assisted-by` format and add the owner's
   `Signed-off-by` (DCO).
3. Rerun the A-only series on the intended `net` target and the broader
   selected selftests.
4. Post as `[PATCH net]` only after review.
5. Decide on stable backport and `Cc: stable` after acceptance.

## 15. Commands for local inspection

```
cd /home/vadim/linux-devel/net-next
git log --oneline 02c5f0a67..h8v-a
git show 637d69b1e
git show 4935c1921
git diff 02c5f0a67..h8v-a -- net/ipv6/seg6_iptunnel.c
scripts/checkpatch.pl --no-tree --strict --no-signoff \
  /home/vadim/linux-devel/patches-h8v-a3/*.patch

cd /home/vadim/linux-devel/net-target
patch -p1 --dry-run < /home/vadim/linux-devel/patches-h8v-a3/0001-*.patch
```
