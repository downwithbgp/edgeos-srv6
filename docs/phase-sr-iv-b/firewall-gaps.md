# SR-IV-B active-forwarding firewall gaps

Status: **PASS.** The previously omitted SRH-less locator DROP, real fragment handling and
unauthorized-SID invocation tests were executed with discriminating positive controls and
counter-backed assertions in the disposable x86-64 4.14.54 netfilter guest. The restricted
PREROUTING model is effective for the tested properties; the specific-SID allow does not
distinguish SRH presence, and the global PREROUTING policy is not natively expressible or
persistent through the stock EdgeOS CLI.

## Environment and harness

| Item | Identity |
|---|---|
| Guest kernel | `Linux (none) 4.14.54 #1 SMP Mon Nov 30 20:18:08 UTC 2026 x86_64 GNU/Linux` |
| Frozen candidate | `srv6_core.ko` SHA-256 `163523ef102073d2d9b5ad70abb48b39f7fae8affd37b5f930563cf37664cbe1` |
| Test initramfs | `f345fb5c6853d03a3ebab2d5e5959fca9033645a33f2858b358143de1f12caa5` |
| Result | 29 PASS / 0 FAIL / 1 SKIP; `SRIII_TEST_RC=0` |

Harness: [`scripts/sr-iv-b/run-firewall-gaps.sh`](../../scripts/sr-iv-b/run-firewall-gaps.sh),
[`test/sr-iv-b/firewall-gaps.sh`](../../test/sr-iv-b/firewall-gaps.sh),
[`test/sr-iv-b/firewall-gaps-init`](../../test/sr-iv-b/firewall-gaps-init). The existing
netfilter initramfs builder gained an optional `/init` override and the `firewall_gaps`
profile. The guest is the same five-node legacy topology plus an untrusted namespace on
`r2u`; `ip6tables` mangle counters, `srv6sniff` ingress captures and receiver timeouts are
the assertions.

## Results

### SRH-less locator DROP

Policy: allow the authorized SID `2001:db8:ffff::10`, then DROP the locator
`2001:db8:ffff::/48` in mangle PREROUTING.

| Test | Result | Counter evidence |
|---|---|---|
| Authorized SID with SRH delivered | PASS | allow 1; locator DROP 0 |
| SRH-less packet to unallowed locator SID `...::99` dropped | PASS | locator DROP 1; ingress capture on `r2l` |
| SRH-bearing unauthorized locator SID `...::99` dropped | PASS | locator DROP 1; ingress capture on `r2l` |
| SRH-less packet to the authorized SID accepted by the specific allow | PASS (finding) | allow 1 |
| `-m rt ! --rt-type 4` on an SRH-less packet | SKIP | rule counter 0; SRH-presence negation remains inexpressible |
| SRH-bearing control survives the rt rule | PASS | delivered |

The destination-locator DROP is effective and counted. The specific SID allow is evaluated
before it and does not distinguish SRH presence: an SRH-less packet to the authorized SID is
accepted by the allow and processed by End.DT6. The stock `rt` matcher still does not match
SRH-less traffic, so SRH-presence negation cannot be expressed with it. The restricted
model therefore relies on the specific-SID allowlist plus the ingress-interface restriction,
not on SRH-presence matching.

### Fragmented encapsulated datagram

The test sends a real 1800-byte UDP datagram through the SRv6 ingress route with the
sender's socket MTU capped at 1280 bytes. The sender fragments the datagram before the SRv6
encap; the ingress router encapsulates both fragments, so both outer packets carry the SRH
and the policy sees two packets. This exercises fragmented encapsulated traffic at the
PREROUTING policy.

A true outer non-first-fragment variant (removing the 1280 cap so the outer packet itself
fragments) was also attempted: the datagram was not delivered even without policy, and the
policy saw one packet. That limitation is preserved in
[`firewall-gaps-outer-frag.log`](../../manifests/sr-iv-b/evidence/firewall-gaps-outer-frag.log);
the committed test does not claim outer non-first-fragment coverage.

| Test | Result | Counter evidence |
|---|---|---|
| Fragmented datagram delivered without policy | PASS | receiver `RECEIVED 1800` |
| Fragmented authorized SID delivered with specific allow + locator DROP | PASS | allow 2; locator DROP 0 |
| Both sender fragments matched the allow | PASS | allow 2 |
| Fragmented unallowed SID dropped | PASS | DROP 2; receiver timeout |
| Both sender fragments matched the DROP | PASS | DROP 2 |

This closes the prior "fragmented encapsulated traffic" gap for the sender-fragmented
case: both sender fragments reach the PREROUTING policy, the authorized fragments are
delivered, and the unallowed fragments are dropped. The outer non-first-fragment case
remains a limitation, as recorded above.

### Unauthorized SID invocation

Policy: allow the authorized SID only from the trusted `r2l` interface; DROP the locator
from the untrusted `r2u` interface; DROP the rest of the locator; DROP the outside locator
`2001:db8:eeee::/48`.

| Test | Result | Counter evidence |
|---|---|---|
| Trusted authorized SID delivered | PASS | trusted allow 1 |
| Untrusted authorized SID dropped | PASS | untrusted DROP 1; ingress capture on `r2u` |
| Trusted unauthorized locator SID `...::99` dropped | PASS | locator DROP 1; ingress capture on `r2l` |
| Untrusted unauthorized locator SID dropped | PASS | untrusted DROP 1 |
| Trusted outside-locator SID `2001:db8:eeee::1` dropped | PASS | outside DROP 1 |
| Inner permitted destination traversed FORWARD | PASS | inner FORWARD counter 1 |

`/proc/net/snmp6` on `r2` before and after the dropped cases shows
`Ip6InHdrErrors=0`, `Ip6InNoRoutes=0`, `Ip6InAddrErrors=0`, `Ip6InDiscards=0`,
`Ip6ReasmFails=0` and `Ip6FragFails=0`. The frames are captured on the ingress interface,
the targeted rule counters increment, and the receiver times out: these are policy drops,
not pre-hook or kernel-route drops. The trusted positive control is delivered and counted.

## EdgeOS expressibility and persistence

The vendor EdgeOS 3.0.1 firewall engine (`vyatta-cfg` `src/ubnt/fw/fw.cpp`) owns the mangle
`PREROUTING` chain for its internal feature hooks (`UBNT_PREROUTING_HOOK`,
`VYATTA_CT_PREROUTING_HOOK` for netflow/NAT/wlb/webproxy), while the user-facing
`firewall ipv6-name` trees are installed into the interface-scoped IPv6 chains
(`INPUT`/`FORWARD`/`LOCAL`). There is no stock `firewall ... prerouting` config node for a
user rule.

- The native, persistent way to express the destination-locator DROP and ingress-interface
  restriction is an interface-scoped `firewall ipv6-name` rule set attached with
  `interfaces ... firewall { in | local | out } ipv6-name`. That enforces at the interface
  hook, not at the global mangle PREROUTING hook exercised here.
- The tested global PREROUTING rule is not natively expressible or persistent through
  `set`/`commit`; it would require a custom commit hook (`/config/scripts/commit/post-hooks.d/`)
  or an extension package, and it would share the chain the vendor engine manages.
- The production baseline already uses multiple IPv6 named chains. No production rule was
  added, removed or committed; no router state was changed.

The exact limitation is therefore: **the restricted model works at the PREROUTING hook, but
the stock EdgeOS configuration language cannot express or persist that hook; only the
interface-scoped named-rule model is native.**

## Position

- The restricted model's tested properties (destination-locator DROP, ingress-interface
  restriction, specific-SID allow, inner FORWARD policy) are effective and counter-verified.
- SRH-presence negation remains inexpressible with the stock `rt` matcher; an SRH-less packet
  to the authorized SID is accepted by the specific allow. If that property is required, a
  different mechanism is needed.
- The known HBH extension-header subgates from the prior raw run are unchanged and were not
  re-run here; this record covers the previously omitted gap tests only.
- Active-forwarding eligibility is separate from H2 insertion eligibility. The H2 runbook
  remains insertion-only with no routes or SRv6 traffic, no production security waiver is
  granted, and the stock-core validator residual remains unwaived.

Evidence: [`manifests/sr-iv-b/evidence/firewall-gaps.log`](../../manifests/sr-iv-b/evidence/firewall-gaps.log).
