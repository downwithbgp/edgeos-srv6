# SR-III security threat model and stock-core residual

## 1. Scope

This assessment covers the Strategy-A standalone module and the vendor Linux
4.14.54-UBNT `ipv6.ko` it depends on. It is an off-device analysis, not a production
security approval.

## 2. Assets and trust boundaries

| Asset | Boundary | Relevant exposure |
|---|---|---|
| Kernel memory/integrity | Kernel vs. user/net | malformed SRH, netlink attributes, packet parsing |
| SRv6 forwarding policy | Administrative domain | route installation, SID ownership, locator filtering |
| Service traffic | Tenant/service networks | table isolation, inner-packet policy |
| Module lifecycle | Kernel module loader | load/unload, rollback, namespace teardown |
| Firewall policy | Netfilter boundary | outer/transit/decap/inner traversal |

## 3. Adversaries

1. **External IPv6 sender**: can send arbitrary IPv6/SRH packets to the router but cannot
   install routes or load modules.
2. **Untrusted traffic inside the administrative domain**: can send SRv6 packets and may
   reach SIDs not intended for it.
3. **Local unprivileged process**: may have user/network namespaces and `CAP_NET_ADMIN`
   inside them, but not init-namespace capabilities.
4. **Compromised network-facing service**: can send and receive on one or more
   interfaces, possibly with local namespace privileges.
5. **Administrative user**: can install routes, load modules and change firewall policy.
6. **Namespace boundary**: a process in one netns must not reach another netns’s SID
   state or routing tables.
7. **Malformed control-plane input**: malformed rtnetlink/genetlink/SRH attributes.
8. **Malformed/unexpected SRv6 packets**: bad SRH length, segments-left, TLV, nexthop or
   inner packet.

## 4. Findings

### F1 — CVE-2026-72400 is not applicable to 4.14.54

Authoritative record: Linux CNA, CVE-2026-72400, published 2026-08-15, “seg6: validate
SRH length before reading fixed fields”, CVSS 3.1 7.8. The affected range begins at Linux
4.18; 4.14.54 is listed unaffected. The described trigger is the BPF SEG6 encap path
(`bpf_lwt_push_encap`, `bpf_lwt_seg6_action` END_B6/END_B6_ENCAP), which is not present in
the vendor 4.14.54 tree. The module’s local `srv6_validate_srh()` carries the
`a75d99f4` length check anyway. The stock `ipv6.ko` validator remains unchanged, but this
CVE is not a 4.14.54 exploit path.

### F2 — Stock `seg6_validate_srh()` remains a residual

The vendor `net/ipv6/seg6.c` validator still lacks the RFC 8754 reduced/non-reduced and
`first_segment`/`segments_left` checks and the early fixed-header length check. The
`setsockopt(IPV6_RTHDR)` path enforces `optlen >= sizeof(struct ipv6_opt_hdr)` (8 bytes,
the fixed SRH size) and the module shim is not used by that path. No runtime
out-of-bounds was reproduced on 4.14.54. This is a defense-in-depth residual and a
blocker for a production waiver, not evidence of a demonstrated remote exploit.

### F3 — `SEG6_ATTR_DST` genl length check is core-only

The SR-II ledger records `2d959c75c27f` as a stock-core `seg6.c` fix. The generic-netlink
`SEG6_ATTR_DST` path is in `ipv6.ko`; the module cannot patch it. Access requires the
genl command and appropriate capability, but an unpatched core remains a residual.

### F4 — Netfilter integration is absent

Linux 4.14.54 has no SRv6 netfilter hooks. The module adds none. A 4.14.54 netfilter
kernel was built (`d2c57da1…`) and a compatible module was built, but no traversal or
boundary-enforcement run was completed in this phase. Claims about outer/transit/decap/
inner filtering are therefore **BLOCKED**, not PASS.

### F5 — HMAC is disabled

`CONFIG_IPV6_SEG6_HMAC=n`; the HMAC OOB fix (`84a53580c5d2`) is not applicable to the
vendor build. The module does not validate HMAC. This is acceptable only because the
feature is not enabled, not because the security property is satisfied.

### F6 — Module lifecycle is test-strength limited

The registration-conflict, rollback, refcount and repeated-load tests pass under KASAN
and lockdep. Concurrency, namespace teardown under traffic, device removal and
deterministic allocation-failure injection are not completed. No warning was observed in
the tested subset; that is not a proof of concurrency safety.

## 5. Exposure introduced or increased by Strategy A

Strategy A does not change `ipv6.ko`; it adds the data-plane registration and action
handlers. Enabling it makes the SRv6 local/encap paths reachable for the first time, so
any defect in those module copies or in their interaction with the stock core becomes
reachable. The stock-core validator, netlink policy and netfilter gaps are pre-existing
vendor issues, not created by the module. The module cannot fix them.

## 6. Compensating controls (insufficient for production)

- Keep the module unloaded unless SRv6 is deliberately provisioned.
- Restrict `CAP_NET_ADMIN`/`CAP_NET_RAW`; do not delegate them inside untrusted
  namespaces on SRv6 routers.
- Filter at the administrative boundary using ordinary IPv6 prefix/next-header policy;
  this does not replace the missing SRv6 hooks.
- Separate service tables and namespaces; do not describe table isolation as VRF or
  multi-tenant security.
- Monitor dmesg/refcount/KASAN on any research deployment.

These controls reduce exposure but do not close the stock-core validator, missing
netfilter hooks or untested lifecycle paths. No production security waiver is granted.

## 7. Decision input

Strategy A remains defensible as a **research** candidate because the module boundary is
reversible and the tested forwarding path is real. It is not eligible for a
hardware-lab phase: netfilter, connected interop, MIPS runtime, FRR and concurrency are
unresolved, and the stock-core residual has no accepted waiver.
