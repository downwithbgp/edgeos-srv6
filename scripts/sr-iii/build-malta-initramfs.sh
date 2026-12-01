#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build the SR-III-C generic MIPS Malta initramfs.
#
# Inputs:
#   MALTA_TREE      Malta kernel build tree (for ipv6.ko and vermagic)
#   MODULE_KO       srv6_core.ko built against MALTA_TREE
#   BUSYBOX         statically linked MIPS BusyBox
#   IPROUTE2_IP     statically linked MIPS ip binary
#   MIPS_TOOLS_DIR  directory containing udp6, tcp6, srv6sniff, rtnlprobe
#   OUT             output directory
#   INIT_SCRIPT     optional /init override (default test/sr-iii-malta/init)
#   EXTRA_MODULES   optional additional .ko files copied to /lib/modules
#   EXTRA_TEST_FILES optional additional files copied to /test
set -euo pipefail

: "${MALTA_TREE:?set MALTA_TREE}"
: "${MODULE_KO:?set MODULE_KO}"
: "${BUSYBOX:?set BUSYBOX}"
: "${IPROUTE2_IP:?set IPROUTE2_IP}"
: "${MIPS_TOOLS_DIR:?set MIPS_TOOLS_DIR}"
OUT="${OUT:-$PWD/.work/sr-iii-c/malta-root}"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
INIT_SCRIPT="${INIT_SCRIPT:-$REPO/test/sr-iii-malta/init}"
EXTRA_MODULES="${EXTRA_MODULES:-}"
EXTRA_TEST_FILES="${EXTRA_TEST_FILES:-}"
KREL="$(make -s -C "$MALTA_TREE" ARCH=mips kernelrelease)"

rm -rf "$OUT"
mkdir -p "$OUT"/{bin,sbin,lib/modules,etc,proc,sys,dev,run,tmp,test}
cp "$BUSYBOX" "$OUT/bin/busybox"
for a in sh mount umount insmod rmmod lsmod dmesg poweroff reboot sleep cat echo \
	grep ps kill mkdir chmod ln timeout ping6 ping awk sed sort head tail wc \
	tr uname; do
	ln -sf busybox "$OUT/bin/$a"
done
cp "$IPROUTE2_IP" "$OUT/sbin/ip"
cp "$MALTA_TREE/net/ipv6/ipv6.ko" "$OUT/lib/modules/ipv6.ko"
cp "$MODULE_KO" "$OUT/lib/modules/srv6_core.ko"
for ko in $EXTRA_MODULES; do
	cp "$ko" "$OUT/lib/modules/$(basename "$ko")"
done
for tool in udp6 tcp6 srv6sniff rtnlprobe; do
	cp "$MIPS_TOOLS_DIR/$tool" "$OUT/test/$tool"
done
for f in $EXTRA_TEST_FILES; do
	cp "$f" "$OUT/test/$(basename "$f")"
done
cp "$INIT_SCRIPT" "$OUT/init"
printf 'root:x:0:0:root:/root:/bin/sh\n' > "$OUT/etc/passwd"
printf 'root:x:0:\n' > "$OUT/etc/group"
chmod +x "$OUT/init" "$OUT/test/"*
(
	cd "$OUT"
	find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9
) > "$OUT.cpio.gz"
echo "malta_initramfs=$OUT.cpio.gz"
sha256sum "$OUT.cpio.gz" "$OUT/lib/modules/ipv6.ko" "$OUT/lib/modules/srv6_core.ko"
echo "kernelrelease=$KREL"
