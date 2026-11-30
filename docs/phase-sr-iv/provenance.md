# SR-IV source and license provenance

This record covers every upstream source, copied implementation file, generated artifact
and external runtime component referenced by the repository. Vendor firmware and vendor
source archives are **not** redistributed.

## 1. Repository licensing

| Path | License | Origin |
|---|---|---|
| `src/sr6/seg6_iptunnel.c` | `GPL-2.0` | Linux v4.14.54 `net/ipv6/seg6_iptunnel.c`; original copyright header retained |
| `src/sr6/seg6_local.c` | `GPL-2.0` | Linux v4.14.54 `net/ipv6/seg6_local.c`; original copyright header retained |
| `src/sr6/compat.c`, `compat.h`, `init.c`, `Makefile` | `GPL-2.0` | original standalone-module work |
| `research/probes/sr6-module/*` | `GPL-2.0` | original feasibility probe |
| `scripts/research/*`, `scripts/ci/*` | `MIT` | original research and publication automation |
| `scripts/sr-ii/*`, `scripts/sr-iii/*` | `GPL-2.0` | original build/test automation (per-file identifier) |
| `test/*` | `GPL-2.0` | original fixtures and tools (per-file identifier) |
| `research/kernel-config/ubnt_er_e50_defconfig` | `GPL-2.0` | extracted from the Ubiquiti GPL archive |
| `research/kernel-config/4.14.54-UBNT.config` | `GPL-2.0` | generated from the vendor defconfig plus `CONFIG_VXLAN=m` |
| Documentation and manifest prose without an identifier | `MIT` | original prose; quoted upstream text keeps its own license |

`LICENSES/GPL-2.0.txt` and `LICENSES/MIT.txt` hold the full texts. Per-file SPDX
identifiers govern. The current inventory is 43 `GPL-2.0` files (41 SPDX identifiers plus
the two copied Linux files with their original headers) and 15 `MIT` files.

## 2. Upstream artifacts (not redistributed)

| Artifact | Source | SHA-256 | Size |
|---|---|---|---|
| `ER-e50.v3.0.1.5862409.tar` | `https://dl.ui.com/firmwares/edgemax/3.0.1/ER-e50.v3.0.1.5862409.tar` | `e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d` | 73,891,840 |
| `GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2` | Ubiquiti GPL drop | `4f2ba6fd6b8655582e9090bbc1da96c656cd46841992376811a014970b149fb9` | 876,461,050 |
| `kernel_5753457-g001c7c22e530.tgz` | inside the GPL archive | `5c190663fadd93b54fa3322f64d2cc5f1b83f3282f162474ace5c7c11e8b80a7` | 156,972,245 |
| `linux-4.14.54.tar.xz` | `https://cdn.kernel.org/pub/linux/kernel/v4.x/linux-4.14.54.tar.xz` | `451642ac28c539a91072f1fb83b1c061d6d44df870ddf5562400ade5e1c4b6c6` | 100,945,868 |

The copied SRv6 files are byte-identical between the vendor GPL drop, the vendor kernel
mirror and upstream v4.14.54:

| File | SHA-256 |
|---|---|
| `net/ipv6/seg6_iptunnel.c` | `15fc150bb05e38e9e9ba0e3570117a170228d59f42fc4a98f81041d4bf83b060` |
| `net/ipv6/seg6_local.c` | `f5f442dcb43b10768679dca2513a7e8664057f16fb02ab6bc687bd78978af4a7` |

The vendor kernel source archive is GPL-2.0. It is a source drop that predates the final
firmware build (`5753457` vs `5862409`), so source-to-firmware equivalence is a qualified
research result, not an assumption. The full audit is in
`docs/research/vendor-source-provenance.md`.

## 3. Build inputs

| Component | Identity | License |
|---|---|---|
| Cross toolchain | `mipsel-linux-gnu-gcc (Debian 6.3.0-18) 6.3.0 20170516` | GPL-3.0-or-later with GCC runtime exception |
| Build container | `lochnair/debian-crossenv:mipsel@sha256:91cbaa3d5fbacdc69c848a5b9e5b66c38204f94fad3fb65746a09e473af5bc40` | Debian container licenses |
| Vendor kernel mirror | `Lochnair/kernel_e50` at `3df72f1526676aa5d9b4013048ed06a7dac2accb` | GPL-2.0 |
| BusyBox | external build artifact, not tracked | GPL-2.0 |
| iproute2 | external build artifact, not tracked | GPL-2.0 |

## 4. FRR 10.7.1

FRR is used as an external runtime artifact and is not vendored. Its composite inventory
records:

| Component | License |
|---|---|
| FRRouting 10.7.1 | `GPL-2.0-or-later` (composite; individual files vary) |
| libyang 3.13.6 | `BSD-3-Clause` |
| json-c 0.12.1 | `MIT` |
| pcre2 10.42 | `BSD-3-Clause` |
| ncurses 6.4 | MIT-style ncurses license |
| readline 8.2 | `GPL-3.0-or-later` |
| Target libc/libgcc | LGPL-2.1-or-later / GCC runtime exception, not redistributed |

The runtime artifact's corresponding-source archive and license inventory are kept outside
this repository. No FRR source is modified or redistributed by this project.

## 5. Upstream patch provenance

SR-II/SR-III fixes are local source changes in `src/sr6/`, tracked in
`manifests/sr-ii/backports.csv`, `manifests/sr-iii/backports.csv`,
`manifests/srv6-fix-inventory.csv` and `manifests/symbol-dependencies.csv`. No patch is
applied to another project repository, to the vendor tree used for qualification, or
submitted upstream.

`edgeos-vxlan` contributed engineering conventions only; no source file is copied from it.
`edgeos-ipv6-sadr` is not modified.
