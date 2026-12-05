# Phase SR-II implementation report

Status: isolated implementation and qualification. **Not production-ready.**
Branch: `sr-ii/hardened-standalone-module` (from SR-I `074e63b`).

## 1. What was implemented

`src/sr6/` contains a standalone GPL-2.0 module (`srv6_core.ko`) built from the vendor
`seg6_iptunnel.c` and `seg6_local.c` plus:

- `compat.c` / `compat.h` — local, renamed copies of the non-exported
  `seg6_validate_srh()` and `ip6_route_input()` functions.
- `init.c` — transactional registration: `seg6_iptunnel_init()` then
  `seg6_local_init()`; rollback of the first on failure; reverse-order exit.
- `Makefile` — standard kbuild out-of-tree module.

The module uses only the standard lwtunnel registration API and the stock Linux SRv6
rtnetlink UAPI. It does not modify `ipv6.ko`, does not discover symbol addresses, does not
force-load, and does not bypass ABI checks. Ownership is `THIS_MODULE`.

## 2. Backports carried in the module

Implemented (see the ledger for commit IDs and dispositions):

- SRH length check before fixed fields; RFC 8754 reduced/non-reduced validation.
- `segments_left == 0` handling via `IP6_FH_F_SKIP_RH`.
- Writable-data check before SRH/DA modification.
- IPv4 and IPv6 decapsulation control-block reset with interface preservation.
- Exact nexthop attribute lengths for `SEG6_LOCAL_NH4` / `NH6`.
- IPv6 payload-length/checksum ordering in encap/inline.
- skb release on `skb_cow_head()` failure in the input path.
- BH-disabled `dst_cache` access.
- Separate input/output `dst_cache` instances; loop guards; `skb_dst_force()` on input.
- End.DX4 inner IPv4 IHL/transport-header validation.
- Module init/exit registration and rollback.

Not carried or not applicable: the stock `seg6.c` core fixes (Strategy A cannot patch
them), HMAC fixes (HMAC is off and key installation is compiled out of stock `seg6.c`),
netfilter-hook series (not backported), End.DT4/DT46/VRF, and newer uSID/flavour support.
See `security-backport-ledger.md` and the gate table.

## 3. Build results

| Target | Result |
|---|---|
| MIPS `4.14.54-UBNT` vendor tree, GCC 6.3.0 | `srv6_core.ko` builds with no modpost warnings; 41 imports, all exported; vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| x86-64 Linux 4.14.54 reference, GCC 13.3.0 | builds; 40 imports, all resolved; vermagic `4.14.54 SMP mod_unload` |
| MIPS module SHA-256 | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` |
| x86 module SHA-256 | `44c0e70bfdf140f1fe70a61472601698eb115961f059cfdd7bb2fde347ab97b5` |
| x86 `bzImage` SHA-256 | `595fb051e7b63e4a287c96585c93d51c9427cb93682b839d9390ea0918bf0efd` |
| x86 config SHA-256 | `b40cbb274298672ddd663c7354fbe231f5a4a39830a41e366841911e19bdaf09` |
| initramfs SHA-256 | `33aba2973be35bc6a5ea43ffcb6038eeac7280187745f4d0b503caf6d526584e` |

The MIPS build is a build/ABI result, not MIPS runtime qualification. The x86 kernel is a
semantic reference, not the EdgeOS target.

## 4. Runtime result (legacy environment A)

QEMU/KVM guest, Linux 4.14.54 x86-64, minimal config with `IPV6=m`,
`IPV6_SEG6_LWTUNNEL=n`, `LWTUNNEL=y`, `DST_CACHE=y`, `MODVERSIONS=n`,
`MODULE_SIG=n`, `MODULE_UNLOAD=y`, namespaces, veth and file locking.

**SR-II legacy suite: 19 PASS, 0 FAIL, 0 SKIP** (`qemu-a-15.log`).

Covered:

- Stock negative controls: `seg6local` and `seg6` route installation rejected before the
  module (`lwt encapsulation type not supported`).
- Duplicate module registration rejected.
- Native IPv6 forwarding control.
- `End.DT6` SID installation and encapsulated UDP delivery through an SRH.
- Captured outer packet: next header 43, SRH type 4, segment `2001:db8:100::1`.
- Route lookup reflects `seg6` encapsulation.
- Installation-only smoke tests for End, End.X, End.T, End.DX6 and End.DX4.
- Table isolation: table 200 `unreachable` did not fall back to table 100.
- Module refcount: `rmmod` refused while SRv6 routes existed; succeeded after cleanup.
- Repeated load/unload; route-replacement stress loop.

The suite does **not** establish forwarding qualification for End, End.X, End.T, End.DX6
or End.DX4 (installation only), and does not cover End.DX2, End.B6, multi-segment chains,
PMTUD, hop-limit/traffic-class behavior, ICMPv6 errors, netfilter, FRR, modern-Linux
interoperability or MIPS runtime.

## 5. Scope and constraints

All work is off-device on Jayne. No production-router access, module load on hardware,
firmware change, tag, release or remote repository. The existing `edgeos-vxlan` and
`edgeos-ipv6-sadr` repositories were not modified.
