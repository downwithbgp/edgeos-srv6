#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build the H7 legacy reference runtime: Malta 4.14.54 + the Malta-vermagic
# srv6_core build + FRR 10.7.1 + Perl 5.24 + ip6tables + the native
# reconciler, with an optional embedded scenario.
#
# Inputs are the existing SR-IV-B/H6 work products under .work (never
# modified).  The output is a disposable initramfs; nothing here touches
# physical hardware or production state.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
V="${VENDOR_ROOT:-$REPO/.work/h3/extracted/rootfs}"
BASE="${BASE_RUNTIME:-$REPO/.work/sr-iv-b/malta-frr-runtime}"
KERNEL_TREE="${KERNEL_TREE:-$REPO/.work/sr-iii-b/linux-malta}"
DUMMY_KO="${DUMMY_KO:-$REPO/.work/sr-iv-b/malta-frr-sid/lib/modules/dummy.ko}"
OUT="${OUT:-$REPO/.work/h7/malta-h7}"
INIT="${INIT:-$REPO/scripts/h7/malta-init.sh}"
SCENARIO="${SCENARIO:-}"

for f in "$V/usr/bin/perl5.24.1" "$V/lib/libxtables.so.10" \
	"$BASE/lib/modules/ipv6.ko" "$BASE/lib/modules/srv6_core.ko" \
	"$KERNEL_TREE/net/ipv6/netfilter/ip6_tables.ko" "$DUMMY_KO" \
	"$INIT" "$REPO/src/h6/vyatta-srv6"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done

rm -rf "$OUT"
cp -a "$BASE" "$OUT"

# Perl 5.24 (mipsel) from the vendor EdgeOS rootfs (the reconciler runtime).
mkdir -p "$OUT/usr/bin" "$OUT/usr/lib/mipsel-linux-gnu/perl" "$OUT/usr/share/perl"
cp "$V/usr/bin/perl5.24.1" "$OUT/usr/bin/"
ln -sf perl5.24.1 "$OUT/usr/bin/perl"
cp -a "$V"/usr/lib/mipsel-linux-gnu/libperl.so.5.24* "$OUT/usr/lib/mipsel-linux-gnu/"
cp -a "$V"/usr/lib/mipsel-linux-gnu/perl/5.24.1 "$OUT/usr/lib/mipsel-linux-gnu/perl/"
ln -sf 5.24.1 "$OUT/usr/lib/mipsel-linux-gnu/perl/5.24"
cp -a "$V"/usr/share/perl/5.24.1 "$OUT/usr/share/perl/"
ln -sf 5.24.1 "$OUT/usr/share/perl/5.24"
cp -a "$V"/usr/share/perl5 "$OUT/usr/share/"

# ip6tables and its xtables extensions.
cp "$V/sbin/xtables-multi" "$OUT/sbin/"
ln -sf xtables-multi "$OUT/sbin/ip6tables"
ln -sf xtables-multi "$OUT/sbin/iptables"
cp -a "$V"/lib/libip4tc.so.0* "$V"/lib/libip6tc.so.0* \
	"$V"/lib/libxtables.so.10* "$OUT/lib/"
cp -a "$V/lib/xtables" "$OUT/lib/xtables"

# Netfilter modules from the matching Malta kernel tree build (the runtime's
# own ipv6/srv6_core builds are kept; other trees carry different vermagic).
for m in x_tables xt_limit xt_comment; do
	cp "$KERNEL_TREE/net/netfilter/$m.ko" "$OUT/lib/modules/"
done
for m in ip6_tables ip6table_mangle ip6table_filter ip6table_raw \
	nf_reject_ipv6 ip6t_REJECT ip6t_rt ip6t_ipv6header ip6t_hbh ip6t_frag; do
	cp "$KERNEL_TREE/net/ipv6/netfilter/$m.ko" "$OUT/lib/modules/"
done
cp "$DUMMY_KO" "$OUT/lib/modules/"
mkdir -p "$OUT/test"
cp "$REPO/.work/sr-iv-b/malta-frr-sid/test/udp6" "$OUT/test/udp6"
cp "$REPO"/scripts/h7/helpers/*.sh "$OUT/test/"

# Native product: the exact 0.1.8 reconciler plus the vendor identity file
# it validates.
mkdir -p "$OUT/opt/vyatta/sbin" "$OUT/etc"
cp "$REPO/src/h6/vyatta-srv6" "$OUT/opt/vyatta/sbin/vyatta-srv6"
chmod +x "$OUT/opt/vyatta/sbin/vyatta-srv6"
printf 'EdgeRouter.ER-e50.v3.0.1.5862409.20251203\n' > "$OUT/etc/version"
: > "$OUT/etc/frr/bgpd.conf"

if [ -n "$SCENARIO" ]; then
	[ -f "$SCENARIO" ] || { echo "missing scenario: $SCENARIO" >&2; exit 1; }
	cp "$SCENARIO" "$OUT/scenario.sh"
	chmod +x "$OUT/scenario.sh"
fi

cp "$INIT" "$OUT/init"
chmod +x "$OUT/init"

(cd "$OUT" && find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9) \
	> "$OUT.cpio.gz"
echo "runtime=$OUT.cpio.gz"
sha256sum "$OUT.cpio.gz" "$OUT/lib/modules/srv6_core.ko"
