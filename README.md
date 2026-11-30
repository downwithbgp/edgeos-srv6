# edgeos-srv6

Phase **SR-I** — source-level feasibility and kernel ABI qualification for adding native
SRv6 to Ubiquiti EdgeOS 3.0.1 on the MediaTek MT7621 (EdgeRouter X / ER-e50).

**Status:** research complete; architecture decision gate. No production-router access,
no module loading on hardware, no firmware changes. The recommended strategy is
**conditional Strategy A** (independent GPL module), with Strategy B as fallback; see
[`docs/architecture/ADR-0001-srv6-implementation-strategy.md`](docs/architecture/ADR-0001-srv6-implementation-strategy.md).

## Key findings

- The stock firmware runs Linux `4.14.54-UBNT` and ships `ipv6.ko` with the SRv6
  **control plane** (`seg6.c`, `SEG6` generic netlink, per-netns tunnel source) but not
  the **data plane** (`seg6_iptunnel.c`, `seg6_local.c`). `CONFIG_IPV6_SEG6_LWTUNNEL=n`.
- The stock `ipv6.ko` is section-identical (`.text`, `.rodata`, `.data`, `.init.text`,
  `.modinfo`, `__ksymtab`, `__ksymtab_strings`) to a rebuild from the official GPL source
  and vendor defconfig. The whole-file hash differs only because of `.symtab` ordering.
- The ABI is name-based: `CONFIG_MODVERSIONS=n`, `CONFIG_MODULE_SIG=n`,
  `CONFIG_MODULE_UNLOAD=y`, vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.
- Building the vendor `seg6_iptunnel.c` + `seg6_local.c` as an out-of-tree module leaves
  exactly two unresolved symbols (`seg6_validate_srh`, `ip6_route_input`), both
  non-exported functions in `ipv6.ko`. Two small source-equivalent local shims yield zero
  unresolved symbols and 39 exported imports. See
  [`docs/research/symbol-dependency-matrix.md`](docs/research/symbol-dependency-matrix.md).
- The stock kernel has no VRF (`NET_L3_MASTER_DEV=n`), no `End.DT46` /
  `SEG6_LOCAL_VRFTABLE`, no SRv6 netfilter hooks, no HMAC, and only nine RFC 8986
  behaviours. Modern FRR VRF-aware SRv6 is therefore out of scope for A/B; table-based
  `uDT6` is the only candidate. See
  [`docs/research/srv6-security-and-standards-gap.md`](docs/research/srv6-security-and-standards-gap.md).

## Layout

```
docs/research/       capability, provenance, config, symbol, security reports
docs/architecture/   ADR-0001
docs/research/evidence/  compact command/hash records
manifests/           target/artifact/config/symbol/fix/FRR manifests
research/probes/     out-of-tree SRv6 link-feasibility probe
scripts/research/    reproducible off-device research scripts
spec/sr-i/           requirements, design, task ledger
```

## Reproduce

The scripts fetch public artifacts, extract the firmware/rootfs, verify hashes, compare
the stock and rebuilt `ipv6.ko`, build the probe, and classify imports. A prepared vendor
kernel tree is required for the build/compare steps:

```sh
export SR_I_KERNEL_TREE=/path/to/kernel_e50      # built 4.14.54-UBNT tree
export SR_I_GPL_ARCHIVE=/path/to/GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2
export SR_I_WORKDIR="$PWD/.work"
scripts/research/run-all.sh
```

`SR_I_GPL_ARCHIVE` is optional for the firmware/ABI checks but required for the full
source comparison. To rebuild the kernel from the committed config and GPL source,
run `scripts/research/build-kernel.sh` (heavy), then point
`SR_I_REBUILT_IPV6_KO` at its output for `verify-provenance.sh`. The committed config is
`research/kernel-config/4.14.54-UBNT.config`; the vendor defconfig is
`research/kernel-config/ubnt_er_e50_defconfig`. The cross build uses
`lochnair/debian-crossenv:mipsel` (GCC 6.3.0). All work stays in `$SR_I_WORKDIR`; no
router command, module load or firmware flash is performed.

`make check` validates the manifests, Python syntax and shell syntax without network or
Docker.

## Constraints

This phase is deliberately off-device. Do not load the probe on the ER-X, do not replace
`ipv6.ko`, do not flash firmware, and do not use symbol-address hacks or forced module
loading. The next phase must qualify the hardened module in an isolated test kernel
before any authorized hardware work.
