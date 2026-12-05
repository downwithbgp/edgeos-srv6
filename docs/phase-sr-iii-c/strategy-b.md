# SR-III-C Strategy B comparative assessment

## Off-device reference used

The stock-integrated reference is the **modern 6.8 host native SRv6** dataplane
already exercised in G5/G10 as the modern side of the connected topology. It is
an upstream design where SRv6 lives in the IPv6 module itself, not a separately
loaded extension. No vendor `ipv6.ko` was rebuilt or substituted; that remains
outside this phase's authorization.

## What the reference demonstrates

The integrated reference performed modern-side encapsulation and End.DT6/End.X termination and delivered UDP/TCP; route withdrawal/recovery, PMTUD and ICMPv6 errors were exercised on the Malta/legacy SID with the modern host as peer (G5, G10). The forwarding semantics are equivalent to the
Strategy A module on the tested paths.

It does **not** correct the stock-core residual:

- The outer SRv6 packet is visible in mangle PREROUTING and not in outer
  INPUT/FORWARD; the restricted model still relies on PREROUTING,
  ingress-interface and inner-FORWARD policy (G8).
- The stock `rt` matcher cannot express SRH-presence negation; SRH-less
  End.DT6 is accepted (G8). Integration alone does not add an SRH-aware
  firewall property.
- The Hop-by-Hop-before-SRH forms are dropped by the legacy forwarding stack
  before the SID (G8); integration does not change that legacy stack behavior.

A real Strategy B fix for the residual would need the netfilter hook/match
series described in `docs/phase-sr-iii/strategy-b-feasibility.md` (the
`NF_HOOK`/continuation integration in the core path), not merely enabling
`CONFIG_IPV6_SEG6_LWTUNNEL` in the existing tree. That change was not
implemented.

## Compatibility and A/B comparison

| Property | Strategy A (standalone module) | Strategy B (integrated core) |
|---|---|---|
| Stock vendor `ipv6.ko` | unchanged | replaced/rebuilt |
| Dataplane evidence | G5/G6/G10 PASS | modern 6.8 reference PASS on the same paths |
| Vendor module/consumer compatibility | preserved by construction | **NOT TESTED**; requires vendor rebuild, ABI and consumer validation |
| Netfilter residual | PREROUTING/interface/inner model; SRH-presence not expressible | unchanged by integration; core hook patch still required |
| Recovery on the sole ER-X | unload the extension, stock IPv6 intact | restore the vendor `ipv6.ko`/reboot path; larger blast radius |
| FRR integration | G9 BLOCKED independently | not assessed with the vendor control plane |
| Hardware risk | temporary module insertion only | kernel image/stock-module replacement |

The integrated reference is not a drop-in fallback, does not automatically
correct the residual, and has no demonstrated vendor-consumer compatibility.
Strategy B is therefore **not selected** for the single-device deployment
model. Strategy A remains preferable because it leaves the stock IPv6 module
and recovery path intact. Strategy B would only become preferable if a
demonstrated security or correctness requirement could not be met through
Strategy A; the G8 residual is a firewall-model constraint, not evidence that
Strategy A's dataplane is incorrect.

## Classification

Strategy B: **NOT SELECTED**. Integrated dataplane reference: **PASS on the
tested paths**. Vendor rebuild/compatibility: **NOT TESTED**. Core netfilter
fix: **NOT IMPLEMENTED**.
