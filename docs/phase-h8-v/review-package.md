# H8-V owner review package

## 1. Exact target and baseline

- Upstream target: `net` `e9d78fc6741ac06d438cf64e314c28e57014432a`,
  Linux 7.4.0-rc5.
- Development baseline: net-next
  `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d`, imported locally as
  `02c5f0a6722b80ed50f0fb81a762d48654ac5d31`.
- EdgeOS evidence HEAD: `bf716a1`.
- Series: `e28bc681a` + `a4b9f11e3` + `5e624fa5e`.
- Patch files: `/home/vadim/linux-devel/patches-h8v/`.
- The target kernel built from the patched `net` snapshot and passed the
  final selftest (`manifests/h8-v/target-tree.md`).

## 2. Final diffstat and series

```
 e28bc681a seg6: report the effective inner MTU on LWT encapsulation failure
  net/ipv6/seg6_iptunnel.c | 67 ++++++++++++++++++++++++++++++++++++++++++++++

 a4b9f11e3 seg6: relay ICMPv6 Packet Too Big for LWT encapsulation
  include/net/seg6.h       |  4 +++
  net/ipv6/icmp.c          | 10 +++++
  net/ipv6/seg6_iptunnel.c | 301 +++++++++++++++++++++++++++++++++++++++++++++

 5e624fa5e selftests: net: add SRv6 LWT PMTU regression tests
  tools/testing/selftests/net/Makefile              |   2 +
  tools/testing/selftests/net/srv6_lwt_pmtu.sh      | 632 ++++++++++++++++++
  tools/testing/selftests/net/srv6_lwt_pmtu_ptb.c   | 414 ++++++++++++++++++
```

## 3. Plain-language explanation

Condition A: an SRv6 encapsulation route makes a forwarded packet bigger
before the router checks the egress MTU.  When the enlarged packet does not
fit, Linux tells the tunnel ingress itself, not the original sender.  The
fix checks the enlarged packet against the outer route at the point where
the outer route is known, and sends the sender a PTB with the inner MTU.

Condition B: a downstream router sends a PTB for the outer tunnel packet
back to the ingress.  Linux sees an IPv6-in-IPv6 error, finds no
`ip6_tnl`, and discards it.  The fix recognizes the quoted SRv6 tunnel
packet, finds the unique encapsulation route that could have produced it,
updates the outer PMTU, and relays a correctly scoped PTB to the inner
sender.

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

### `seg6_lwt_encap_len()`

Returns the trusted outer header length for an ENCAP or ENCAP_RED state:
40 + SRH length, 40 for no-SRH reduction, and 40 + SRH length - 16 for a
reduced SRH.  It is used instead of the quoted `offset` for MTU arithmetic.

### `seg6_lwt_srh_match()`

Compares the quoted on-wire SRH against the state's configured SRH:
header fields, `first_segment`, `segments_left`, and the full segment list.
It accepts the full, reduced and no-SRH forms.  TLV content is not part of
the routing identity; HMAC may be rewritten by the output path.

### `seg6_lwt_err_src_match()`

Mirrors `set_tun_src()`: explicit `tunsrc`, per-netns `tun_src`, then the
dynamic source in the inner route's L3 domain.  This prevents a spoofed
outer source from being associated with a state it could not have used.

### `seg6_lwt_err_dst()`

Iterates the IPv6 FIB table hash under RCU.  For each quoted inner
destination it resolves the route in each table, requires a SEG6 LWT
state, and checks the receiving L3 domain, the state's route table, the
full SRH and the tunnel source.  A second match returns NULL with
`ambiguous = true`; the caller then does not relay.  The returned dst is
held by the caller and released after the relay.

### `seg6_lwt_err()`

Validates the ICMPv6 type/code, MTU >= 1280, offset and quote bounds,
reloads the quoted headers after the last `pskb_may_pull()`, and dispatches
to the association helper.  It verifies that `offset` equals the trusted
encapsulation length, computes the inner MTU, updates the outer PMTU in
the correct domain, and relays a clone through the matched inner route.
Malformed/mismatched input returns `-ENOENT`; only a relayed error returns
0.

### `icmpv6_notify()` hook

Calls `seg6_lwt_err()` for `IPPROTO_IPV6`.  On success it still calls
`raw6_icmp_error()` and consumes the skb; on `-ENOENT` it continues with
the existing `ip6ip6_err()`/raw path.

## 5. Routing-context recovery

The route's FIB table is recorded in `struct seg6_lwt` at
`seg6_build_state()` time.  The error arrives on an interface in a known
L3 domain.  A candidate state is plausible only if its outer packet would
have been routed in that domain: an explicit `SEG6_IPTUNNEL_TABLE` is
authoritative; otherwise the route's own table is used.  The quoted inner
destination is then resolved in the candidate's table and must return the
same state.  The full outer SRH distinguishes overlapping tenants.  If the
quoted packet cannot distinguish two states, the error is dropped rather
than delivered to an arbitrary VRF.

## 6. skb lifetime and reference counts

- Condition A: the input path owns the skb.  The helper rewinds it in
  place, sends an ICMPv6 error that only reads it, and returns
  `-EMSGSIZE`.  The caller's `drop:` releases the outer dst and frees the
  skb.  No clone and no extra dst reference.
- Condition B: `icmpv6_notify()` owns the ICMP skb.  The handler holds the
  matched dst reference, clones the skb for the relay, drops the clone's
  dst reference, sends the ICMPv6 error, frees the clone, then releases
  the matched dst.  The original skb is untouched and is still available
  for `raw6_icmp_error()`.
- `seg6_lwt_err_dst()` releases every non-matching dst inside the RCU
  section with `dst_release()` (deferred destruction), and returns the
  matching reference to the caller.

## 7. Standards rationale

- RFC 2473 sections 6.7, 7.1, 8 and 8.2: the tunnel entry point reports
  the effective inner MTU or fragments when the original packet is at or
  below the IPv6 minimum link MTU.
- RFC 8201: PMTU discovery for the original sender.
- RFC 8200: the IPv6 minimum link MTU is 1280; the advertised inner MTU is
  clamped to it.
- The PTB is sent against the original inner packet, not the outer header,
  and is scoped to the routing domain of the matched inner route.

## 8. Historical Fixes justification

`6c8702c60b88` ("ipv6: sr: add support for SRH encapsulation and injection
with lwtunnels") is in v4.10 and introduced both the encapsulation path and
the absence of an LWT error handler.  v4.10 and v6.1 source inspection
confirms the same gaps; the v6.1 kernel reproduces both failures.  The
v4.10 image did not reach the console with the current toolchain, so no
v4.10 execution result is claimed.  The claim is limited to the first
release containing the feature, not to a decade of exact execution.

## 9. Selftest before/after

| Kernel | Result |
|---|---|
| unmodified baseline | 44 PASS, 24 FAIL, 1 SKIP, exit 1 |
| Condition A only | 57 PASS, 11 FAIL, 1 SKIP, exit 1 |
| complete candidate | 68 PASS, 0 FAIL, 1 SKIP, exit 0 |
| net target, complete | 68 PASS, 0 FAIL, 1 SKIP, exit 0 |
| KASAN/lockdep complete | 68 PASS, 0 FAIL, 1 SKIP, exit 0 |

The only SKIP is fragmented SRv6 outer-packet decapsulation, which the
unmodified baseline does not deliver either.  Details:
`manifests/h8-v/selftest.md`.

## 10. Broader regressions and debug kernel

See `manifests/h8-v/regressions.md`.  The selected existing SRv6 selftests
match the baseline; `srv6_encap_lookup_l3vpn_test.sh` has 24 identical
pre-existing failures on both kernels.  The KASAN/lockdep kernel produced
no detector output.

## 11. Known limitations

- The association is an O(number of FIB tables) RCU scan.  It is bounded by
  administrator-created tables and only runs for a PTB with a plausible
  quote.  A registry was evaluated but rejected for this fix.
- HMAC TLV content is not compared; policies differing only in an HMAC key
  are ambiguous and dropped.
- Fragmented outer SRv6 packets are not decapsulated by the baseline; the
  test reports SKIP.
- IPv4-in-IPv6 PMTU, GSO/nonlinear skbs, HMAC and L2 encapsulation are not
  covered.
- The H8 two-site Cilium/FRR application run is **NOT_EXECUTED**.  The
  candidate booted in a disposable Docker VM and loaded the H8 images, but
  `runc` could not create the first privileged container because of an
  initramfs procfs/user-namespace setup failure.  This is recorded as a
  limitation, not as PASS; the namespace PMTUD conditions are covered by the
  selftest.

## 12. Proposed cover letter

```
Subject: [PATCH net 0/3] seg6: fix SRv6 LWT encapsulation PMTU handling

This series fixes two related PMTU defects in the SRv6 lightweight tunnel
encapsulation path.

Patch 1 reports the effective inner MTU when an encapsulation route makes
a forwarded packet exceed the outer route MTU.  The original sender now
receives a Packet Too Big with the correct inner MTU instead of the error
being addressed to the tunnel ingress.

Patch 2 relays an ICMPv6 Packet Too Big received for a downstream outer
packet.  The quoted outer packet is associated with a unique SRv6 LWT
state using the receiving L3 domain, the full outer header and SRH, the
tunnel source and the inner route in the state's own FIB table.  Ambiguous
errors are not delivered into an arbitrary VRF.  The advertised MTU is
derived from the configured encapsulation length, not from the quoted
packet.

Patch 3 adds a namespace-only selftest covering full, reduced and no-SRH
encapsulation, multiple segment-list lengths, VRF and non-VRF operation,
forwarded and local traffic, two-VRF association and ambiguity, and
malformed/spoofed PTBs.

The series has been tested on the net target and on a net-next
development snapshot.  The selftest fails on the unmodified baseline,
passes Condition A alone and still fails Condition B there, and passes
completely on the full series.  IPv4-in-IPv6 PMTU, GSO and fragmented
outer SRv6 decapsulation are not covered and are reported as such.

...
```

## 13. AI-assistance disclosure

The diagnosis, reproducer, kernel changes, selftest and test execution were
developed with an AI coding assistant (Reasonix) under human direction.
The assistant did not add `Signed-off-by`, `Tested-by`, `Reviewed-by`,
`Acked-by` or other attribution.  The owner must review every change,
verify the AI-assisted content, and add their own `Signed-off-by` to
certify the DCO before posting.

## 14. Remaining human review

1. Read the two code patches and the selftest.
2. Re-run `checkpatch.pl --no-tree --strict --no-signoff` on the patch
   files (the intentional missing S-o-b is the only expected error without
   `--no-signoff`).
3. Inspect the target-tree diff and decide on `0001` alone versus the
   three-patch series.
4. Add the owner's `Signed-off-by` and post as `[PATCH net]` only after
   review.
5. Decide on stable backport and `Cc: stable` after acceptance.

## 15. Commands for local inspection

```
cd /home/vadim/linux-devel/net-next
git log --oneline 02c5f0a67..h8v
git show e28bc681a
git show a4b9f11e3
git show 5e624fa5e
git diff 02c5f0a67..h8v -- net/ipv6/seg6_iptunnel.c net/ipv6/icmp.c include/net/seg6.h
scripts/checkpatch.pl --no-tree --strict --no-signoff \
  /home/vadim/linux-devel/patches-h8v/*.patch

cd /home/vadim/linux-devel/net-target
patch -p1 --dry-run < /home/vadim/linux-devel/patches-h8v/0001-*.patch
```
