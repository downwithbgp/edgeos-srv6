# SR-II security and correctness backport ledger

Status: isolated module qualification. This ledger records what was carried, what was
deliberately not carried, and the residual risk. It is not a claim that the stock core or
the module is fully patched.

Legend: **Carried** = implemented in `src/sr6/`; **N/A** = not applicable to the 4.14.54
baseline; **Conditional** = only if HMAC/VRF/BPF is enabled; **Residual** = cannot be
fixed by Strategy A; **Deferred** = not implemented in SR-II.

| Upstream commit | Component | Issue | Disposition | Regression evidence |
|---|---|---|---|---|
| `bb986a50421a` | `seg6_validate_srh` | slab OOB; reduced SRH accepted in netlink/setsockopt paths | **Carried** in the module's `srv6_validate_srh` with `reduced` argument; netlink callers pass false, data-plane true. Stock core remaining path is **Residual**. | Validator unit tests + malformed-attribute tests; see runtime report |
| `0cb7498f234e` | `seg6_validate_srh` | RFC 8754 S09/S10/S11 validation | **Carried** in module validator; stock core **Residual** | Same |
| `a75d99f46bf2` | `seg6_validate_srh` | length before fixed fields | **Carried** (`len < sizeof(*srh)`) | Compile + runtime malformed input |
| `fbbc5bc2ab8c` | `seg6_local` | exhausted `segments_left` / skip RH | **Carried** (`IP6_FH_F_SKIP_RH`, flags-aware `get_srh`) | End.DT6 forwarding + build |
| `1b4e5ad5d6b9` | `seg6_iptunnel` | stack `flowi6` not initialized before `ip6_route_output` | **Carried** (`memset(&fl6, 0, ...)`) | Build + runtime forwarding |
| `3ee593adbbb4` | `seg6_iptunnel` | `rol32()` result discarded | **N/A**: the 4.14.54 baseline has no `seg6_make_flowlabel()` / `b5facfdba14c`; the feature is absent, so there is no call to fix | Source inspection |
| `ef489749aae5` | `seg6_iptunnel` | stale IP6CB on IPv4-to-IPv6 SRH encap | **Carried** (`memset(IP6CB)`, preserve `skb_iif`) with the `ae68d93354e5` iif restoration | Build; no IPv4-encap fixture |
| `267762538705` | `seg6` L2 | L2 SRH used IPv6-NoNxt instead of IANA Ethernet 143 | **Carried** (local `IPPROTO_ETHERNET 143` define; L2 encap/decap) | Build; End.DX2 runtime not tested |
| `8ae3f4067ba4` | `seg6_local` | writable cloned skb before SRH/DA write | **Carried** (`skb_ensure_writable`, re-find SRH) | Runtime forwarding + review |
| `44930446dde4` | `seg6_local` | stale IPv4 control block on IPIP decap | **Carried** (`memset(IPCB)`, preserve iif) | Code review; build |
| `f967455fb2a5` | `seg6_local` | stale IP6CB after IPv6 decap | **Carried** (`memset(IP6CB)`, iif/nhoff/L3SLAVE) | Code review; build |
| `7632fedb266d` | `seg6_local` | short nexthop attributes read uninitialized memory | **Carried** (exact `nla_len` checks) | Code review; build |
| `df8386d13ea2` | `seg6_iptunnel` | payload length set after checksum | **Carried** (payload_len before `skb_postpush_rcsum`) | SRH capture + runtime |
| `5447f9708d9e` | `seg6_iptunnel` | skb leak on `skb_cow_head` failure | **Carried** (drop label frees skb) | Code review; build |
| `c0b98ac1cc10` | `seg6_iptunnel` | dst_cache used without BH disabled | **Carried** (`local_bh_disable/enable`) | Runtime stress loop |
| `c3812651b522` | `seg6_iptunnel` | shared input/output dst_cache | **Carried** (`cache_input`, `cache_output`, two init/destroy paths) | Runtime forwarding + route stress |
| `92191dd10730` / `c64a0727f9b1` | `seg6_iptunnel` | dst ref loop / leak into own cache | **Carried** for input and output loop guards (`lwtst != dst->lwtstate`, output `orig_dst->lwtstate != dst->lwtstate`) | Runtime route replacement; refcount unload test |
| `f9c52a6ba978` | `seg6_iptunnel` | NOREF dst cached on input | **Carried** (`skb_dst_force` before cache/use) | Code review; build |
| `5838f10563d5` | `seg6_local` | inner IPv4 IHL/transport header | **Carried** for End.DX4 (`ip_hdrlen`, pull, transport header); End.DT4 is not implemented in 4.14.54 | Code review; installation-only End.DX4 |
| `40475b63761a` | `seg6_iptunnel` | 2-realloc mitigation | **Deferred** (performance, not a security blocker) | None |
| `ae68d93354e5` | `seg6_iptunnel` | lost `iif` after `memset(IP6CB)` | **Carried** together with `ef489749aae5`: the module adds the IP6CB clear and restores `IP6CB->iif = skb->skb_iif` immediately afterwards | Build; no IPv4-encap fixture |
| `300a0fd8afb1` | `seg6_local` | behavior bitmap hardening | **Deferred/optional**: `SEG6_LOCAL_MAX=7`, no bitmap overflow on this target. The separate 4.14.54 parser gap (extra attributes ignored) remains and is documented. | Source inspection |
| `5559cea2d5aa`, `160e9d275218`, `6e370a771d29`, `3321687e3213` | `seg6.c` core | init/exit/unregister ordering; missing `seg6_local_exit` | **Residual** for Strategy A; stock core unchanged. Strategy B would carry this set. | Source inspection |
| `2d959c75c27f` | `seg6.c` core | short `SEG6_ATTR_DST` OOB read | **Residual** for Strategy A; stock genl path unchanged | Source inspection |
| `84a53580c5d2` and HMAC series | `seg6_hmac` | HMAC OOB, constant-time compare, algorithm ID, key handling | **Conditional**: HMAC off; stock `SEG6_CMD_SETHMAC` is `-ENOTSUPP`, so Strategy A cannot install keys | Source inspection |
| `7a3f5b0de364`, `9a3bc8d16e0a`, `549484dd3e80` | SRv6 netfilter | hooks and NF_HOOK correctness | **Deferred**: no hooks in 4.14.54; not backported in SR-II | Netfilter report |
| `20a081b7984c`, `8b532109bf88`, `664d6f86868b` | VRF/DT4/DT46 | VRF-aware endpoints | **N/A/Deferred**: no VRF or End.DT4/DT46 in 4.14.54; requires Strategy C | FRR report |

## Compatibility shim review

### `srv6_validate_srh()`

Adapted from the 4.14.54 `seg6_validate_srh()` body with the `bb986a`/`0cb` logic and the
`a75d99` length guard. The signature is `bool srv6_validate_srh(struct ipv6_sr_hdr *,
int, bool reduced)`. The module calls it with `reduced=true` for data-plane SRH and
`false` for netlink build-state. It is module-local and not exported.

### `srv6_route_input()`

A direct copy of the 4.14.54 `ip6_route_input()` body. The 4.14.54 multipath hash helper
has no policy selection or `>> 1`; the shim copies that exact behavior and must not import
newer semantics. It uses the exported `ip6_route_input_lookup`, `flow_hash_from_keys` and
`__get_hash_from_flowi6`. No symbol-address lookup is used.

## Residual risk summary

- Stock `seg6.c` core remains the 4.14.54 baseline under Strategy A. The
  `setsockopt(IPV6_RTHDR)` validator path is reachable without `CAP_NET_RAW`; this is a
  pre-existing stock risk, not introduced by the module, but it is not fixed by it.
- The module introduces no netfilter hooks. Firewall enforcement of SRv6 outer/inner
  traffic is therefore not established.
- HMAC, VRF, End.DT4/DT46, uSID/flavours and EVPN are out of scope for this phase.
- The module was not run on MIPS or on the ER-X; x86 runtime results are not a MIPS
  qualification.
