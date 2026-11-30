# SR-III generic MIPS32r2 Malta qualification

Status: **BLOCKED**. No SR-III Malta kernel build or runtime was performed.

## 1. What exists

- SR-II built `srv6_core.ko` against the vendor MIPS `4.14.54-UBNT` tree
  (`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`) with GCC 6.3.0
  and exact vendor vermagic.
- The host has `qemu-system-mips`/`qemu-system-mipsel` 8.2.2 installed.
- No Linux 4.14.54 Malta kernel, no Malta userspace, no Malta module and no Malta
  runtime log were produced in SR-III.

## 2. Why this is not qualification

The vendor MIPS build is a cross-build result, not a runtime result. A Malta build would
exercise a different machine, a different kernel configuration and a different ABI
surface. It would not exercise MT7621 hardware, and it must never be represented as
physical ER-X qualification.

## 3. Minimum remaining work

1. Build a separate little-endian MIPS32r2 Malta kernel from 4.14.54 with the relevant
   vendor networking configuration.
2. Build `srv6_core.ko` against the Malta tree’s own `Module.symvers` and vermagic.
3. Build a reproducible minimal MIPS userspace with net namespaces and rtnetlink.
4. Run the applicable functional, negative and lifecycle fixtures.
5. Record unaligned-access, structure-layout, integer-width, byte-order, netlink
   alignment and checksum differences from the vendor target.

G10 remains BLOCKED. The MT7621 physical runtime remains separately blocked and
unauthorized.
