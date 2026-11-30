# SR-II architecture-specific validation

Status: build-level MIPS validation only; MIPS runtime is **BLOCKED**.

## 1. MIPS build

- Kernel tree: vendor EdgeOS 3.0.1 GPL source, Linux `4.14.54-UBNT`.
- Toolchain: `mipsel-linux-gnu-gcc 6.3.0 20170516` in
  `lochnair/debian-crossenv:mipsel`.
- Result: `srv6_core.ko` built with no modpost warnings.
- Vermagic: `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.
- Imports: 41, all present in the vendor `Module.symvers`; 28 `EXPORT_SYMBOL` +
  8 `EXPORT_SYMBOL_GPL` from vmlinux, 1 + 4 from `ipv6.ko`.
- SHA-256: `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.

This establishes that the hardened source compiles for the target ABI. It does not
establish runtime correctness on MT7621.

## 2. MIPS runtime

**BLOCKED.** Reasons:

- QEMU does not provide an MT7621/ER-X machine model.
- The vendor `4.14.54-UBNT` kernel image is built for MT7621 and is not a Malta/QEMU
  board image.
- Loading the module on the physical ER-X is prohibited in this phase.

A generic MIPS Malta build could exercise endianness/alignment and generic MIPS code
generation, but it would not be MT7621 or EdgeOS qualification. It is proposed for the
next phase, clearly labelled as generic MIPS.

## 3. What the x86 result does and does not prove

The x86 guest proves the module's generic Linux behaviour for the recorded topology and
configuration. It does **not** prove:

- MIPS alignment/byte-order behaviour at runtime.
- MT7621 driver/HNAT/packet-path interactions.
- The vendor kernel's exact runtime behavior.
- Production-router safety.

## 4. Next phase

1. Build a MIPS Malta reference kernel with the same SRv6/backport code and run QEMU
   `qemu-system-mipsel -M malta` (generic MIPS only).
2. Keep the MT7621 hardware gate separate and explicitly authorized.
3. Add MIPS-specific tests for unaligned SRH/attribute access and endianness constants.
