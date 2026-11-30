# SRv6 security and standards gap — 4.14.54-UBNT baseline

Status: Phase SR-I research record. Off-device source analysis only.

Evidence classes: **Observed**, **Derived**, **Inferred**, **Unknown**.

## 1. Baseline

The vendor SRv6 implementation is byte-identical to upstream Linux v4.14.54
(2018-07-08) for `seg6.c`, `seg6_iptunnel.c`, `seg6_local.c` and `seg6_hmac.c` (see
`vendor-source-provenance.md` §2). Linux 4.14 reached end-of-life in January 2024, and the
target firmware was built from this 2018 code. **Derived:** every SRv6 fix merged after
2018-07-08 is absent unless Ubiquiti backported it; no such backport is present in the
GPL source.

This report separates three questions:

1. Which fixes apply to the 4.14.54 source?
2. Which are reachable on the **stock** target (SRv6 data plane disabled)?
3. Which can be carried by **Strategy A** (module copies) versus **Strategy B** (rebuilt
   `ipv6.ko`)?

## 2. Reachability model

| Scenario | SRv6 core (`seg6.c`) | SRv6 data plane | HMAC | VRF | BPF syscall |
|---|---|---|---|---|---|
| Stock | present | **disabled** | off | no | off |
| Strategy A | stock, untouched | module (patched copies) | off | no | off |
| Strategy B | rebuilt `ipv6.ko` (can patch) | rebuilt into `ipv6.ko` (can patch) | off by default; can enable | no | off |
| Strategy C | new kernel | new kernel | configurable | possible | configurable |

A fix is **reachable** only if the affected path is compiled in and can be driven by a
user or packet. A fix that only affects disabled code is not a current exploit path, but
it becomes one as soon as the corresponding feature is enabled.

## 3. Security and correctness fix inventory

The full machine-readable inventory is `manifests/srv6-fix-inventory.csv`. The important
fixes are grouped below.

### 3.1 Data-plane fixes that must be carried by Strategy A

These affect code that Strategy A compiles into its module. They are absent from the
4.14.54 baseline and must be backported or consciously accepted.

| Commit | Issue | Baseline applicability | Notes |
|---|---|---|---|
| `bb986a50421a` | `seg6_validate_srh()` slab out-of-bounds; reduced SRH accepted where it must not be | Applies | Core fix; see §3.2. Strategy A can patch only its data-plane copy, not the stock setsockopt path |
| `0cb7498f234e` | SRH processing did not follow RFC 8754 S09/S10/S11 | Applies | Core fix; see §3.2. Strategy A can patch only its data-plane copy, not the stock setsockopt path |
| `fbbc5bc2ab8c` | Routing header with `segments_left == 0` was not skipped for non-decap actions | Applies | Prevents packet drop / incorrect action chaining |
| `300a0fd8afb1` | Attribute bitmap hardening / future-proofing; `SEG6_LOCAL_MAX=7`, so the signed-shift overflow is not reachable on this target | Optional | The related 4.14.54 parser gap is that `parse_nla_action()` validates only required attributes and silently ignores extras (e.g. FRR End.X OIF); that is separate from this commit |
| `ae68d93354e5` | `IP6CB(skb)->iif` lost on IPv4-to-IPv6 SRH encapsulation | Applies | CVE-2021-47515; NULL deref in receive accounting |
| `df8386d13ea2` | Wrong skb checksum evaluation in SRH encapsulation/insertion | Applies | Correctness and checksum offload |
| `7632fedb266d` | Nexthop attribute length accepted shorter-than-expected values | Applies | CVE-2025-38310; uninitialized memory read |
| `5447f9708d9e` | `skb_cow_head()` failure in `seg6_input()` leaked the skb | Applies | CVE-2024-39490; the 4.14.54 code returns without `kfree_skb()` |
| `c0b98ac1cc10` | Per-CPU `dst_cache` accessed with preemption disabled but not BH-disabled | Applies | 4.14.54 uses `preempt_disable()`; adapt to `local_bh_disable()` |
| `a75d99f46bf2` | `seg6_validate_srh()` read fixed fields before checking the length covered them | Applies to data plane | The setsockopt path forces `optlen` to a multiple of 8 and at least 8 bytes, which covers the fixed SRH; the 4.14.54 copy is reachable from data-plane build-state and BPF (BPF off) |
| `8ae3f4067ba4` | `advance_nextseg()` wrote SRH/DA without ensuring writable data | Applies | CVE-2026-98802; cloned-skb data corruption |
| `f967455fb2a5` | Stale `IP6CB` after IPv6 decapsulation | Applies | CVE-2026-80976; stale `nhoff` can read past skb head |
| `44930446dde4` | IPv4 control block not cleared on IPIP decapsulation | Applies | CVE-2026-80840; End.DX4 path |
| `5838f10563d5` | Inner IPv4 transport header wrong with IP options | Applies to End.DX4 | CVE-2026-…; End.DT4 is not implemented in 4.14.54 |
| `c3812651b522` | One dst_cache shared by input and output paths | Applies structurally | The 4.14.54 `struct seg6_lwt` has a single `dst_cache`; separate caches are the modern fix |
| `92191dd10730`, `c71a192976de`, `c64a0727f9b1` | dst ref loops/refleaks in lwtunnels | Needs case analysis | 4.14.54 caches post-transform dsts; whether the loop is reachable needs a test |
| `f9c52a6ba978` | NOREF dst use in seg6 lwtunnel | Needs case analysis | Later refactoring changed dst ownership; 4.14.54 semantics differ |
| `40475b63761a` | Two-realloc mitigation | Performance/robustness | Optional for the first qualification |

**Strategy A action:** carry the first group in the module's copies. This is feasible
because `seg6_iptunnel.c` and `seg6_local.c` are self-contained GPL source files; the
module can diverge from the vendor `ipv6.ko`. The 2026 fixes must be adapted to 4.14
APIs (for example `skb_ensure_writable()` exists, but newer helpers such as
`skb_dst_dev()` do not).

### 3.2 Core-only fixes that Strategy A cannot carry

These live in `seg6.c`, which remains in the stock `ipv6.ko` under Strategy A. They can
only be fixed by Strategy B/C.

| Commit | Issue | Stock reachability | Strategy A status |
|---|---|---|---|
| `bb986a50421a` | `seg6_validate_srh()` slab out-of-bounds; reduced SRH accepted where it must not be | **Reachable via `setsockopt(IPV6_RTHDR)`**; no `CAP_NET_RAW` check on this option | **Residual for stock core**; A can patch only its data-plane copy, not the setsockopt path |
| `0cb7498f234e` | SRH validation did not follow RFC 8754 S09/S10/S11 | **Reachable via `setsockopt(IPV6_RTHDR)`** (same path) | **Residual for stock core**; A can patch only its data-plane copy |
| `5559cea2d5aa` | Per-netns ops registered after the genl family; possible UAF/null-ptr during init | Low (race at `ipv6.ko` load; `CAP_NET_ADMIN` for genl) | **Residual**; cannot patch |
| `160e9d275218` | Invalid unregister error path when `SEG6_LWTUNNEL` is off | Only on `seg6_hmac_init()` failure; HMAC off, so unreachable in stock | Residual, unreachable |
| `6e370a771d29` | Unregister order not updated after `5559cea2` | Depends on `5559cea2`; only if that fix is backported | Not applicable to stock; B must include the set |
| `3321687e3213` | `seg6_exit()` does not call `seg6_local_exit()` | Only if `IPV6_SEG6_LWTUNNEL=y` (not stock); Strategy B must fix | Not applicable to A |
| `2d959c75c27f` | `SEG6_ATTR_DST` accepted short attributes; 16-byte OOB read/leak via `SET_TUNSRC`/`GET_TUNSRC` | **Reachable**: genl family is present; requires `CAP_NET_ADMIN` | **Residual**; cannot patch |
| `a75d99f46bf2` | SRH length check before fixed-field reads | Setsockopt forces `optlen >= 8`, covering the fixed SRH; data-plane/BPF only | A carries its own copy; core copy not reachable through this path |
| `84a53580c5d2` | HMAC secret length OOB read | HMAC off; not reachable | Conditional; B if HMAC enabled |
| `f04ed7d277e8` | Unchecked `rhashtable_init()` | HMAC off; not reachable | Conditional |
| `23b08260481c` | `seg6_pernet_data` free order | **Already correct in 4.14.54** (`tun_src` freed before `sdata`); the regression came later | Not applicable |
| `5559cea2` + `160e9d` + `6e370a` + `3321687` | 2024 init/exit set | See above | Strategy B should take the whole set |

**Derived:** Strategy A cannot claim a fully patched SRv6 core. The most serious residual
is the stock `seg6_validate_srh()` path reachable through `setsockopt(IPV6_RTHDR)`
(`bb986a`, `0cb7498`); the option is not gated by `CAP_NET_RAW` in 4.14.54. The
`SEG6_ATTR_DST` issue (`2d959c75c27f`) is a second residual, reachable by a local
`CAP_NET_ADMIN` user through the genl family. The target's EdgeOS administrative model
already grants network configuration privileges to the operator, but the setsockopt path
does not require those privileges. This is a strong argument for Strategy B if the threat
model includes local unprivileged users, and it must be recorded as an accepted risk if A
is selected.

### 3.3 Fixes that are not applicable to the 4.14.54 baseline

- **Netfilter-hook fixes** (`9a3bc8d16e0a`, `549484dd3e80`, the `NF_HOOK` parts of
  CVE-2024-40957): 4.14.54 has no SRv6 netfilter hooks at all. They become relevant only
  if the project backports `7a3f5b0de364` (netfilter hooks for the SRv6 data plane).
- **BPF endpoint fixes** (CVE-2024-46754, CVE-2026-139314/5/6): `CONFIG_BPF_SYSCALL` is
  off, so user eBPF cannot reach the End.BPF paths. They become relevant if BPF is
  enabled.
- **VRF-specific fixes** (CVE-2026-98306, `flowi_l3mdev`): no VRF in the target; only
  relevant after a kernel rebuild.
- **HMAC fixes** (`84a53580c5d2`, `095928e7d801`, `a458b2902115`, `84967deee9d9`,
  `f9cb4d296d81`, `fe6006568904`): HMAC is off; relevant only if Strategy B enables it.

## 4. RFC 8754 gap

RFC 8754 defines the Segment Routing Header and its processing. The 4.14.54 code predates
the final RFC text and the 2020 compliance fix.

| RFC 8754 requirement | 4.14.54 state | Gap |
|---|---|---|
| SRH validation (S09/S10/S11): type, length, segments-left/first-segment consistency, TLV bounds | Partial; reduced-SRH handling wrong | `0cb7498f234e`, `bb986a50421a` |
| Ignore a routing header with `segments_left == 0` for actions that do not decapsulate | Not implemented | `fbbc5bc2ab8c` |
| SRH length covers fixed fields before reading them | Not implemented | `a75d99f46bf2` |
| Reduced SRH only in data plane, not in netlink/setsockopt input | Not implemented | `bb986a50421a` |
| HMAC validation when configured | Disabled and old | `IPV6_SEG6_HMAC=n`; HMAC fixes absent |
| SRH processing at source/transit/endpoint | Partial; source encapsulation and endpoint actions exist, but no modern flavors | See RFC 8986 below |

**Derived:** the 4.14.54 implementation is **not RFC 8754-compliant** for the validation
and segments-left rules. It can interoperate with simple peers for basic encapsulation,
but malformed or multi-SRH packets can be mishandled.

## 5. RFC 8986 gap

RFC 8986 defines SRv6 network programming and endpoint behaviors. The 4.14.54
`seg6_local.c` action table contains exactly nine entries:

| Supported in 4.14.54 | Action |
|---|---|
| End | 1 |
| End.X | 2 |
| End.T | 3 |
| End.DX2 | 4 |
| End.DX6 | 5 |
| End.DX4 | 6 |
| End.DT6 (table-based, `SEG6_LOCAL_TABLE`) | 7 |
| End.B6 | 9 |
| End.B6.Encaps | 10 |

Missing from the table (some have UAPI enum values but no implementation):

- End.DX2V / End.DX2U / End.DX2M
- End.DX3
- End.DT4 (UAPI action 8 exists; no action descriptor)
- End.DT46
- End.B6.Insert / End.B6.Insert.Red
- End.B6.Encaps.Red
- End.BM
- End.S
- End.AS
- End.AM
- End.BPF
- Endpoint flavors: PSP, USP, USD, NEXT-C-SID
- uSID / NEXT-C-SID locator behavior
- VRF-aware table selection (`SEG6_LOCAL_VRFTABLE`)

**Derived:** the target supports a **legacy subset** of RFC 8986. It is enough for basic
End/End.X/End.T/End.DX6/End.DT6/End.B6.Encaps use cases, but not for modern VRF-based
SRv6, uSID, or the full behavior set.

## 6. Netfilter, HMAC and VRF

### 6.1 Netfilter

The 4.14.54 SRv6 data plane has no netfilter hooks. The 2021 series
`7a3f5b0de364` added hooks so SRv6 packets traverse the IPv6 netfilter path at the
expected points. Without it:

- Encapsulated/decapsulated SRv6 traffic is not seen by the modern SRv6 hook path.
- Firewall policy must rely on interface/address matching outside the SRv6 transformation,
  or the project must backport the hook series.
- The `End.DX4`/`End.DX6` `NF_HOOK` fixes (`9a3bc8d16e0a`) do not apply until the hooks
  exist.

This is both a feature gap and a security/operations gap. It is a first-class item for the
next phase, not a detail.

### 6.2 HMAC

`IPV6_SEG6_HMAC` is off. There is no SRH authentication. For this target, enabling HMAC
requires rebuilding `ipv6.ko` (Strategy B): the stock `seg6.c` compiles
`SEG6_CMD_SETHMAC` as `-ENOTSUPP` when `CONFIG_IPV6_SEG6_HMAC=n`, so an independent
module has no key-installation path without duplicating or replacing the generic-netlink
family. The 4.14.54 HMAC code is also old: it lacks constant-time MAC comparison,
algorithm-ID validation, secret-length validation, and later library conversions. If HMAC
is a requirement, the security backport set grows substantially.

### 6.3 VRF

The target cannot create VRF devices: `NET_L3_MASTER_DEV` is off, so `NET_VRF` is not even
visible. `seg6_local.c` has no `SEG6_LOCAL_VRFTABLE` attribute and no `End.DT46` action.
This is a hard kernel-level gap, not a module-level one. Strategy A/B cannot fix it;
Strategy C (rebuilt kernel with VRF/L3-master support) is required.

## 7. FRR 10.7.1 interoperability

FRR's kernel programming is in `zebra/rt_netlink.c`; the SID behavior mapping is in
`staticd/static_zebra.c` and `lib/srv6.c`.

### 7.1 What FRR encodes

| FRR behavior | Zebra `seg6local` action | Netlink attribute | 4.14.54 support |
|---|---|---|---|
| `uN` (End) | `SEG6_LOCAL_ACTION_END` | none | yes |
| `uA` (End.X) | `SEG6_LOCAL_ACTION_END_X` | `SEG6_LOCAL_NH6`; FRR also emits `SEG6_LOCAL_OIF` | NH6 yes; OIF is emitted by FRR but 4.14.54 ignores it (`END_X.attrs` is NH6 only) |
| `uDT6` | `SEG6_LOCAL_ACTION_END_DT6` | `SEG6_LOCAL_TABLE` | yes (table-based) |
| `uDT4` | `SEG6_LOCAL_ACTION_END_DT4` | `SEG6_LOCAL_VRFTABLE` | **no** (action not implemented; VRFTABLE absent) |
| `uDT46` | `SEG6_LOCAL_ACTION_END_DT46` | `SEG6_LOCAL_VRFTABLE` | **no** (action and attribute absent) |

Evidence from FRR source:

- `zebra/rt_netlink.c` `_netlink_nexthop_encode_seg6local_info()` emits
  `SEG6_LOCAL_TABLE` for `ZEBRA_SEG6_LOCAL_ACTION_END_DT6`, but
  `SEG6_LOCAL_VRFTABLE` for `END_DT4` and `END_DT46`.
- `staticd/static_zebra.c` maps `SRV6_ENDPOINT_BEHAVIOR_END_DT6` to
  `ZEBRA_SEG6_LOCAL_ACTION_END_DT6` and sets `ctx.table = vrf->data.l.table_id`;
  `END_DT46` maps to `ZEBRA_SEG6_LOCAL_ACTION_END_DT46`.
- The 4.14.54 UAPI has `SEG6_LOCAL_TABLE` but no `SEG6_LOCAL_VRFTABLE`; the action table
  has `END_DT6` but no `END_DT46` or `END_DT4`.

### 7.2 Consequence

- **Table-based `uDT6` is the only plausible modern-FRR SRv6 path** on this kernel. It
  requires a table ID, not a VRF ID.
- FRR's SID installation code looks up a VRF object and requires `vrf_is_enabled(vrf)`
  even for `uDT6`. On a kernel with no VRF support, FRR's default-VRF path must be
  qualified; it may work with the default VRF/table 254, or it may refuse. This is an
  **Inferred** boundary and a next-phase lab test.
- `uDT46`, `uDT4`, and any VRF-aware deployment cannot work without a kernel rebuild.
- FRR 10.7.1 also knows newer flavors/uSID; those are not in 4.14.54.

**Derived:** "modern FRR interoperability" is not a single yes/no. Basic SRv6 encapsulation
and table-based End.DT6 can be attempted; VRF-aware End.DT46 cannot. The ADR must not
claim FRR support until the `uDT6` path is exercised on an isolated 4.14.54 test kernel
and, later, on authorized hardware.

## 8. Risk register

| Risk | Likelihood | Impact | Mitigation / decision |
|---|---|---|---|
| Data-plane memory-safety bugs inherited from 4.14.54 | High if A/B ship unpatched | Kernel crash, corruption | Mandatory backport set in §3.1; tests |
| Core `seg6_validate_srh` reachable via `setsockopt(IPV6_RTHDR)` (A) | Medium; local unprivileged user | OOB read / potential kernel memory disclosure | A cannot fix the stock core; B required if this threat is in scope; otherwise explicit acceptance |
| Core `SEG6_ATTR_DST` OOB read (A) | Low/medium; local `CAP_NET_ADMIN` | 16-byte kernel memory leak | Accept as residual, or choose B; avoid exposing tunsrc to untrusted users |
| Init/exit races in `seg6.c` (A) | Low | UAF/null-ptr at load/unload/netns teardown | Stock ipv6 stays loaded; test netns teardown; B fixes |
| `seg6_exit` missing `seg6_local_exit` (B) | Certain if B enables SRv6 and unloads ipv6 | UAF after unload | Backport 2024 teardown set |
| Shim divergence (`ip6_route_input`) | Low (source copy) | Routing behavior difference | Equivalence review + ICMPv6/multipath tests |
| No netfilter hooks | High | Firewall blind spot | Backport hooks or document compensating controls |
| No VRF / DT46 | Certain | Modern FRR VRF deployments unsupported | Scope to table-based End.DT6; VRF requires Strategy C |
| HMAC absent | Certain | No SRH authentication | Out of scope unless enabled with full HMAC backports |
| Unknown runtime behavior | Certain until next phase | Cannot claim production readiness | Isolated VM qualification, then authorized hardware |

## 9. Conclusion

The stock target's SRv6 code is a 2018 snapshot with a large post-2018 fix gap. Strategy A
can carry the data-plane fixes because it owns `seg6_iptunnel.c` and `seg6_local.c`, but
it cannot fix the `seg6.c` core. Strategy B can carry both, at the cost of replacing the
core IPv6 module. Neither strategy can add VRF or `End.DT46`; that is a kernel-rebuild
problem. The ADR treats these as decision criteria, not implementation details.
