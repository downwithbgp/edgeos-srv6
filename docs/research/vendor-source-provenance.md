# Vendor source provenance and reconstruction audit

Status: Phase SR-I research record. All work was performed off-device on Jayne. No module
was loaded on the target and no router configuration was changed.

Evidence classes: **Observed** (tool output), **Derived** (follows from observed facts and
a stated rule), **Inferred** (reasoned, not executed), **Unknown**.

## 1. Artifact chain

| Artifact | Value | Class |
|---|---|---|
| Firmware | `ER-e50.v3.0.1.5862409.tar` | Observed |
| Firmware SHA-256 | `e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d` | Observed |
| Firmware size | 73,891,840 bytes | Observed |
| Firmware version | `v3.0.1.5862409.250924.1407` | Observed |
| `squashfs.tmp` SHA-256 | `fcf78aa2340c292e14c9416fe6b4e0429c9cad9b1693f42e35a3e09b6c709944` | Observed |
| `vmlinux.tmp` SHA-256 | `9de4a286cd4f1480252ccb5707d38e200ca05fb1b41ca2a3aa6053ddc3621975` | Observed |
| Stock `ipv6.ko` SHA-256 | `0582c0783289e83e46b1f59f286bb1ed89e9a755b9224cc792b98175cce4e8c9` | Observed |
| Stock `ipv6.ko` size | 474,612 bytes | Observed |
| GPL archive | `GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2` | Observed |
| GPL archive SHA-256 | `4f2ba6fd6b8655582e9090bbc1da96c656cd46841992376811a014970b149fb9` | Observed |
| Kernel source archive | `source/kernel_5753457-g001c7c22e530.tgz` | Observed |
| Kernel source archive SHA-256 | `5c190663fadd93b54fa3322f64d2cc5f1b83f3282f162474ace5c7c11e8b80a7` | Observed |
| Kernel source archive size | 156,972,245 bytes | Observed |
| Vendor ER-X defconfig | `kernel/arch/mips/configs/ubnt_er_e50_defconfig` | Observed |
| Vendor defconfig SHA-256 | `da8161141e4a930c9118deaac650389c51eb71cca93eec05dba46d9206a26389` | Observed |
| Upstream reference | `linux-4.14.54.tar.xz` | Observed |
| Upstream SHA-256 | `451642ac28c539a91072f1fb83b1c061d6d44df870ddf5562400ade5e1c4b6c6` | Observed |
| Toolchain used | `mipsel-linux-gnu-gcc (Debian 6.3.0-18) 6.3.0 20170516` | Observed |
| Build container | `lochnair/debian-crossenv:mipsel` | Observed |

The firmware was fetched from the vendor CDN path
`https://dl.ui.com/firmwares/edgemax/3.0.1/ER-e50.v3.0.1.5862409.tar` and its hash matches
the value already recorded by the `edgeos-vxlan` project. The outer tar contains
`vmlinux.tmp` (a U-Boot legacy uImage, LZMA), `squashfs.tmp` (SquashFS 4.0, xz), a version
stamp and a compatibility marker. `unsquashfs` extracted 469 kernel modules; the stock
`ipv6.ko` hash matches the phase brief exactly.

## 2. GPL source provenance

The Ubiquiti GPL archive is the published EdgeOS 3.0.0-rc.9 source drop. It predates the
final 3.0.1 firmware build by build number (`5753457` vs `5862409`), so source-to-firmware
correspondence cannot be assumed. The archive contains the kernel as
`source/kernel_5753457-g001c7c22e530.tgz`; the filename records the vendor kernel commit
`001c7c22e530`. The archive's `.scmversion` file is empty, so the filename is the only
commit marker in the tree.

The vendor kernel source tree used for the rebuild is a git mirror of the same code
(`kernel_e50`, HEAD `3df72f1526676aa5d9b4013048ed06a7dac2accb`). Comparing the extracted
GPL tree with that mirror, the following files are byte-identical:

```
net/ipv6/seg6.c
net/ipv6/seg6_iptunnel.c
net/ipv6/seg6_local.c
net/ipv6/seg6_hmac.c
net/ipv6/Makefile
include/net/seg6.h
include/uapi/linux/seg6_local.h
Makefile
```

The SRv6 files are also byte-identical to upstream Linux v4.14.54:

| File | SHA-256 (vendor = GPL = upstream) |
|---|---|
| `net/ipv6/seg6.c` | `1e9331ed33ac934317f6d273cde7164f55cdcc02a7d9ba98478bd21ab5f3f58b` |
| `net/ipv6/seg6_iptunnel.c` | `15fc150bb05e38e9e9ba0e3570117a170228d59f42fc4a98f81041d4bf83b060` |
| `net/ipv6/seg6_local.c` | `f5f442dcb43b10768679dca2513a7e8664057f16fb02ab6bc687bd78978af4a7` |
| `net/ipv6/seg6_hmac.c` | `7b2dc6e83a42d3d6f60c920752ffbad8efc5f9ecbbcbfb19373954f17ec370dd` |

**Derived:** there is no vendor-specific SRv6 code in the GPL drop. The vendor's SRv6
implementation is the upstream 4.14.54 implementation as of 2018-07-08, with all of that
release's limitations.

### 2.1 Vendor deviations outside the SRv6 files

The vendor tree is not globally identical to upstream. Files adjacent to the SRv6 path
were audited because Strategy A calls into them:

| File | Deviation from upstream v4.14.54 | SRv6 impact |
|---|---|---|
| `net/ipv6/route.c` | +71 changed lines: `RTN_POLICY_FAILED` route type, `link_filter` route scoring, `ip6_dst_mtu_forward()` helper | None in `ip6_route_input()` / `ip6_route_input_lookup()`; those functions are unchanged |
| `include/net/ip6_route.h` | +22 lines: `ip6_dst_mtu_forward()` inline | Not used by `seg6_iptunnel.c` / `seg6_local.c` |
| `include/net/netns/ipv6.h` | +1 field: `ip6_policy_failed_entry` | Does not change `seg6_data` offset; `struct netns_ipv6` layout was rebuilt from the same headers |
| `net/ipv6/af_inet6.c` | `ipv6_defaults.autoconf` changed from 1 to 0 | Runtime default only; not an SRv6 dependency |

**Observed:** `ip6_route_input()` and `ip6_route_input_lookup()` in the vendor `route.c`
are textually unchanged from upstream 4.14.54; the vendor changes are outside those
functions. This matters because Strategy A's shim copies `ip6_route_input()`.

## 3. Configuration provenance

The GPL kernel archive does **not** contain a `.config`. It does contain the vendor ER-X
defconfig `arch/mips/configs/ubnt_er_e50_defconfig` (487 lines). That defconfig is the
authoritative starting point. The build tree's expanded `.config` (2,932 lines) is the
result of expanding the defconfig, plus the `edgeos-vxlan` project's `CONFIG_VXLAN=m`
change. The `.config` is a build artifact, not a shipped vendor file.

The important values are independently corroborated by the stock artifacts:

| Option | Defconfig | Expanded `.config` | Independent evidence |
|---|---|---|---|
| `CONFIG_IPV6` | `m` | `m` | stock `ipv6.ko` exists and loads |
| `CONFIG_LWTUNNEL` | `y` | `y` | `lwtunnel_*` exported by stock vmlinux |
| `CONFIG_IPV6_SEG6_LWTUNNEL` | absent (default n) | not set | stock `ipv6.ko` has `seg6.c` symbols but no `seg6_iptunnel`/`seg6_local` symbols |
| `CONFIG_IPV6_SEG6_HMAC` | absent (default n) | not set | no HMAC symbols in stock `ipv6.ko`; no HMAC code in the stock SRv6 core |
| `CONFIG_DST_CACHE` | absent (selected) | `y` | `dst_cache_*` exported by stock vmlinux |
| `CONFIG_MODVERSIONS` | absent (default n) | not set | no `__crc_*` symbols in stock modules |
| `CONFIG_MODULE_SIG` | absent (default n) | not set | no `.signature` section in stock `ipv6.ko` |
| `CONFIG_MODULE_UNLOAD` | `y` | `y` | vermagic contains `mod_unload` |
| `CONFIG_NET_VRF` | absent | absent | `NET_L3_MASTER_DEV` is not set, so the option is not visible; no VRF strings in stock vmlinux |
| `CONFIG_IPV6_MULTIPLE_TABLES` | `y` | `y` | `fib6_rules_init` present in stock `ipv6.ko` |
| `CONFIG_IPV6_SUBTREES` | `y` | `y` | reflected in the matching `ipv6.ko` code |
| `CONFIG_BPF_SYSCALL` | absent (default n) | not set | no BPF syscall entry/strings in stock vmlinux |

**Derived:** the stock configuration disables the SRv6 data plane but keeps the SRv6
control-plane core. This is consistent with the phase brief's observation that the
generic-netlink tunnel-source query succeeds while encapsulation and endpoint symbols are
absent (see `stock-capability-report.md` §3).

## 4. Object-level correspondence: stock versus rebuilt `ipv6.ko`

A rebuild from the GPL source, the vendor defconfig expansion and GCC 6.3.0 produced
`ipv6.ko` with the same size and the same section contents as the stock module:

| Section | Stock SHA-256 | Rebuilt SHA-256 | Match |
|---|---|---|---|
| `.text` | `b76fdd355d144045dba851a4aea5819fbf3a3b8fa13a2710a66bb685b8ff80f6` | same | yes |
| `.rodata` | `1a7957101f659f4d02d7ac9fa6e555113789fdc3f0c8b55f4147f90595fb9fa8` | same | yes |
| `.data` | `cf3a0a86897bf9fc50a09153b4fdb9646773e86febcece34e244af6b8e7765bb` | same | yes |
| `.init.text` | `41d9e21079363f89597bc0687c943261b624e8615613169a3540f34a86f02b53` | same | yes |
| `.modinfo` | `3150e9aa6ad36c389fb62c394776ce8dc341033d47df46f61a5b91055eb7a86c` | same | yes |
| `__ksymtab` | `58270c38d0fe05a11eca8bfbe62c6a18934e1e93588648d146db1e0e25e88d09` | same | yes |
| `__ksymtab_strings` | `afd1c00600244455da0ca2b103028abd62c6de0704d8243010f68b6922da42c2` | same | yes |

Both modules are 474,612 bytes. `modinfo` is identical:

```
vermagic: 4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT
depends:
name: ipv6
```

The symbol table has 1,097 entries in both. The set of non-section symbol records is
identical (`diff` of the sorted records is empty); the 27 `SECTION` symbols are the same
set. The whole-file SHA-256 nevertheless differs:

```
stock:   0582c0783289e83e46b1f59f286bb1ed89e9a755b9224cc792b98175cce4e8c9
rebuilt: 303d9c0f84dce90a21b55471bb5ac6793b295a07de453215c073aeedb156d119
```

`cmp -l` reports 4,787 differing bytes, all starting at offset 0x58692 and confined to the
`.symtab` section. The difference is the **ordering** of symbol records (the stock module
places some `SECTION` symbols early and some late; the rebuild places all of them early).
No code, data, relocations, modinfo or exported-symbol bytes differ. **Derived:** the
stock `ipv6.ko` was built from the same SRv6/IPv6 source and configuration; the hash
difference is a link-order artifact, not a source or config difference.

This is the strongest provenance result in the phase: it establishes byte-level
correspondence for the entire IPv6 module, not just for `udp_tunnel.ko` as in the
`edgeos-vxlan` study.

## 5. Kernel image export inventory

The stock `vmlinux.tmp` is a U-Boot uImage. Stripping the 64-byte header and
LZMA-decompressing the payload yields a 7,536,239-byte raw kernel image. The rebuilt
kernel is larger (7,600,784 bytes as an objcopy binary), so the two kernels are **not**
byte-identical. That is expected: the GPL drop is rc.9 while the firmware is 3.0.1, and
non-network subsystems may have changed.

What does match is the exported-symbol inventory. The rebuilt `vmlinux` has a
108,633-byte `__ksymtab_strings` section (SHA-256
`cdc516b84b2874ae5dee1f8e9e27c2b74d043184588df6567aea3a4d82d86669`). That exact byte
blob occurs at offset 5,844,744 in the stock raw kernel. **Derived:** the exported symbol
names and their order are identical between the stock kernel and the GPL rebuild, so the
name-based module ABI for built-in symbols matches even though the full image does not.

The `ipv6.ko` export list is also identical: 89 exported names in both, with a zero-line
diff between the stock `__ksymtab_strings` list and the GPL `Module.symvers` entries for
`net/ipv6/ipv6`.

## 6. What is established and what is not

**Established (Observed/Derived):**

- The stock `ipv6.ko` matches a GPL-source rebuild at section, modinfo and exported-symbol
  level, including `.text`, so the IPv6/SRv6 code and its config are the same.
- The stock kernel's built-in export name set matches the GPL rebuild.
- The SRv6 files are upstream 4.14.54 without vendor modifications.
- The vendor defconfig disables `IPV6_SEG6_LWTUNNEL` and `IPV6_SEG6_HMAC`.
- The target ABI is name-based: no `MODVERSIONS`, no module signature, `MODULE_UNLOAD`
  enabled, exact vermagic.

**Not established / open:**

- Full `vmlinux` byte identity with the GPL rebuild (7,536,239 vs 7,600,784 bytes). This
  does not affect the IPv6 module ABI but means non-IPv6 source drift between rc.9 and
  3.0.1 is not ruled out.
- The exact build command and environment used by Ubiquiti; only object-level
  equivalence is shown.
- Any runtime behaviour on the target; loading is prohibited in this phase.

## 7. Applicability of the `edgeos-vxlan` infrastructure

The `edgeos-vxlan` project supplies three reusable pieces:

1. The `lochnair/debian-crossenv:mipsel` container with GCC 6.3.0, which reproduces the
   target compiler.
2. A vendor-source reconstruction workflow (GPL archive → kernel tgz → tree → defconfig).
3. A module packaging/validation pattern (prebuilt `.ko`, vermagic checks, stock-module
   hash pins).

Its published provenance only claims object-level correspondence for `udp_tunnel.ko`.
This phase independently extends the claim to `ipv6.ko` and to the kernel export blob.
The vxlan project's stock `udp_tunnel.ko` hash (`14fbf8c4...`) also matches the firmware
rootfs copy, which cross-checks the artifact chain. The vxlan repository was read, not
modified.
