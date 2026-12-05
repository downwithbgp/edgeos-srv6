#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Assemble the SR-IV-B B1 Malta FRR runtime root from the vendor FRR root,
# the Malta kernel and srv6_core module, the static MIPS BusyBox/ip and the
# committed B1 configs/init.  The resulting root is consumed by the B1 runner
# and by run-malta-frr-sid.sh.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
FRR_ROOT="${FRR_ROOT:-$REPO/.work/sr-iii-b/frr-root}"
MALTA_TREE="${MALTA_TREE:-$REPO/.work/sr-iii-b/linux-malta}"
MODULE_KO="${MODULE_KO:-$REPO/.work/sr-iv-b/module-malta/srv6_core.ko}"
BUSYBOX="${BUSYBOX:-$REPO/.work/sr-iii-c/malta-root/bin/busybox}"
IP="${IP:-$REPO/.work/sr-iii-c/malta-root/sbin/ip}"
CONF="${CONF:-$REPO/manifests/sr-iv-b/evidence/frr-runtime}"
OUT="${OUT:-$REPO/.work/sr-iv-b/malta-frr-runtime}"

for f in "$FRR_ROOT/usr/lib/edgeos-frr/10.7.1/bin/mgmtd" \
	"$MALTA_TREE/net/ipv6/ipv6.ko" "$MODULE_KO" "$BUSYBOX" "$IP" \
	"$CONF/init" "$CONF/frr.conf" "$CONF/mgmtd.conf" "$CONF/staticd.conf" \
	"$CONF/vtysh.conf" "$CONF/zebra.conf"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done

# Never let OUT coincide with a source root.
out_real="$(realpath -m "$OUT")"
for src in "$FRR_ROOT" "$CONF" "$MALTA_TREE"; do
	[ "$out_real" = "$(realpath -m "$src")" ] && {
		echo "OUT must not be a source root: $OUT" >&2
		exit 1
	}
done

rm -rf "$OUT"
mkdir -p "$OUT"/{bin,sbin,lib,etc/frr,run/edgeos-frr/frr,run/edgeos-frr/lib/frr,var/log,tmp,proc,sys,dev}
cp -a "$FRR_ROOT/." "$OUT/"
cp "$BUSYBOX" "$OUT/bin/busybox"
for a in sh cat echo grep head tail tr awk sed sort wc ps kill mkdir chmod ln \
	timeout find ls dmesg insmod rmmod lsmod mount umount poweroff reboot sleep \
	ping ping6 uname ip; do
	ln -sf busybox "$OUT/bin/$a"
done
cp "$IP" "$OUT/sbin/ip"
mkdir -p "$OUT/lib/modules"
cp "$MALTA_TREE/net/ipv6/ipv6.ko" "$OUT/lib/modules/ipv6.ko"
cp "$MODULE_KO" "$OUT/lib/modules/srv6_core.ko"
cp "$CONF"/*.conf "$OUT/etc/frr/"
cp "$CONF/init" "$OUT/init"
chmod +x "$OUT/init"

(
	cd "$OUT"
	find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9
) > "$OUT.cpio.gz"

echo "malta_frr_runtime=$OUT"
sha256sum "$OUT/init" "$OUT/lib/modules/ipv6.ko" \
	"$OUT/lib/modules/srv6_core.ko" "$OUT.cpio.gz"
