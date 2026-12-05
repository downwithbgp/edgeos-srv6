# SR-III security backport and CVE ledger

This ledger extends `manifests/sr-ii/backports.csv`. “Carried” means present in the
module’s local copies (`src/sr6/`), not in the stock `ipv6.ko`.

## 1. CVE-2026-72400

| Field | Record |
|---|---|
| Authoritative reference | Linux CNA / CVE-2026-72400, published 2026-08-15; https://cveawg.mitre.org/api/cve/CVE-2026-72400 |
| Title | seg6: validate SRH length before reading fixed fields |
| Affected code | `net/ipv6/seg6.c: seg6_validate_srh()` |
| Upstream fix | `a75d99f46bf21b45965ce39c5cfb3b8bb5ffb1aa` and stable backports `715eb12e453d`, `7247d05c987c`, `071f1a38d7dd`, `804bb969f194`, `0fc7069d3923`, `8dba7a94a269`, `c9961336aa5f` |
| Affected versions | Linux 4.18 and later branches listed in the CVE; **4.14.54 is unaffected** |
| Applicability to vendor source | The BPF SEG6 encap trigger is absent from 4.14.54; the missing length guard still exists in the stock validator as defense-in-depth debt |
| Backport dependencies | None for the module shim; the local validator already performs the length check |
| Regression coverage | `test/sr-iii/tools/` malformed-input and functional suites; no BPF path on 4.14.54 |
| Remaining exposure | Stock `setsockopt(IPV6_RTHDR)`/core validator remains unpatched; not demonstrated exploitable in this tree |
| Strategy A | Cannot patch stock core; module shim only protects module copies |

## 2. Other relevant items

| Commit | Component | Issue | Applicability | Disposition | Regression | Residual |
|---|---|---|---|---|---|---|
| bb986a50421a | seg6_validate_srh | slab OOB / reduced SRH | applies to module copy | carried | functional | stock setsockopt path |
| 0cb7498f234e | seg6_validate_srh | RFC 8754 validation | applies | carried | functional | stock core |
| a75d99f46bf2 | seg6_validate_srh | length before fields | applies | carried | source inspection | stock core; CVE-2026-72400 not 4.14 |
| fbbc5bc2ab8c | seg6_local | segments_left / skip RH | applies | carried | End/DT6 | none known |
| 8ae3f4067ba4 | seg6_local | writable SRH/DA | applies | carried | forwarding | cloned-skb stress incomplete |
| 44930446dde4 | seg6_local | IPv4 control block | applies | carried | DX4 not tested | DX4 runtime |
| f967455fb2a5 | seg6_local | IP6CB after decap | applies | carried | DT6/DX6 | none observed |
| 7632fedb266d | seg6_local | exact nexthop length | applies | carried | malformed attrs | none observed |
| df8386d13ea2 | seg6_iptunnel | payload_len/checksum | applies | carried | UDP/TCP | PMTUD not tested |
| 5447f9708d9e | seg6_iptunnel | skb leak | applies | carried | code review | fault injection not run |
| c0b98ac1cc10 | seg6_iptunnel | BH dst_cache | applies | carried | stress smoke | lockdep run not concurrency |
| c3812651b522 | seg6_iptunnel | separate dst caches | applies | carried | forwarding | concurrency not run |
| 1b4e5ad5d6b9 | seg6_iptunnel | flowi6 zero init | applies | carried | build/runtime | none |
| ef489749aae5 | seg6_iptunnel | IP6CB clear + iif | applies | carried | IPv4 encap | DX4 not tested |
| 267762538705 | SRv6 L2 | IANA Ethernet 143 | applies | carried | build | End.DX2 not tested |
| 92191dd10730 | seg6_iptunnel | dst ref loop | applies | carried | route stress | kmemleak clean in debug |
| c64a0727f9b1 | seg6_iptunnel | dst ref loop input | applies | carried | input guard | concurrency not run |
| f9c52a6ba978 | seg6_iptunnel | NOREF dst | applies | carried | build | PREEMPT_RT not tested |
| 5838f10563d5 | seg6_local | inner IPv4 IHL | applies to DX4 | carried | installation only | DX4 forwarding not tested |
| 40475b63761a | seg6_iptunnel | 2-realloc | optional | deferred | none | performance |
| ae68d93354e5 | seg6_iptunnel | iif after IP6CB clear | applies | carried | build | IPv4 encap not tested |
| 300a0fd8afb1 | seg6_local | attribute bitmap hardening | not applicable | deferred | source inspection | parser extra-attr gap |
| 5559cea2d5aa | seg6.c | pernet/genl ordering | core-only | residual | source inspection | stock core |
| 160e9d275218 | seg6.c | unregister error path | core-only | residual | source inspection | stock core |
| 6e370a771d29 | seg6.c | unregister order | core-only | residual | source inspection | stock core |
| 3321687e3213 | seg6.c | missing seg6_local_exit | core-only | residual | source inspection | stock core |
| 2d959c75c27f | seg6.c | SEG6_ATTR_DST length | core-only | residual | source inspection | stock core |
| 84a53580c5d2 | seg6_hmac | HMAC OOB | conditional | not carried; HMAC off | source inspection | HMAC |
| 7a3f5b0de364 | SRv6 netfilter | hooks | core/feature | not backported | build only | G8 BLOCKED |
| 9a3bc8d16e0a | seg6_local | NF_HOOK params | not applicable without hooks | not carried | build only | G8 BLOCKED |
| 549484dd3e80 | SRv6 netfilter | continuations | not applicable without hooks | not carried | build only | G8 BLOCKED |
| 20a081b7984c | seg6_local | VRF End.DT6 | not in 4.14.54 | deferred | source inspection | requires Strategy C |
| 8b532109bf88 | seg6_local | End.DT46 | not in 4.14.54 | deferred | source inspection | requires Strategy C |
| 664d6f86868b | seg6_local | End.DT4 | not in 4.14.54 | deferred | source inspection | requires Strategy C |

## 3. Conclusion

The module copies carry the SR-II data-plane backports. The stock core and the netfilter
series remain unresolved. CVE-2026-72400 is not a 4.14.54 vulnerability, but it confirms
that the validator hardening is correct and that the stock core must be rebuilt if the
project ever requires a fully patched core.
