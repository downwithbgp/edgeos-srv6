#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build the SR-II legacy QEMU initramfs.
#
# Inputs (environment):
#   KERNEL_TREE   built Linux 4.14.54 tree
#   MODULE_KO     srv6_core.ko built for that tree
#   KREL          kernel release (default 4.14.54)
#   OUT           output directory (default .work/sr-ii/initramfs-a)
set -euo pipefail

: "${KERNEL_TREE:?set KERNEL_TREE}"
: "${MODULE_KO:?set MODULE_KO}"
KREL="${KREL:-4.14.54}"
ROOT="${OUT:-$PWD/.work/sr-ii/initramfs-a}"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
BUSYBOX="${BUSYBOX:-$(command -v busybox || true)}"
IP="${IP:-$(command -v ip || true)}"
[ -n "$BUSYBOX" ] || { echo "busybox not found; set BUSYBOX" >&2; exit 1; }
[ -n "$IP" ] || { echo "ip not found; set IP" >&2; exit 1; }

rm -rf "$ROOT"
mkdir -p "$ROOT"/{bin,sbin,usr/bin,usr/sbin,lib,lib64,proc,sys,dev,run,tmp,test}
mkdir -p "$ROOT/lib/modules/$KREL"

cp "$BUSYBOX" "$ROOT/bin/busybox"
for a in sh mount insmod rmmod lsmod dmesg poweroff reboot sleep cat echo grep ps kill mkdir chmod ln timeout ping6; do
	ln -sf busybox "$ROOT/bin/$a"
done

copy_with_libs() {
	local bin="$1" dest="$2"
	cp "$bin" "$ROOT$dest"
	ldd "$bin" 2>/dev/null | while read -r line; do
		case "$line" in
		*"=> "*)
			lib="${line#*=> }"
			lib="${lib%% *}"
			;;
		/*)
			lib="${line%% *}"
			;;
		*)
			continue
			;;
		esac
		[ -f "$lib" ] || continue
		mkdir -p "$ROOT$(dirname "$lib")"
		cp -L "$lib" "$ROOT$lib"
	done
}

copy_with_libs "$IP" /sbin/ip
if command -v tcpdump >/dev/null 2>&1; then
	copy_with_libs "$(command -v tcpdump)" /usr/sbin/tcpdump
fi

copy_module() {
	local ko="$1" name
	name="$(basename "$ko")"
	cp "$ko" "$ROOT/lib/modules/$KREL/$name"
}
copy_module "$KERNEL_TREE/net/ipv6/ipv6.ko"
copy_module "$MODULE_KO"
# Copy direct dependencies named by modinfo, when present.
for ko in "$KERNEL_TREE/net/ipv6/ipv6.ko" "$MODULE_KO"; do
	deps="$(modinfo -F depends "$ko" 2>/dev/null || true)"
	oldifs="$IFS"; IFS=','
	for dep in $deps; do
		[ -n "$dep" ] || continue
		found="$(find "$KERNEL_TREE" -name "$dep.ko" -print -quit 2>/dev/null || true)"
		[ -n "$found" ] && copy_module "$found"
	done
	IFS="$oldifs"
done

ln -sf "$KREL/ipv6.ko" "$ROOT/lib/modules/ipv6.ko"
ln -sf "$KREL/srv6_core.ko" "$ROOT/lib/modules/srv6_core.ko"
mkdir -p "$ROOT/etc"
printf 'root:x:0:0:root:/root:/bin/sh\ntcpdump:x:0:0:tcpdump:/nonexistent:/bin/false\n' > "$ROOT/etc/passwd"
printf 'root:x:0:\n' > "$ROOT/etc/group"
cp "$REPO/test/sr-ii/init" "$ROOT/init"
cp "$REPO/test/sr-ii/negative.sh" "$ROOT/test/negative.sh"
cp "$REPO/test/sr-ii/run.sh" "$ROOT/test/run.sh"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/udp6" "$REPO/test/sr-ii/tools/udp6.c"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/sniff6" "$REPO/test/sr-ii/tools/sniff6.c"
chmod +x "$ROOT/init" "$ROOT/test/negative.sh" "$ROOT/test/run.sh" "$ROOT/test/udp6" "$ROOT/test/sniff6"

INITRAMFS_OUT="$(realpath -m "$ROOT").cpio.gz"
(
	cd "$ROOT"
	find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9 > "$INITRAMFS_OUT"
)

echo "initramfs: $INITRAMFS_OUT"
ls -lh "$INITRAMFS_OUT"
