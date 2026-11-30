# Symbol and dependency matrix — SRv6 data plane against 4.14.54-UBNT

Status: Phase SR-I research record. The probe is an off-device build only; nothing was
loaded on target hardware.

Evidence classes: **Observed**, **Derived**, **Inferred**, **Unknown**.

## 1. Method

The probe builds the vendor `net/ipv6/seg6_iptunnel.c` and `net/ipv6/seg6_local.c` as one
out-of-tree module against the reconstructed vendor kernel tree:

```sh
make -C "$KERNEL_TREE" M="$PROBE_DIR" ARCH=mips \
     CROSS_COMPILE=mipsel-linux-gnu- modules
```

`modpost` resolves each undefined symbol against the kernel tree's `Module.symvers`
(6,613 exports) and prints a warning for anything not exported. The same list is then
checked against the **stock** `ipv6.ko` export table and the **stock** vmlinux export
blob, so the result is not merely a property of the rebuild.

The kernel ABI has `CONFIG_MODVERSIONS=n` and `CONFIG_MODULE_SIG=n`: symbol resolution is
by name, with no CRC or signature. `vermagic` must match exactly.

## 2. Baseline result

The baseline module (vendor sources unchanged) builds, but `modpost` reports exactly two
unresolved symbols:

```
WARNING: "seg6_validate_srh" [sr6probe.ko] undefined!
WARNING: "ip6_route_input"   [sr6probe.ko] undefined!
```

| Symbol | Definition | Export status | Why it is needed |
|---|---|---|---|
| `seg6_validate_srh` | `net/ipv6/seg6.c` | global `T`, **not** in `ipv6.ko` `__ksymtab` | SRH validation in both iptunnel build-state and local endpoint parsing |
| `ip6_route_input` | `net/ipv6/route.c` | global `T`, **not** in `ipv6.ko` `__ksymtab` | routes an encapsulated packet after `seg6_input()` modifies the SRH |

Both are present in the stock `ipv6.ko` symbol table:

```
00019868 T ip6_route_input
0003f538 T seg6_validate_srh
```

Neither appears in the stock module's 89-name exported-symbol list. There is no
`EXPORT_SYMBOL` for either in 4.14.54. **Derived:** an independent module cannot resolve
them by name, and the phase rules prohibit symbol-address hacks or forced loading.

## 3. Shim result

Two source-equivalent local functions close the gap:

| Shim | Source | Size | Notes |
|---|---|---|---|
| `srv6_validate_srh()` | `seg6_validate_srh()` body from `seg6.c` | ~45 lines | Pure function; no kernel state; no exports needed |
| `srv6_route_input()` | `ip6_route_input()` body from `route.c` | ~30 lines + ~50 lines of multipath helpers | Uses exported `ip6_route_input_lookup`, `flow_hash_from_keys`, `__get_hash_from_flowi6` |

The multipath helper is needed because `ip6_route_input()` calls `rt6_multipath_hash()`,
which is also not exported. The shim copies `ip6_multipath_l3_keys()` and
`rt6_multipath_hash()` directly from the vendor `route.c`; the 4.14.54 version has no
multipath-policy selection and no `>> 1` (newer kernels add those, and must not be
imported into this shim). It uses only the two exported hash primitives. The renamed
probe replaces the calls in the vendor copies (`srv6_validate_srh`, `srv6_route_input`)
so it does not define symbols with the same names as `ipv6.ko`.

Build result (renamed-shim probe):

```
MODPOST 1 modules
(no warnings)
depends: ipv6
vermagic: 4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT
size: 18,368 bytes
undefined imports: 39
```

All 39 imports are resolvable on the stock target. There are no unresolved symbols and no
forced-load/ABI-bypass mechanism.

## 4. Complete import classification

The shimmed module imports the following 39 symbols. Provider and export type come from
the vendor `Module.symvers`; the "stock check" column confirms the name is present in the
stock artifact.

### 4.1 Exported by stock `ipv6.ko` (5)

| Symbol | Export type | Stock check |
|---|---|---|
| `fib6_get_table` | `EXPORT_SYMBOL_GPL` | yes |
| `ip6_pol_route` | `EXPORT_SYMBOL_GPL` | yes |
| `ip6_route_input_lookup` | `EXPORT_SYMBOL_GPL` | yes |
| `ip6_route_output_flags` | `EXPORT_SYMBOL_GPL` | yes |
| `ipv6_dev_get_saddr` | `EXPORT_SYMBOL` | yes |

### 4.2 Exported by stock vmlinux (34)

`EXPORT_SYMBOL` (26):

```
__get_hash_from_flowi6   __kmalloc              __pskb_pull_tail
__skb_warn_lro_forwarding csum_partial          dev_get_by_index_rcu
dev_queue_xmit           dst_release            flow_hash_from_keys
ip6_dst_hoplimit         ip_route_input_noref   ipv6_find_hdr
kfree                    kfree_skb              memcmp
memcpy                   memmove                memset
nla_parse                nla_put                nla_reserve
pskb_expand_head         skb_copy_bits          skb_pull
skb_push                 warn_slowpath_null
```

`EXPORT_SYMBOL_GPL` (8):

```
dst_cache_destroy  dst_cache_get      dst_cache_init   dst_cache_set_ip6
iptunnel_handle_offloads               lwtunnel_encap_add_ops
lwtunnel_encap_del_ops                 lwtunnel_state_alloc
```

The stock vmlinux `__ksymtab_strings` blob (108,633 bytes, SHA-256
`cdc516b84b2874ae5dee1f8e9e27c2b74d043184588df6567aea3a4d82d86669`) occurs verbatim at
offset 5,844,744 in the stock raw kernel. The rebuilt kernel's `Module.symvers` and the
stock blob therefore agree on this import set.

### 4.3 Not imports

`__this_module` is the module's own metadata, not an external import. `seg6_do_srh_encap`
and `seg6_do_srh_inline` are defined in `seg6_iptunnel.c` and exported GPL by the module;
they are internal to the probe's link. The shims `srv6_route_input` and
`srv6_validate_srh` are module-local definitions.

## 5. Per-file dependency inventory

### 5.1 `seg6_iptunnel.c`

External imports (from the object file):

```
csum_partial              dst_cache_destroy        dst_cache_get
dst_cache_init            dst_cache_set_ip6        dst_release
ip6_dst_hoplimit          ip6_route_output_flags   iptunnel_handle_offloads
ipv6_dev_get_saddr        kfree                    kfree_skb
lwtunnel_encap_add_ops    lwtunnel_encap_del_ops   lwtunnel_state_alloc
memcmp                    memcpy                   memmove
nla_parse                 nla_reserve              pskb_expand_head
skb_pull                  skb_push                 __this_module
```

With the shims, the non-exported `ip6_route_input` and `seg6_validate_srh` are replaced by
module-local `srv6_route_input` and `srv6_validate_srh`. The module defines and exports
`seg6_do_srh_encap` and `seg6_do_srh_inline`; it also defines `seg6_iptunnel_init` and
`seg6_iptunnel_exit`, which the module init calls.

### 5.2 `seg6_local.c`

External imports:

```
csum_partial              dev_get_by_index_rcu     dev_queue_xmit
dst_release               fib6_get_table           ip6_pol_route
ip6_route_input_lookup    ip_route_input_noref     ipv6_find_hdr
kfree                     kfree_skb                __kmalloc
lwtunnel_encap_add_ops    lwtunnel_encap_del_ops   lwtunnel_state_alloc
memcmp                    memcpy                   nla_parse
nla_put                   nla_reserve              __pskb_pull_tail
seg6_do_srh_encap         seg6_do_srh_inline       seg6_validate_srh
__skb_warn_lro_forwarding __this_module            warn_slowpath_null
```

`seg6_validate_srh` is replaced by the local shim; `seg6_do_srh_*` are defined in the
same module. The file defines `seg6_local_init`/`seg6_local_exit`, called by the module
init/exit.

### 5.3 `compat.c`

The shim adds these imports, which are the four extra names in the 39-import shimmed
module relative to the 37-import baseline:

```
flow_hash_from_keys       __get_hash_from_flowi6   memset
skb_copy_bits             ip6_route_input_lookup
```

`ip6_route_input_lookup` is also used by `seg6_local.c`; the other four are used only by
the local `srv6_route_input()` multipath path.

### 5.4 Config-dependent dependencies

| Config option | Effect on the data plane | Target state |
|---|---|---|
| `CONFIG_IPV6_SEG6_HMAC` | Adds `#include <net/seg6_hmac.h>` and calls to `seg6_hmac_validate_skb()` / `seg6_hmac_compute()` / `seg6_hmac_info_*` | **Off**. No HMAC imports in the probe. Enabling it would add imports from `seg6_hmac.c` (which is linked into `ipv6.ko` when enabled) and require the HMAC backports |
| `CONFIG_DST_CACHE` | `struct dst_cache` in `seg6_lwt`, `dst_cache_*` calls | `y`; functions exported by vmlinux |
| `CONFIG_LWTUNNEL` | `lwtunnel_*` registration and state allocation | `y`; functions exported by vmlinux |
| `CONFIG_IPV6_MULTIPLE_TABLES` | `fib6_get_table()` and table-ID endpoint behavior | `y`; exported by `ipv6.ko` |
| `CONFIG_IPV6` | Provider of the IPv6 core exports | `m`; stock `ipv6.ko` |
| `CONFIG_MODVERSIONS` | CRC checks | Off; no `__crc_*` |
| `CONFIG_MODULE_SIG` | Signature verification | Off; no `.signature` |

If HMAC is enabled in a future Strategy B rebuild, the HMAC symbols are exported by
`ipv6.ko` (they are in `seg6_hmac.c`), but the 4.14.54 HMAC code has its own security
gaps (constant-time comparison, algorithm validation, secret-length validation). See the
gap report.

## 6. Stock export inventory

| Artifact | Exported names | Evidence |
|---|---|---|
| Stock `ipv6.ko` | 89 | `__ksymtab_strings` parsed; zero-line diff against GPL `Module.symvers` entries for `net/ipv6/ipv6` |
| Stock vmlinux | 5,827 names in the blob | exact blob match with rebuilt `__ksymtab_strings` |
| Stock `ipv6.ko` imports | 590 | `nm -u`; includes `lwtunnel_*`, `dst_*`, etc. |
| Stock `ipv6.ko` global text symbols | 306 | `nm`; includes non-exported `seg6_validate_srh` and `ip6_route_input` |

The 89-name equality is important: it proves the stock module exports the same names as
the GPL rebuild, including `ip6_route_input_lookup`, `fib6_get_table`, `ip6_pol_route`
and `ipv6_dev_get_saddr`. A module built against the rebuild will resolve them on the
stock target.

## 7. ABI and lifecycle implications

### 7.1 Positive

- `CONFIG_MODVERSIONS=n`: no CRC mismatch risk; symbol names are sufficient.
- `CONFIG_MODULE_SIG=n`: no signature step; the existing vxlan module workflow is
  applicable.
- `MODULE_UNLOAD=y`: unload is possible, so teardown must be correct.
- Stock `ipv6.ko` exports the exact five IPv6 symbols the data plane needs.
- The stock vmlinux export-name set matches the rebuild, so the 34 built-in imports are
  covered.

### 7.2 Risks

| Risk | Detail | Mitigation / gate |
|---|---|---|
| Two non-exported symbols | `seg6_validate_srh`, `ip6_route_input` | Local source-equivalent shims; renamed to avoid duplicate kernel symbols; runtime equivalence tests |
| `ip6_route_input` shim duplication | Copies 30 lines of routing logic plus multipath helpers | Keep as a small, reviewed compatibility file; compare against vendor source; test ICMPv6/multipath |
| Struct layout | Module uses `struct netns_ipv6`, `struct lwtunnel_state`, `struct dst_entry`, `struct fib6_table` from vendor headers | Build against exact vendor tree; `ipv6.ko` `.text` equivalence; no `MODVERSIONS` means no automatic layout guard, so a config/header change would be dangerous |
| Module ownership | lwtunnel ops use `.owner = THIS_MODULE` | `lwtunnel_build_state()` takes a module ref; `lwtstate_free()` drops it; routes pin the module |
| Unload while routes exist | `rmmod` should fail while lwtstates hold refs | Test in isolated VM; package must remove routes before unload |
| Core `seg6.c` gaps | Init/exit ordering, genl attr validation | Cannot be fixed by Strategy A without replacing `ipv6.ko`; record as residual risk or choose B |
| `seg6_exit` missing `seg6_local_exit` | Only matters if `IPV6_SEG6_LWTUNNEL=y` in `ipv6.ko` | Strategy A does not enable it; Strategy B must backport the 2024 teardown fixes |

## 8. Conclusion

The data-plane dependency surface is **small and resolvable**: 39 imports, 5 from
`ipv6.ko` and 34 from vmlinux, all exported on the stock target. The only gaps are two
non-exported functions that can be carried as local source copies. This is the
quantitative basis for the Strategy-A recommendation. It is not a runtime guarantee; the
remaining risk is behavioural (shim equivalence, lifecycle, security backports), which is
why the ADR makes Strategy A conditional on the next-phase gates.
