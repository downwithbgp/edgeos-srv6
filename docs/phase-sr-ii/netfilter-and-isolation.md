# SR-II netfilter, routing-table and namespace isolation

Status: partial. No production security claim.

## 1. Routing-table isolation

Observed in the legacy guest:

- Table 100 has `2001:db8:2::/64 dev r1` and an End.DT6 SID
  `2001:db8:100::1/128`.
- Table 200 has `unreachable 2001:db8:2::/64` and an End.DT6 SID
  `2001:db8:200::1/128`.
- A packet sent through the table-200 SID timed out; it did not fall back to table 100.
- `ip -6 route show table 200` showed the unreachable route.

This is **table isolation**, not VRF isolation. The kernel has no VRF/L3-master support.
No multi-tenant VRF claim is made.

## 2. Namespace isolation

The legacy topology used separate network namespaces for source, router and receiver, but
did **not** test identical SIDs in two independent namespaces, namespace teardown under
traffic, or cross-namespace leakage. Status: **NOT TESTED**.

## 3. Netfilter traversal

The 4.14.54 SRv6 data plane has no SRv6 netfilter hooks. The standalone module does not add
them. Therefore:

- Ordinary IPv6 netfilter may see outer IPv6 traffic at the usual IPv6 hooks, but the SRv6
  transformation path is not the modern hook-aware path.
- Decapsulated inner traffic is injected by `seg6_local` and is not covered by the modern
  SRv6 hook semantics added upstream in 2021.
- No runtime ip6tables/nftables test was executed in the QEMU guest. Status: **BLOCKED**
  (no firewall userspace fixture built).
- No SID-locator boundary filtering test was executed. Status: **NOT TESTED**.

## 4. Consequence

A deployment must not assume that ordinary IPv6 firewall rules protect every SRv6
encapsulation/decapsulation path. The next phase must either:

1. backport and review the SRv6 netfilter hooks, or
2. establish and test compensating controls that do not rely on those hooks.

Until then, G8 is blocked and no production security readiness is claimed.
