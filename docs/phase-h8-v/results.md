# H8-V results — upstream SRv6 PMTUD candidate

Date: 2026-12-05.  Status: Condition A is the standalone submission
candidate; Condition B is experimental and not submitted; H8 two-site
integration was not executed.  Stopped at the owner's submission-review
gate.  Nothing was submitted and no maintainer was contacted.

## 1. Baseline and target

| Item | Value |
|---|---|
| Development baseline | net-next `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d` (local snapshot `02c5f0a67`) |
| Intended target | net `e9d78fc6741ac06d438cf64e314c28e57014432a`, Linux 7.4.0-rc5 |
| Submission series | `637d69b1e` + `4935c1921` (Condition A only) |
| Experimental series (not submitted) | `e28bc681a` + `a4b9f11e3` + `5e624fa5e` |
| Patch files | `/home/vadim/linux-devel/patches-h8v-a3/` |
| Target-tree build | `/home/vadim/linux-devel/build-net-target` (experimental full series) |
| Config SHA-256 | `b8f7b18d62e8262905921afdf6b1986f3eb41ef72977df9f23699fcf5690b581` |

The Condition A correction is a bug fix with a `Fixes:` tag, not a new
feature.  The target-tree build and combined selftest recorded in
`../manifests/h8-v/target-tree.md` were produced for the experimental full
series; an A-only target-tree rerun is still required before posting.

## 2. Condition A — final mechanism

`seg6_input_core()` encapsulates a forwarded inner packet before the outer
route is known.  The generic IPv6 output path then sees an oversized outer
packet and quotes the outer header in an ICMPv6 PTB addressed to the tunnel
ingress.  The original sender never learns the reduced MTU.

The final patch adds `seg6_lwt_mtu_error()` to the LWT input path only.  It
uses the exact encapsulation length (`skb->len - inner_len`), reports
`max(outer MTU - encapsulation length, 1280)` against the original inner
packet, and rewinds the skb in place.  The skb is immediately dropped, so
no clone is needed.  `IP6CB(skb)->iif` is preserved for ICMPv6 source
selection.  For an original packet at or below 1280 bytes the outer packet
is allowed to fragment and the inner `frag_max_size` is cleared; for a
larger original packet the PTB path is taken even if `ignore_df` was set
by conntrack defragmentation.

The locally generated output path is not modified: `ip6_xmit()` already
checks `dst6_mtu(dst)` and subtracts `lwtstate->headroom`, so it reports
the correct inner MTU before the LWT output redirect.  The standalone test
verifies this path.

Call path:

```
ip6_input -> ip6_rcv_finish -> dst_input
  -> seg6_input (LWT input redirect)
     -> seg6_do_srh -> __seg6_do_srh_encap / _red
     -> seg6_input_route -> dst_cache or ip6_route_input
     -> seg6_lwt_mtu_error -> icmpv6_send(inner) -> drop
```

skb ownership: the packet is already owned by the input path; the helper
does not clone, does not take a dst reference, and the caller's `drop:`
label releases the outer dst and frees the skb.  `icmpv6_send()` only reads
the rewound skb.

## 3. Condition B — experimental, not submitted

Condition B is not part of the submission candidate.  The supplementary
review established that the association cannot uniquely identify the
originating routing context when identical inner addresses, first SID and
tunnel source exist across VRFs.  The experimental H8-V rework evaluates
all candidates and drops ambiguous errors, but that is safe rejection, not
a complete association.  The open issues are recorded in
`../manifests/h8-v/experimental-condition-b.md`:

- the legacy H8-IV lookup returned the first match; the experimental
  rework rejects a second match but still cannot distinguish identical
  quotes;
- the encapsulation-length check happens after candidate selection, so a
  valid candidate can be rejected as ambiguous because an invalid one
  matched first;
- the ICMPv6 hook still intercepts every IPv6-in-IPv6 PTB before
  `ip6ip6_err()`, including conventional `ip6tnl` and no-SRH reduced
  encapsulation;
- the experimental VRF test still lacks multiple overlapping VRFs,
  different insertion orders and route withdrawal/replacement;
- the experimental test retains the older hygiene.

The experimental three-patch series remains in the development tree for
reference only.  It must not be submitted until those issues are resolved.

## 4. Independent review

Three independent reviews were completed for the original candidate
(Condition A, Condition B association/security, selftest), followed by the
supplementary review that split the submission.  Their findings and
resolutions are in `../manifests/h8-v/review.md`.

The Condition A review produced the narrow input-path-only mechanism:
removed the dead local-output hunk, rewound in place instead of cloning,
kept `IP6CB`, used mode-based gating and `frag_max_size` handling, used
the forwarding MTU helper, and accounted for the existing counters.

The supplementary review required the A-only submission, the `Assisted-by`
disclosure, and the explicit parking of Condition B.  The A-only test now
uses standard `lib.sh` namespace helpers, checked setup, secure temporary
state, capture synchronization and exact PTB MTU assertions.

## 5. Selftest before and after

Submission candidate, same test file and environment:

| Run | Kernel | PASS | FAIL | Exit |
|---|---|---|---|---|
| A | unmodified baseline `02c5f0a67` | 23 | 17 | 1 |
| B | Condition A only `637d69b1e` | 40 | 0 | 0 |

Every Condition A case fails on the unmodified baseline and passes on the
A-only kernel.  Details and logs: `../manifests/h8-v/selftest.md`.

The experimental combined A/B test (not the submission test) produced:

| Run | Kernel | PASS | FAIL | SKIP | Exit |
|---|---|---|---|---|---|
| A | unmodified baseline | 44 | 24 | 1 | 1 |
| B | Condition A only | 57 | 11 | 1 | 1 |
| C | complete experimental candidate | 68 | 0 | 1 | 0 |

The single SKIP is fragmented SRv6 outer-packet decapsulation, which the
unmodified baseline does not deliver either.

## 6. Broader regressions and debug kernels

Recorded in `../manifests/h8-v/regressions.md`.  The selected existing
network selftests were run for the experimental full series: three pass on
both kernels, and `srv6_encap_lookup_l3vpn_test.sh` has the same 24
failures on the baseline and the candidate, so they are
pre-existing/environmental and are not suppressed.  The KASAN/lockdep
kernel completed the full experimental selftest with no detector output.

These runs were not repeated for the A-only series.  The A code is
identical; an A-only broader rerun is a remaining pre-submission action.

## 7. Historical attribution

`6c8702c60b88` is in v4.10 and introduced the LWT encapsulation paths.
v4.10 source has no outer-MTU check and no LWT error handler; v6.1 source
has the same gap; the v6.1 kernel built from source reproduces both
failures.  The exact v4.10 image did not reach the console with the
current toolchain and no execution result is claimed for it.  The
attribution claim is "introduced with the feature in v4.10", not "the
exact failure was executed for every release since v4.10".

## 8. Known limitations

- Condition B is not submitted.  Its routing-context ambiguity and the
  other open findings are recorded in `experimental-condition-b.md`.
- The A-only series has not yet been rerun on the intended `net` target or
  against the broader selected selftests; the existing target-tree,
  selected-selftest and KASAN/lockdep records were produced for the
  experimental full series.
- Fragmented outer packets with SRv6 decapsulation are not delivered by
  the unmodified baseline; the test reports SKIP.
- IPv4-in-IPv6 original packets, GSO skbs, nonlinear skbs and L2
  encapsulation are outside the demonstrated defect and are not covered.
- The candidate kernel booted in a disposable Docker VM and loaded the H8
  images, but `runc` could not create the first privileged container
  because of a procfs/user-namespace setup failure in the initramfs
  environment.  The H8 two-site Cilium/FRR application run is therefore
  **NOT_EXECUTED**, not PASS.  The namespace PMTUD conditions are covered
  by the selftest.  See `../manifests/h8-v/h8-integration.md`.

## 9. Boundaries

No production Kubernetes change, no IPv4 fallback, no kernel deployment on
production systems, no ER-X mutation, no release/tag/merge, no security
waiver and no upstream submission.  D2 `RECOVERY_REQUIRED` remains
binding.  Historical PMTUD FAIL, the H8-II baseline and all published
evidence are preserved.
