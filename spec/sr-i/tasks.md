# Phase SR-I tasks

Status legend: `[x]` done with evidence in this repository, `[ ]` pending, `[~]` blocked.

## A. Artifact and provenance verification

- [x] A1 Download the official `ER-e50.v3.0.1.5862409.tar`; verify SHA-256
  `e3d3fe...`.
- [x] A2 Extract the rootfs and hash stock
  `lib/modules/4.14.54-UBNT/kernel/net/ipv6/ipv6.ko` (`0582c078...`).
- [x] A3 Verify the Ubiquiti GPL archive SHA-256 (`4f2ba6...`) and extract
  `source/kernel_5753457-g001c7c22e530.tgz` (`5c1906...`).
- [x] A4 Verify the kernel source files are byte-identical to upstream Linux v4.14.54
  for `seg6*.c`, `include/net/seg6.h`, `include/uapi/linux/seg6_local.h`,
  `net/core/lwtunnel.c` and `include/net/lwtunnel.h`.
- [x] A5 Extract the vendor `arch/mips/configs/ubnt_er_e50_defconfig` and compare its
  relevant options with the reconstructed build `.config`.
- [x] A6 Rebuild `ipv6.ko` with the vendor source/config and GCC 6.3.0; compare
  `.text`, `.rodata`, `.data`, `.init.text`, `.modinfo`, `__ksymtab` and
  `__ksymtab_strings` with stock.
- [x] A7 Compare the stock and rebuilt `ipv6.ko` symbol tables; explain the whole-file
  hash difference.
- [x] A8 Reconstruct the stock vmlinux exported-symbol string blob and compare it with
  the rebuilt kernel.

## B. Configuration and ABI inventory

- [x] B1 Produce the config matrix with evidence class for each relevant option.
- [x] B2 Recover the stock `ipv6.ko` export and import lists.
- [x] B3 Confirm `MODVERSIONS` is off (no `__crc_*`), `MODULE_SIG` is off (no
  signature section), and `MODULE_UNLOAD` is on (vermagic).
- [x] B4 Build the baseline out-of-tree `seg6_iptunnel.c` + `seg6_local.c` probe;
  capture the two unresolved symbols.
- [x] B5 Build the shimmed/renamed probe; prove zero unresolved symbols and exact
  vermagic.
- [x] B6 Classify every probe import as exported by stock `ipv6.ko` or stock vmlinux.

## C. Strategy and risk analysis

- [x] C1 Analyse module ownership and lwtunnel reference counting.
- [x] C2 Analyse initialization/teardown order against the 4.14.54 `seg6_init` /
  `seg6_exit` code and the 2024 fixes.
- [x] C3 Analyse namespace isolation and pernet data lifetime.
- [x] C4 Compare Strategy A / B / C on blast radius, lifecycle, security and
  reversibility.
- [x] C5 Assess the two non-exported symbols and the shim approach; state residual
  divergence risk.
- [x] C6 Decide the recommended strategy and the fallback gates.

## D. Security, standards and FRR

- [x] D1 Enumerate post-v4.14.54 SRv6 commits and CVEs that affect the vendor code.
- [x] D2 Classify reachability for stock, Strategy A and Strategy B; separate
  core-only from data-plane fixes.
- [x] D3 Map RFC 8754 SRH processing compliance gaps.
- [x] D4 Map RFC 8986 endpoint behaviours and flavours supported/missing.
- [x] D5 Record the missing netfilter integration and its firewall consequence.
- [x] D6 Record the absence of VRF (`NET_L3_MASTER_DEV` off) and of
  `SEG6_LOCAL_VRFTABLE` / `End.DT46`.
- [x] D7 Inspect FRR 10.7.1 netlink encoding for `End.DT6` and `End.DT46`; state the
  interop boundary.

## E. Deliverables and validation

- [x] E1 Write the six required documents and the ADR.
- [x] E2 Write target/artifact/config/symbol/CVE manifests.
- [x] E3 Write reproducible research scripts and the out-of-tree probe sources.
- [x] E4 Run the repository checks (syntax, manifest consistency, no binary blobs).
- [x] E5 Independent review of the spec and final diff; resolve findings.
- [x] E6 Commit locally; no remote, no release.

## F. Next phase (proposed, not executed)

- [ ] F1 Produce a hardened Strategy-A module with renamed shims and the selected
  backports.
- [ ] F2 Build an isolated x86_64 4.14.54 test kernel with the same relevant config and
  exercise load/unload, route lifecycle, netns and refcount behaviour in QEMU/KVM.
- [ ] F3 Exercise FRR 10.7.1 `uDT6` table-based programming; record `uDT46`/VRF as
  unsupported unless the kernel is rebuilt.
- [ ] F4 Run malformed-SRH/attribute and teardown stress tests.
- [ ] F5 Decide whether to keep Strategy A, fall back to B, or stop.
