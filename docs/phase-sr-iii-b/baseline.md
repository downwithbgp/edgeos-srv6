# SR-III-B baseline and exact-candidate audit

- Branch: `sr-iii-b/gate-closure-execution`
- Baseline/HEAD: `978464ab0034f4994c247a858ce7e419096ddfc5`
- Worktree at start: clean
- Host: Jayne, Linux `6.8.0-149-generic`, 20 CPUs, 49.8 GB RAM, 177 GB free,
  QEMU 8.2.2 with KVM, Docker cross image `lochnair/debian-crossenv:mipsel`.

## 1. Candidate source identity

The implementation source is unchanged from SR-III:

| File | SHA-256 |
|---|---|
| `src/sr6/compat.c` | `dcd5725600d91bb622f3855f5a5fce50851135cf8a273050425de5fdbff7ccf2` |
| `src/sr6/compat.h` | `9208c875c067e3456d072f5940acf22ed740f725ab5dc6c80a3aa83651a5808d` |
| `src/sr6/init.c` | `92fdc4389888ba7458da166ce832c55dc1188ef7d24c7b129bfea828c1c735c0` |
| `src/sr6/seg6_iptunnel.c` | `f00a51b95ceca7a89d72763f770dac6f329741b1398186a835c157ba4e0524e8` |
| `src/sr6/seg6_local.c` | `aedfc1b12b8fd2e1584483bc440f62056e7a03d78d685946b16b458c8de60bff` |

## 2. Vendor MIPS tree

| Item | Value |
|---|---|
| Tree | `/home/vadim/kernel_e50_v3rc9/kernel/kernel` |
| GPL archive | `GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2` |
| GPL archive SHA-256 | `4f2ba6fd6b8655582e9090bbc1da96c656cd46841992376811a014970b149fb9` |
| Vendor `.config` SHA-256 | `c2008b1d06692eae2d1fff8ff6df07188bf47a5339ea509786113fb5566b1a52` |
| Vendor `ipv6.ko` SHA-256 | `303d9c0f84dce90a21b55471bb5ac6793b295a07de453215c073aeedb156d119` |
| Vendor `Module.symvers` SHA-256 | `b792b855a9655bd2021dcf7096405f4179aa20519574c8d06cce160e814762d3` |
| `CONFIG_IPV6` | `m` |
| `CONFIG_LWTUNNEL` / `DST_CACHE` | `y` |
| `CONFIG_IPV6_SEG6_LWTUNNEL` / HMAC | unset |
| `CONFIG_MODVERSIONS` / `MODULE_SIG` | unset |

The tree is not a git checkout; the GPL source tree is the provenance authority. The
fresh module rebuild produced the same SHA-256 as the SR-II artifact, establishing
artifact equivalence for this candidate source/compiler pair.

## 3. Fresh module builds

| Target | SHA-256 | Vermagic | Imports |
|---|---|---|---|
| vendor MIPS | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` | `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` | 41 |
| x86 legacy | `44c0e70bfdf140f1fe70a61472601698eb115961f059cfdd7bb2fde347ab97b5` | `4.14.54 SMP mod_unload` | 40 |
| x86 KASAN | `433e003b3ea5a4a05e1a6de5febbb070edab0133684eab35d7655cd4b7c5b1e5` | `4.14.54 SMP mod_unload` | 53 |
| x86 debug | `6d5465964568927c9fff26bfb3e69fe2224310473a5b8c2338d0f6b4c4d9aed4` | `4.14.54 SMP mod_unload` | 49 |
| x86 netfilter | `163523ef102073d2d9b5ad70abb48b39f7fae8affd37b5f930563cf37664cbe1` | `4.14.54 SMP mod_unload` | 40 |

The x86 legacy (`44c0e70b…`) and netfilter (`163523ef…`) hashes are byte-identical
to the prior SR-II/SR-III artifacts. The KASAN/debug hashes differ because their output
build paths and debug-info paths differ; source, vermagic, dependency and import
inventories are the binding identity. The MIPS hash is identical because its build uses
the vendor compiler and no debug-info path in the module.

## 4. Kernels

| Kernel | SHA-256 |
|---|---|
| x86 legacy `bzImage` | `595fb051e7b63e4a287c96585c93d51c9427cb93682b839d9390ea0918bf0efd` |
| KASAN `bzImage` | `8f7ed5f6067e4b5759bb2e338f89db21c5ba2ec4d5d25ab85b3692ebcdbb7d46` |
| debug `bzImage` | `586f3accd898160c8bfa383978446f6561459a2612d35a39a81641c11b8d7d30` |
| netfilter `bzImage` | `d2c57da1656998e4f7b73946b3020d3997533f12957a7504301104b0d4f76a55` |

## 5. Classification of SR-III blockers

| SR-III gate | SR-III state | SR-III-B classification |
|---|---|---|
| G6 isolation | NOT TESTED | Unexecuted work; suite exists. Execute now. |
| G5 interop | BLOCKED | Unattempted topology in SR-III; technical/implementation work. |
| G8 netfilter | BLOCKED | Kernel built; runtime tests unattempted. |
| G10 MIPS | BLOCKED | Malta build/runtime unattempted; toolchain and QEMU available. |
| G9 FRR | BLOCKED | Exact 10.7.1 MIPS package now starts zebra/staticd in Malta; SID programming remains blocked (empty SID table). |
| G7 concurrency/fault injection | NOT TESTED | Test implementation missing. |
| G3b/G12 stock-core residual | FAIL | Pre-existing vendor defect; separate from module-induced defects; no waiver. |

"BLOCKED" in SR-III-B is reserved for a demonstrated technical impediment after an
actual attempt; unattempted work is "NOT TESTED".
