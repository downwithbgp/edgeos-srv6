# Experimental Condition B — not submitted

## Status

Condition B is **experimental and is not part of the upstream submission
candidate**.  It must not be submitted until the routing-context ambiguity
and the other open findings below are resolved.

The submission candidate is the two-patch Condition A series described in
`patch-series.md`.  Condition B remains in the development tree only.

## Experimental series

The H8-V experimental series is:

| # | Commit | Subject |
|---|---|---|
| 1 | `e28bc681a` | `seg6: report the effective inner MTU on LWT encapsulation failure` |
| 2 | `a4b9f11e3` | `seg6: relay ICMPv6 Packet Too Big for LWT encapsulation` |
| 3 | `5e624fa5e` | `selftests: net: add SRv6 LWT PMTU regression tests` |

The earlier H8-IV candidates were `42c40bb4b`, `594c28b17` and
`7c9f69f21`.  The H8-V rework added the full SRH/source/table matching,
uniqueness rejection, trusted encapsulation length and the combined
selftest.

## What the experimental design does

The experimental handler is called from `icmpv6_notify()` for an
IPv6-in-IPv6 PTB.  It validates the quoted outer and inner headers, the
SRH when present, the advertised MTU and the encapsulation offset.  It
then scans the IPv6 FIB tables for an SRv6 LWT state whose:

- outer packet would have been routed in the receiving L3 domain;
- quoted outer destination and full on-wire SRH match;
- tunnel source matches `set_tun_src()`;
- inner destination resolves in the state's own FIB table back to the
  same state.

A second match is treated as ambiguous and the error is not relayed.
Otherwise the handler updates the outer PMTU in the appropriate domain,
relays a PTB through the matched inner route, and still calls
`raw6_icmp_error()` for raw-socket consumers.  Malformed or unmatched
errors return `-ENOENT` and continue through the generic IPv6-in-IPv6
path.

## Why it is not submitted

The supplementary review established that the quoted packet cannot
uniquely identify the originating routing context when two VRFs have
identical inner addresses, first SID and tunnel source.  The experimental
rework drops the error when two states match, which is safe, but it is
rejection rather than a complete association.  A maintainable upstream
fix needs a more defensible identity or an explicit statement that such
configurations are ambiguous and their errors are intentionally dropped.

## Open findings

1. **First-match legacy and remaining ambiguity.**  The H8-IV code
   returned the first matching route across all FIB tables.  The H8-V
   rework evaluates all candidates, but states that are identical in all
   matched fields remain indistinguishable.
2. **Ordering of checks.**  The encapsulation-length check is performed
   after `seg6_lwt_err_dst()` returns, so a valid candidate can be
   reported as ambiguous because an invalid candidate matched first.
   The length must be part of the per-candidate identity.
3. **Generic IPv6-in-IPv6 interception.**  The hook runs for every
   IPv6-in-IPv6 PTB before `ip6ip6_err()`.  It falls through on
   `-ENOENT`, but the all-table scan runs for unrelated errors, and a
   no-SRH reduced encapsulation state can match a conventional `ip6tnl`
   quote.  The hook must be narrowed and the behavior of `ip6tnl` and
   no-SRH reduced encapsulation tested.
4. **VRF test coverage.**  The experimental test still lacks multiple
   overlapping VRFs, different route insertion orders, and route
   withdrawal/replacement.  The new A-only test has separate inner/outer
   VRF contexts, but that is not sufficient for the B association.
5. **Test hygiene.**  The experimental combined test retains the older
   namespace naming and capture synchronization.  The A-only test's
   `lib.sh`, checked setup, secure temporary state, capture wait and exact
   MTU assertions should be carried over before B is proposed.

## Decision

No Condition B patch was submitted.  Any future B series must resolve the
findings above, add the discriminating VRF and `ip6tnl`/no-SRH tests, and
pass the broader regression and debug-kernel qualification on its own.
