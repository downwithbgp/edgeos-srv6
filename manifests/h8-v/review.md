# H8-V independent review and resolutions

Three independent reviewers examined the H8-IV candidate series before the
final rework: one on the Condition A mechanism, one on Condition B error
association and security, and one on the selftest.  The findings below are
the substantive ones; style-only comments were handled separately.

## Condition A

| Finding | Resolution |
|---|---|
| The output-path hunk cannot emit an ICMPv6 because `skb->dev` is NULL for locally generated traffic on an LWT output-redirect route. | Removed the output-path hunk.  The local output path is already covered by `ip6_xmit()`'s `dst6_mtu()` check, which subtracts `lwtstate->headroom`.  The selftest verifies the local rejection and a fitting local delivery. |
| `memset(IP6CB(inner), 0, ...)` destroyed `iif`, breaking link-local/VRF source selection. | The skb is rewound in place; `IP6CB` is not cleared, so the original ingress `iif` is retained. |
| The IPv6-in-IPv6 gate used `skb->inner_protocol`, which is stale for INLINE/L2ENCAP. | The gate now uses `slwt->tuninfo->mode` and admits only ENCAP/ENCAP_RED; the protocol fields are still checked. |
| The `ignore_df` branch could re-emit an outer-quoted PTB for conntrack-defragmented packets because `frag_max_size` was not handled. | Packets above 1280 always take the PTB path regardless of `ignore_df`.  For packets at or below 1280 the outer packet is allowed to fragment and the inner `frag_max_size` is cleared. |
| The input path used `dst_mtu()` instead of the forwarding MTU helper. | Uses `ip6_dst_mtu_maybe_forward(dst, true)`, matching the check it pre-empts. |
| Observability changed without accounting. | `INTOOBIGERRORS` and `FRAGFAILS` are incremented as `ip6_forward()` does. |
| A clone and `icmpv6_send` callback surgery were unnecessary. | The skb is dropped immediately, so it is rewound in place.  `icmpv6_send()` is retained instead of `icmpv6_ndo_send()` because the original `iif` is needed for source selection; the trade-off is documented. |
| IPv4-in-IPv6 and GSO remain uncovered. | Deliberately out of scope for the demonstrated defect; the selftest records them as unexecuted rather than passing. |

## Condition B

| Finding | Resolution |
|---|---|
| The all-table scan returned the first match and could cross VRF/tenant boundaries. | All candidates are evaluated.  A candidate is accepted only if its outer packet would have been routed in the receiving L3 domain, its quoted outer destination and full SRH match, its tunnel source matches, and resolving the inner destination in its own FIB table leads back to the state.  A second match makes the error ambiguous; it is not relayed. |
| The quoted SRH was effectively unvalidated, and the MTU came from the attacker-controlled `offset`. | The on-wire SRH image is compared field-by-field, including the segment list; the advertised MTU is the configured encapsulation length subtracted from the advertised outer MTU.  `offset` must equal the trusted encapsulation length. |
| The handler consumed errors and suppressed `raw6_icmp_error()` and generic handling. | Only a successfully relayed error returns 0.  `icmpv6_notify()` still invokes `raw6_icmp_error()` for it.  Malformed or unmatched errors return `-ENOENT` and follow the existing generic path. |
| `ip6_update_pmtu()` used the wrong routing instance. | The outer PMTU update uses the explicit outer lookup VRF when configured, otherwise the receiving domain.  The relay uses the matched inner route's device/L3 domain. |
| The source check was weaker than the actual tunnel source selection. | It mirrors `set_tun_src()`: explicit `tunsrc`, then the per-netns source, then the dynamic source in the inner route's L3 domain. |
| Pointers were used across `pskb_may_pull()`. | The quoted headers are reloaded after the last pull. |
| The scan is O(number of FIB tables) on the error path. | The cost is bounded by administrator-created tables and is RCU-only.  Every candidate is required to be unique, so iteration order does not affect the result.  A registry was evaluated and rejected for this fix because it would require a new lifetime/registration mechanism; the residual cost is recorded as a known limitation, not hidden behind the error path. |
| HMAC TLV content is not part of the match. | The segment list and SRH header fields identify the policy; the HMAC TLV is rewritten by the output path.  If two policies differ only in their HMAC key, they are treated as ambiguous and the error is dropped. |

## Selftest

| Finding | Resolution |
|---|---|
| The H8-IV test covered only the forwarded single-segment non-VRF/VRF happy paths. | Added full/reduced/no-SRH, one to three segments, VRF, local output, minimum-MTU, two-VRF association/ambiguity and crafted negative cases. |
| Fixed namespace names and `/tmp` files could collide. | Namespaces are suffixed with the shell PID; captures live in a per-run temporary directory. |
| Counter assertions were absent. | Fragmentation is checked with `Ip6FragCreates`; the remaining assertions use exact MTUs, PTB presence and delivery. |
| Fragmented SRv6 outer packets are not decapsulated by the unmodified baseline. | The test reports this as `SKIP`, not `PASS`; the baseline behaviour is preserved. |

## Supplementary independent review (Condition A/B split)

The supplementary review examined the actual H8-IV candidate diffs and
required the submission to be restructured around Condition A.

| Finding | Resolution |
|---|---|
| Preserve sole human authorship; no Agent co-author; use the current `Assisted-by` disclosure and leave DCO certification to the owner. | The A-only commits are authored by Vadim Petrov.  Both carry `Assisted-by: Reasonix (deepseek-flash) <reasonix@deepseek.invalid>` and no `Signed-off-by`.  No Agent co-author or fabricated attribution was added. |
| Prioritize Condition A as an independently reviewable correction with its own regression test. | The submission candidate is now the two-patch A-only series `637d69b1e` + `4935c1921`.  The standalone test passes 40/0 on A-only and fails 17 cases on the unmodified baseline. |
| Condition B has a substantive design ambiguity: identical inner addresses, first SID and tunnel source across two VRFs cannot uniquely identify the originating routing context. | Condition B is **not submitted**.  The experimental H8-V rework evaluates all candidates and drops an error when two states match, but the fundamental identity problem remains when all quoted fields are identical.  The experimental analysis is preserved in `experimental-condition-b.md`. |
| Tunnel-source validation occurs after candidate selection; evaluate incorrect early selection and rejection of otherwise valid errors. | In the experimental B code source matching is inside the candidate loop, but the encapsulation-length check still happens after selection.  A valid candidate can therefore be discarded as "ambiguous" because an invalid candidate matched first.  This remains an open Condition B issue and is one reason B is not submitted. |
| Matching the first SID and basic SRH fields is insufficient; investigate complete encapsulation identity and safe handling of ambiguous errors. | The experimental B code matches the full on-wire SRH, the outer source, the receiving L3 domain and the inner route's FIB table.  When two states are identical in all of those fields, the error is dropped, which is safe but not a complete association.  Condition B remains parked until a more defensible identity is implemented. |
| Review the effect of intercepting generic IPv6-in-IPv6 ICMPv6 notification, including conventional `ip6tnl` and reduced encapsulation without SRH. | This remains open for Condition B.  The experimental hook still calls `seg6_lwt_err()` for every IPv6-in-IPv6 PTB before `ip6ip6_err()`; malformed or unmatched errors fall through, but the all-table scan runs for unrelated errors and a no-SRH state can match a conventional tunnel quote.  Narrowing the hook and testing no-SRH/`ip6tnl` are required before B can be submitted. |
| The existing VRF selftest places both interfaces in one VRF; add separate inner/outer contexts, multiple overlapping VRFs and different insertion orders. | The new A-only test adds same-VRF, separate inner/outer VRF and outer-main cases; all pass on A-only.  The experimental B test still uses the older topology and lacks multiple overlapping VRFs, insertion-order changes and route withdrawal/replacement; those remain open for B. |
| Improve selftest hygiene: secure temporary files, standard namespace helpers, checked setup, reliable capture synchronization and precise PTB assertions. | The A-only test sources `lib.sh`, checks setup in a `set -e`/`ERR` subshell, uses `mktemp -d`, waits for tcpdump startup and for the PTB to be written, and asserts the exact advertised MTU in the captured packet.  The experimental B test retains the older hygiene and is not part of the submission. |

**Disposition:** Condition A is the submission candidate and is ready for
the owner's review.  Condition B is experimental, is not submitted, and
the findings above remain open for any future B series.
