# Out-of-tree SRv6 data-plane probe

This is research evidence for Phase SR-I, not a production module. It compiles the
vendor 4.14.54 `seg6_iptunnel.c` and `seg6_local.c` as one out-of-tree module against a
reconstructed EdgeOS 3.0.1 kernel tree.

## Why the shims exist

The stock `ipv6.ko` exposes the SRv6 control plane (`seg6.c`) but not the data plane. The
two data-plane files import two functions that are global in `ipv6.ko` but not exported:

- `seg6_validate_srh()` — `net/ipv6/seg6.c`
- `ip6_route_input()` — `net/ipv6/route.c`

`compat.c` carries source-equivalent local copies, renamed to `srv6_validate_srh()` and
`srv6_route_input()` so the module does not define symbols with the same names as the
kernel. `init.c` registers and unregisters the two lwtunnel encap operation sets; the
in-tree `seg6_init()` does not do this when `CONFIG_IPV6_SEG6_LWTUNNEL=n`.

## Build

From a prepared kernel tree:

```sh
export SR_I_KERNEL_TREE=/path/to/kernel_e50
export SR_I_WORKDIR=/path/to/work
scripts/research/build-probe.sh
```

The script:

1. copies the vendor `seg6_iptunnel.c` and `seg6_local.c`;
2. builds a baseline module (expected: two modpost warnings);
3. copies this directory's `compat.c`, `compat.h`, `init.c` and `Makefile`;
4. applies `#include "compat.h"` and renames the two calls;
5. builds the shimmed module and asserts no modpost warnings.

Manual equivalent:

```sh
cp "$KERNEL_TREE/net/ipv6/seg6_iptunnel.c" .
cp "$KERNEL_TREE/net/ipv6/seg6_local.c" .
cp /path/to/research/probes/sr6-module/{Makefile,compat.c,compat.h,init.c} .
sed -i '1i #include "compat.h"' seg6_iptunnel.c seg6_local.c
sed -i 's/ip6_route_input(skb)/srv6_route_input(skb)/' seg6_iptunnel.c
sed -i 's/seg6_validate_srh(/srv6_validate_srh(/g' seg6_iptunnel.c seg6_local.c
make -C "$KERNEL_TREE" M="$PWD" ARCH=mips CROSS_COMPILE=mipsel-linux-gnu- modules
```

## Result

Baseline: 2 expected unresolved symbols. Shimmed: 0 unresolved, 39 imports (5 from
stock `ipv6.ko`, 34 from stock vmlinux), `depends: ipv6`, vermagic
`4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.

## Constraints

- Do not load this module on the ER-X; that is outside Phase SR-I.
- The shims are source copies, not symbol-address hacks. The module is GPL-2.0.
- The probe does not implement the mandatory security backports; it is a link/ABI
  feasibility artifact. See `docs/research/srv6-security-and-standards-gap.md`.
