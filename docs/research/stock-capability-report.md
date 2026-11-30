# Stock capability report — EdgeOS 3.0.1 / 4.14.54-UBNT

Status: Phase SR-I research record, architecture decision gate. Off-device only.

Evidence classes: **Observed**, **Derived**, **Inferred**, **Unknown**.

## 1. Summary

The target firmware ships the IPv6 stack as a loadable module (`ipv6.ko`) built from
upstream Linux 4.14.54 with the vendor configuration. It contains the **SRv6 control-plane
core** (`seg6.c`: generic-netlink family, per-netns tunnel-source state, SRH validator)
but **not the SRv6 data plane** (`seg6_iptunnel.c`, `seg6_local.c`). The stock
configuration has `CONFIG_IPV6_SEG6_LWTUNNEL=n` and `CONFIG_IPV6_SEG6_HMAC=n`.

Consequences:

- `ip sr tunsrc show` / generic-netlink `SEG6` queries work, because `seg6.c` is linked
  unconditionally into `ipv6.ko`.
- Adding an IPv6 route with `encap seg6` or a local SID with `seg6local` fails: no
  lwtunnel encap operations are registered for `LWTUNNEL_ENCAP_SEG6` or
  `LWTUNNEL_ENCAP_SEG6_LOCAL`.
- The kernel ABI is **name-based**: `CONFIG_MODVERSIONS=n`, `CONFIG_MODULE_SIG=n`,
  `CONFIG_MODULE_UNLOAD=y`. An out-of-tree module must match the `4.14.54-UBNT` vermagic
  and resolve exported symbols by name; it does not need CRCs or a signature.
- A Strategy-A module is **link-feasible**. Compiling the vendor `seg6_iptunnel.c` and
  `seg6_local.c` as one out-of-tree module leaves exactly two unresolved symbols
  (`seg6_validate_srh`, `ip6_route_input`), both non-exported functions in `ipv6.ko`.
  Carrying local copies of those two functions yields zero unresolved symbols and the
  exact vermagic. The copies are small and source-equivalent; see
  `symbol-dependency-matrix.md`.

The stock kernel is **not** a modern SRv6 implementation. It lacks VRF, `End.DT46`,
SRv6 netfilter hooks, HMAC (configured off), endpoint flavours/uSID, and all post-2018
security/correctness fixes. Those are recorded in `srv6-security-and-standards-gap.md`.

## 2. Target identity

| Item | Value |
|---|---|
| Platform | EdgeRouter X (ER-e50), MT7621, MIPS little-endian, MIPS32_R2 |
| Firmware | EdgeOS 3.0.1 build 5862409, `v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT`, built 2025-09-24 14:13:28 UTC |
| Compiler | GCC 6.3.0 20170516 (Debian 6.3.0-18) |
| iproute2 | `ss171113` |
| Stock `ipv6.ko` SHA-256 | `0582c0783289e83e46b1f59f286bb1ed89e9a755b9224cc792b98175cce4e8c9` |

## 3. Observed capability matrix

| Capability | Observation | Evidence | Class |
|---|---|---|---|
| IPv6 stack loadable | `ipv6.ko` present in stock rootfs | `lib/modules/4.14.54-UBNT/kernel/net/ipv6/ipv6.ko` | Observed |
| SRv6 control-plane core | `seg6_init`, `seg6_exit`, `seg6_validate_srh` in stock `ipv6.ko`; `SEG6` genl family string | `nm` / `strings` of stock module | Observed |
| SRv6 data plane | `seg6_iptunnel_init`, `seg6_local_init`, `seg6_do_srh_encap`, `seg6_do_srh_inline` absent from stock `ipv6.ko` | `nm` of stock module | Observed |
| Generic-netlink tunnel source | `SEG6` family and `SEG6_CMD_GET_TUNSRC`/`SET_TUNSRC` present | `net/ipv6/seg6.c` compiled in; stock strings | Observed |
| lwtunnel infrastructure | `LWTUNNEL=y`; `lwtunnel_*` exported by stock vmlinux | vendor defconfig; stock vmlinux export blob | Observed |
| IPv6 policy routing | `IPV6_MULTIPLE_TABLES=y`, `IPV6_SUBTREES=y`; `fib6_rules_init` present | defconfig; stock `ipv6.ko` symbols | Observed |
| VRF | `NET_L3_MASTER_DEV` not set, so `NET_VRF` is not even visible; no VRF strings in stock vmlinux | defconfig; stock vmlinux strings | Observed/Derived |
| HMAC | `IPV6_SEG6_HMAC` not set; no HMAC symbols in stock `ipv6.ko` | defconfig; stock symbols | Observed/Derived |
| BPF data-plane hooks | `BPF_SYSCALL` not set; `LWTUNNEL_BPF=y` but no user eBPF syscall | `.config`; stock vmlinux strings | Observed/Derived |
| Module versioning | no `__crc_*` symbols in stock modules | `nm` of stock `ipv6.ko` and sample modules | Observed |
| Module signing | no `.signature` section | `readelf -S` of stock `ipv6.ko` | Observed |
| Module unload | vermagic contains `mod_unload` | `modinfo` of stock `ipv6.ko` | Observed |
| `/proc/config.gz` | absent (phase brief) | target observation from brief; consistent with `IKCONFIG=n` | Observed (brief) |

### 3.1 Why the tunnel-source query succeeds with SEG6 disabled

`net/ipv6/Makefile` in 4.14.54 lists `seg6.o` unconditionally in the `ipv6-objs`
initializer; only `seg6_iptunnel.o` and `seg6_local.o` are conditional on
`CONFIG_IPV6_SEG6_LWTUNNEL`:

```make
ipv6-objs := ... udp_offload.o seg6.o fib6_notifier.o
...
ipv6-$(CONFIG_IPV6_SEG6_LWTUNNEL) += seg6_iptunnel.o seg6_local.o
ipv6-$(CONFIG_IPV6_SEG6_HMAC) += seg6_hmac.o
```

`seg6_init()` registers the `SEG6` generic-netlink family and the per-netns
`ip6_segments_ops` unconditionally; the data-plane init calls are inside the
`#ifdef CONFIG_IPV6_SEG6_LWTUNNEL` block. Therefore:

- `SEG6_CMD_GET_TUNSRC` works and returns the per-netns tunnel source (initially `::`).
- `ip -6 route add ... encap seg6 ...` fails at lwtunnel type registration, because
  `seg6_iptunnel_init()` was never called.
- `ip -6 route add ... encap seg6local ...` fails for the same reason.

**Derived:** the phase brief's observations are internally consistent with the vendor
config; they do not indicate a hidden SRv6 data plane.

## 4. ABI and module-loading state

| Property | Value | Impact on an out-of-tree SRv6 module |
|---|---|---|
| `vermagic` | `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` | Must match exactly; reproducible with GCC 6.3.0 and the vendor config |
| `CONFIG_MODVERSIONS` | not set | No CRC checks; symbols resolved by name |
| `CONFIG_MODULE_SIG` | not set | Unsigned modules load; no signing step |
| `CONFIG_MODULE_UNLOAD` | set | Module can be unloaded; lwtunnel owner refs must be correct |
| `CONFIG_MODULE_FORCE_LOAD` | not set (not present) | No forced-load path; not needed |
| Export table | stock `ipv6.ko` exports 89 names; stock vmlinux export-name blob matches GPL rebuild | The probe imports are all covered |

The stock `ipv6.ko` and the GPL rebuild have identical `.text`, `.rodata`, `.data`,
`.init.text`, `.modinfo`, `__ksymtab` and `__ksymtab_strings`. The whole-file hash differs
only because the `.symtab` record order differs. This is documented in
`vendor-source-provenance.md` §4.

## 5. Link feasibility (Strategy A)

The baseline probe compiles the two vendor data-plane files as one module against the
vendor tree:

```
WARNING: "seg6_validate_srh" [sr6probe.ko] undefined!
WARNING: "ip6_route_input"   [sr6probe.ko] undefined!
```

Both are global functions in `ipv6.ko` that are **not** in its exported-symbol list. All
other imports are exported by stock `ipv6.ko` or stock `vmlinux`.

The shimmed probe carries source-equivalent local copies:

- `srv6_validate_srh()` — the `seg6_validate_srh()` body from `seg6.c`.
- `srv6_route_input()` — the `ip6_route_input()` body from `route.c`, with a local
  multipath-hash helper built only on the exported `flow_hash_from_keys` and
  `__get_hash_from_flowi6` symbols.

The renamed-shim probe builds with **no modpost warnings**, 39 undefined symbols (all
exported), and `depends: ipv6`. This is a link-level result only; it does not claim
runtime correctness. Runtime qualification is the next phase.

## 6. What the stock system can and cannot do

**Can do today (stock, with no new kernel code):**

- IPv6 routing, policy routing and multiple tables.
- Generic-netlink SRv6 tunnel-source get/set (`ip sr tunsrc`).
- Userspace parsing of `seg6` / `seg6local` attributes (iproute2 `ss171113`).
- Load unsigned, name-resolved modules built for exactly `4.14.54-UBNT`.

**Cannot do today:**

- Install an IPv6 route with `encap seg6` (no `seg6_iptunnel` ops).
- Install a `seg6local` SID/endpoint (no `seg6_local` ops).
- Use VRF-aware SRv6 (`End.DT46`, `SEG6_LOCAL_VRFTABLE`); the kernel has no VRF at all.
- Use SRv6 HMAC (config off).
- Use SRv6 endpoint flavours, uSID/NEXT-C-SID, `End.BPF`, or SRv6 netfilter hooks.
- Rely on post-2018 SRv6 security fixes; the code is the 4.14.54 baseline.

## 7. Blockers and unknowns

| Item | Status | Consequence |
|---|---|---|
| Runtime load/forwarding test on the ER-X | **Blocked by phase constraints** | Link feasibility is proven; dataplane correctness is not |
| Full `vmlinux` byte identity | **Unknown** | Non-IPv6 source drift between rc.9 and 3.0.1 is possible; IPv6 module ABI is established |
| FRR 10.7.1 VRF path | **Blocked by missing kernel VRF** | Modern `uDT46` cannot work; table-based `uDT6` is the only candidate |
| HMAC | **Config off** | No authentication; enabling it requires rebuilding `ipv6.ko` |
| Netfilter hooks for SRv6 | **Not in 4.14.54** | SRv6 packets are not filtered by the modern SRv6 hook path; firewall design must account for this |
| Security fixes after 4.14.54 | **Not present** | Strategy A/B must carry a defined backport set; see gap report |
| Core SRH validator reachable from `setsockopt(IPV6_RTHDR)` | **Stock path; no `CAP_NET_RAW` gate** | `seg6_validate_srh()` is called from `ipv6_sockglue.c`; Strategy A cannot patch the stock core. See gap report §3.2 |

## 8. Conclusion

The stock target is a **control-plane-only SRv6 system**. The absence of the data plane is
a configuration choice, not an ABI limitation. The kernel exports enough symbols for an
independent data-plane module, with two small, non-exported functions carried locally.
That makes Strategy A worth qualifying, but it does not by itself prove runtime safety or
standards compliance; both are assessed in the ADR and the gap report.
