# SR-IV restricted-firewall gaps

Status: **NOT EXECUTED in SR-IV.** The required gap tests were not run against the frozen
candidate. No new firewall enforcement claim is made, and the stock-core residual remains
unwaived.

## Prior evidence (SR-III-C G8, restricted model)

- SRH-bearing and SRH-less End.DT6 delivery and Destination Options variants were delivered.
- Destination-locator prefix, ingress-interface and inner-FORWARD policy were effective.
- Outer INPUT/FORWARD did not observe the SRv6 packet; they are not the boundary.
- SRH-presence negation was **not expressible** with the stock `rt` matcher.
- Hop-by-Hop-before-SRH forms were dropped by the first forwarding router before the SID
  (`Ip6InHdrErrors=1`); this is native stack behaviour, not a firewall bypass.
- Raw injection result: 15 PASS / 4 FAIL / 1 SKIP; two recorded PASSes were vacuous or
  ineffective, leaving **13 effective behavioural passes**.
- SRH-less locator-prefix DROP was **NOT TESTED**; fragment and non-first-fragment coverage
  was **NOT TESTED**; HMAC was not used.

## Required tests not executed

| Test | Status |
|---|---|
| SRH-less locator-prefix DROP | **NOT EXECUTED** |
| First and non-first fragment handling | **NOT EXECUTED** |
| Fragmented encapsulated traffic | **NOT EXECUTED** |
| Unauthorized SID invocation from untrusted interfaces | **NOT EXECUTED** against the frozen candidate |
| Permitted and prohibited inner traffic | **NOT EXECUTED** against the frozen candidate |
| Unexpected extension-header combinations | **NOT EXECUTED** as a complete matrix |
| Counter-backed verification of actual enforcement | **NOT EXECUTED**; prior counters were not re-measured |
| Distinguish pre-hook drops from policy drops | **NOT EXECUTED** |
| Stock EdgeOS expression and persistence of locator-prefix and ingress-interface PREROUTING rules | **NOT EVALUATED** |

## EdgeOS expressibility

The production configuration contains multiple IPv6 named firewall chains and forwarding
policies (the public baseline records the categories without rules or addresses). SR-IV did
not evaluate whether the stock EdgeOS configuration language can express and persist:

- a destination locator-prefix DROP in PREROUTING;
- an ingress-interface restriction for locator traffic;
- both rules together with deterministic ordering and persistence across commit/reboot.

No production rule was added, removed or tested.

## Security position

- The restricted model remains the only qualified enforcement model.
- SRH-presence matching is not required if destination-locator and ingress-interface policy
  enforce the property, but that policy has not been executed or counter-verified in SR-IV.
- HMAC is out of scope for the constrained trusted-domain model; this is a scope limit, not
  a waiver.
- The stock-core validator residual remains **unwaived**.
- No general production-security readiness is claimed.

## Next steps

1. Extend the netfilter-raw harness with the six missing behavioural tests and
   counter-backed assertions.
2. Prove that each packet is denied by the tested policy, not dropped before the hook.
3. Evaluate whether stock EdgeOS can express and persist the locator-prefix and
   ingress-interface rules; if it cannot, record the exact limitation.
4. Re-run against the frozen candidate and update this record; only then can G8 be
   re-evaluated.
