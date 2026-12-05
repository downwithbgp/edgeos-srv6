# H8-V results — upstream SRv6 PMTUD candidate

Date: 2026-12-05.  Status: standalone qualification complete; H8 two-site
integration not executed; stopped at the owner's submission-review gate.
Nothing was submitted and no maintainer was contacted.

## 1. Baseline and target

| Item | Value |
|---|---|
| Development baseline | net-next `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d` (local snapshot `02c5f0a67`) |
| Intended target | net `e9d78fc6741ac06d438cf64e314c28e57014432a`, Linux 7.4.0-rc5 |
| Final series | `e28bc681a` + `a4b9f11e3` + `5e624fa5e` |
| Patch files | `/home/vadim/linux-devel/patches-h8v/` |
| Target-tree build | `/home/vadim/linux-devel/build-net-target` |
| Config SHA-256 | `b8f7b18d62e8262905921afdf6b1986f3eb41ef72977df9f23699fcf5690b581` |

Both code changes are appropriate for `net`: they are bug fixes with a
`Fixes:` tag, not new features.  The target tree applies the series with a
small context offset in `net/ipv6/icmp.c`; the target build and selftest
result are recorded in `../manifests/h8-v/target-tree.md`.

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
the correct inner MTU before the LWT output redirect.  The selftest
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

## 3. Condition B — final mechanism

The ICMPv6 PTB is associated with a unique LWT state using all of:

1. The receiving L3 domain.  A state whose outer packet would have been
   routed in a different domain is not a candidate.
2. The quoted outer destination and the complete on-wire SRH image
   (header fields, segment list, reduced/full/no-SRH form).  TLV content,
   including HMAC, is not part of the routing identity; it is rewritten by
   the output path and is not needed to identify the segment list.
3. The tunnel source, mirroring `set_tun_src()`: explicit `tunsrc`, then
   the per-netns source, then the dynamic source in the inner route's L3
   domain.
4. A lookup of the quoted inner destination in the state's own FIB table.
   The route must lead back to that LWT state.

If more than one state matches, the error is not relayed.  A candidate
from a different table or with a different SRH cannot be selected by
iteration order.  Withdrawn or replaced routes do not match.

The advertised inner MTU is computed from the configured encapsulation
length, not from the quoted `offset`; `offset` must equal the trusted
length.  Advertised MTUs below 1280 are rejected.  The outer PMTU is
updated in the explicit outer lookup VRF when configured, otherwise in
the receiving domain.  The relay is sent through the matched inner route's
device and L3 domain, with `IP6CB(skb2)->iif` set from that device.

`icmpv6_notify()` calls the handler for `IPPROTO_IPV6`; a handled error
still calls `raw6_icmp_error()` so existing raw-socket consumers are not
silently cut off.  Malformed or unmatched errors return `-ENOENT` and
continue through the generic IPv6-in-IPv6 path.

Call path:

```
icmpv6_rcv -> icmpv6_notify -> seg6_lwt_err
  -> validate quote / reload pointers after pskb_may_pull
  -> seg6_lwt_err_dst (RCU, fib_table_hash, ip6_pol_route)
  -> seg6_lwt_srh_match + seg6_lwt_err_src_match
  -> ip6_update_pmtu
  -> optional skb_clone + icmpv6_send
  -> raw6_icmp_error in icmpv6_notify
```

skb ownership: the ICMP skb remains owned by `icmpv6_notify()`; the relay
uses a clone, drops its dst reference, and frees the clone.  The matched
dst reference is held until after `icmpv6_send()` and then released.

Routing-context recovery: the route's FIB table is stored in the LWT state
at `seg6_build_state()` time (`route_table`).  For the common route case
this is the table that installed the state.  For nexthop-object states the
field can be zero; the receiving domain and full outer tuple then decide,
and ambiguity is still rejected.

## 4. Independent review

Three independent reviews were completed (Condition A, Condition B
association/security, selftest).  Their findings and resolutions are in
`../manifests/h8-v/review.md`.  The substantive changes from the H8-IV
candidate were:

- removed the dead local-output hunk;
- in-place rewind instead of clone + `IP6CB` memset;
- mode-based gating and `frag_max_size` handling;
- full SRH matching and trusted encapsulation length;
- uniqueness/ambiguity rejection across FIB tables;
- receiving-domain / explicit-outer-table PMTU scoping;
- raw-socket notification preservation and no `-EINVAL` absorption;
- complete quote validation and pointer reloads;
- fresh selftest coverage for association, ambiguity and malformed input.

## 5. Selftest before and after

The same final test file and environment were used:

| Run | Kernel | PASS | FAIL | SKIP | Exit |
|---|---|---|---|---|---|
| A | unmodified baseline `02c5f0a67` | 44 | 24 | 1 | 1 |
| B | Condition A only `e28bc681a` | 57 | 11 | 1 | 1 |
| C | complete candidate `5e624fa5e` | 68 | 0 | 1 | 0 |

The baseline fails both conditions.  The A-only kernel passes all
Condition A cases and still fails Condition B.  The complete series passes
all applicable cases.  The single SKIP is fragmented SRv6 outer-packet
decapsulation, which the unmodified baseline does not deliver either.
Details: `../manifests/h8-v/selftest.md`.

## 6. Broader regressions and debug kernels

Recorded in `../manifests/h8-v/regressions.md`.  The selected existing
network selftests were run in the same disposable VM: three pass on both
kernels, and `srv6_encap_lookup_l3vpn_test.sh` has the same 24 failures
on the baseline and the candidate, so they are pre-existing/environmental
and are not suppressed.  The KASAN/lockdep kernel completed the full
selftest with no detector output.

## 7. Historical attribution

`6c8702c60b88` is in v4.10 and introduced the LWT encapsulation paths.
v4.10 source has no outer-MTU check and no LWT error handler; v6.1 source
has the same gap; the v6.1 kernel built from source reproduces both
failures.  The exact v4.10 image did not reach the console with the
current toolchain and no execution result is claimed for it.  The
attribution claim is "introduced with the feature in v4.10", not "the
exact failure was executed for every release since v4.10".

## 8. Known limitations

- The error-path association scans the FIB table hash.  The cost is
  O(number of administrator-created tables), RCU-only, and runs only for
  an ICMPv6 PTB that passes the quote validation.  A dedicated registry
  was evaluated and rejected for this fix; the residual cost is an
  explicit limitation, not hidden behind "it is the error path".
- HMAC TLV content is not compared.  Policies that differ only in an HMAC
  key are ambiguous and their errors are dropped.
- Fragmented outer packets with SRv6 decapsulation are not delivered by
  the unmodified baseline; the selftest reports SKIP.
- IPv4-in-IPv6 original packets, GSO skbs, nonlinear skbs and L2
  encapsulation are outside the demonstrated defect and are not covered.
- The target-tree build/test result is recorded separately.  The candidate
  kernel booted in a disposable Docker VM and loaded the H8 images, but
  `runc` could not create the first privileged container because of a
  procfs/user-namespace setup failure in the initramfs environment.  The
  H8 two-site Cilium/FRR application run is therefore **NOT_EXECUTED**,
  not PASS.  The namespace PMTUD conditions are covered by the selftest.
  See `../manifests/h8-v/h8-integration.md`.

## 9. Boundaries

No production Kubernetes change, no IPv4 fallback, no kernel deployment on
production systems, no ER-X mutation, no release/tag/merge, no security
waiver and no upstream submission.  D2 `RECOVERY_REQUIRED` remains
binding.  Historical PMTUD FAIL, the H8-II baseline and all published
evidence are preserved.
