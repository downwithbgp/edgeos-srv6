# SR-III netfilter and boundary report

Status: **BLOCKED**. A netfilter-capable kernel and compatible module were built, but no
runtime traversal or firewall-enforcement suite was executed. No PASS is claimed.

## 1. Build evidence

A third legacy x86-64 Linux 4.14.54 kernel was built from
`manifests/sr-iii/kernel-config-nf.fragment` with IPv6 netfilter, ip6tables/xtables,
nftables, VXLAN, bridge and e1000 built in.

| Artifact | SHA-256 |
|---|---|
| `bzImage` | `d2c57da1656998e4f7b73946b3020d3997533f12957a7504301104b0d4f76a55` |
| `srv6_core.ko` | `163523ef102073d2d9b5ad70abb48b39f7fae8affd37b5f930563cf37664cbe1` |
| `seg6_conflict.ko` | `f8fa79b512b0bc01a22fdbf59526ef3c95a728095cb22d957c9cfdc0f604c251` |
| build log | `manifests/sr-iii/evidence/kernel-nf-build.log` |

## 2. Source position

Linux 4.14.54 has no SRv6 netfilter hooks. The module adds none: it calls
`ip6_route_input_lookup()`/`dst_input()` and the ordinary IPv6 hooks apply to whatever
path the resulting destination selects, but no SRv6-specific hook integration exists.
The upstream SRv6 hook series (`7a3f5b0de364` and follow-ups) was not backported.

Therefore the project cannot claim that locator-prefix filtering, unauthorized SID
invocation, inner-packet policy or fail-closed behavior is enforced. Those are exactly
the properties G8 requires, and they must be measured with counters rather than inferred
from the routing topology.

## 3. What remains

1. Install the netfilter kernel and module in a disposable guest.
2. Add ip6tables and nftables rules with counters at INPUT/FORWARD/OUTPUT for ordinary
   IPv6, SRv6 encap output, transit, local SID processing, decap and inner forwarding.
3. Send the multi-segment fixture and record actual counter deltas.
4. Test locator-prefix allow/deny, unauthorized SID invocation, inner-packet filtering
   and fail-closed policy.
5. Test the post-4.14 SRv6 netfilter corrective history, not just the initial feature.

Until that evidence exists, G8 remains BLOCKED and the unsupported deployment model is
“any deployment that relies on SRv6-aware boundary filtering.”
