# Hardened standalone SRv6 module source

This directory contains the SR-II Strategy-A module. It is derived from the vendor
EdgeOS 3.0.1 GPL source:

- `seg6_iptunnel.c`, `seg6_local.c` — base: Linux 4.14.54 `net/ipv6/` as shipped in
  `GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2`.
- `compat.c`, `compat.h` — local renamed copies of the non-exported
  `seg6_validate_srh()` and `ip6_route_input()` functions, plus the SRH validator
  backports.
- `init.c` — transactional lwtunnel registration/rollback.
- `Makefile` — out-of-tree kbuild.

All files are GPL-2.0. The upstream copyright and author headers are retained in the
source files. Per-commit dispositions are in
`docs/phase-sr-ii/security-backport-ledger.md`.

Build:

```sh
KERNEL_TREE=/path/to/kernel OUT=/path/to/build \
  scripts/sr-ii/build-module.sh
```

The module does not modify `ipv6.ko`, does not resolve symbol addresses dynamically, and
does not force-load or bypass ABI checks.
