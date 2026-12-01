#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build an SR-III legacy x86-64 initramfs.
#
# Inputs:
#   KERNEL_TREE  built instrumented or netfilter-capable kernel tree
#   MODULE_KO    srv6_core.ko built against KERNEL_TREE
#   CONFLICT_KO  seg6_conflict.ko built against KERNEL_TREE
#   PROFILE      functional|isolation|regression|netfilter|netfilter_only|netfilter_raw|firewall_gaps|g6|probe|lifecycle|full (default full)
#   INIT_SCRIPT  optional /init override (default test/sr-iii/init)
#   OUT          output directory
set -euo pipefail

: "${KERNEL_TREE:?set KERNEL_TREE}"
: "${MODULE_KO:?set MODULE_KO}"
: "${CONFLICT_KO:?set CONFLICT_KO}"
PROFILE="${PROFILE:-full}"
ROOT="${OUT:-$PWD/.work/sr-iii/initramfs}"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
INIT_SCRIPT="${INIT_SCRIPT:-$REPO/test/sr-iii/init}"
BUSYBOX="${BUSYBOX:-$(command -v busybox || true)}"
IP="${IP:-$(command -v ip || true)}"
[ -n "$BUSYBOX" ] || { echo "busybox not found; set BUSYBOX" >&2; exit 1; }
[ -n "$IP" ] || { echo "ip not found; set IP" >&2; exit 1; }
KREL="$(make -s -C "$KERNEL_TREE" ARCH=x86_64 kernelrelease)"

mkdir -p "$ROOT"/{bin,sbin,usr/bin,usr/sbin,lib,lib64,etc,proc,sys,dev,run,tmp,test}
mkdir -p "$ROOT/lib/modules/$KREL"

cp "$BUSYBOX" "$ROOT/bin/busybox"
for a in sh mount umount insmod rmmod lsmod dmesg poweroff reboot sleep cat echo grep \
	ps kill mkdir chmod ln timeout ping6 ping ip awk sed sort head tail wc tr; do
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

copy_module() {
	local ko="$1" name
	name="$(basename "$ko")"
	cp "$ko" "$ROOT/lib/modules/$KREL/$name"
}

# Netfilter userspace/modules are needed by the netfilter/full profiles.  The
# kernel builds xtables/nftables in, but ip6_tables/ip6table_filter are modules.
if [ "$PROFILE" = "netfilter" ] || [ "$PROFILE" = "netfilter_only" ] || [ "$PROFILE" = "netfilter_raw" ] || [ "$PROFILE" = "firewall_gaps" ] || [ "$PROFILE" = "full" ]; then
	for rel in 		net/ipv6/netfilter/nf_reject_ipv6.ko 		net/ipv6/netfilter/ip6_tables.ko 		net/ipv6/netfilter/ip6table_filter.ko 		net/ipv6/netfilter/ip6table_mangle.ko 		net/ipv6/netfilter/ip6table_raw.ko 		net/ipv6/netfilter/ip6t_REJECT.ko 		net/ipv6/netfilter/ip6t_rt.ko 		net/ipv6/netfilter/nf_tables_ipv6.ko 		net/netfilter/nf_tables_inet.ko; do
		[ -f "$KERNEL_TREE/$rel" ] && copy_module "$KERNEL_TREE/$rel"
	done
	copy_with_libs /usr/sbin/xtables-legacy-multi /usr/sbin/xtables-legacy-multi
	ln -sf xtables-legacy-multi "$ROOT/usr/sbin/ip6tables"
	ln -sf xtables-legacy-multi "$ROOT/usr/sbin/ip6tables-restore"
	ln -sf xtables-legacy-multi "$ROOT/usr/sbin/ip6tables-save"
	if [ -d /usr/lib/x86_64-linux-gnu/xtables ]; then
		mkdir -p "$ROOT/usr/lib/x86_64-linux-gnu/xtables"
		cp -a /usr/lib/x86_64-linux-gnu/xtables/. \
			"$ROOT/usr/lib/x86_64-linux-gnu/xtables/"
	fi
	if command -v nft >/dev/null 2>&1; then
		copy_with_libs "$(command -v nft)" /usr/sbin/nft
	fi
	mkdir -p "$ROOT/etc"
	cp /etc/protocols "$ROOT/etc/protocols"
	cp /etc/services "$ROOT/etc/services"
fi

copy_module "$KERNEL_TREE/net/ipv6/ipv6.ko"
copy_module "$MODULE_KO"
copy_module "$CONFLICT_KO"
ln -sf "$KREL/ipv6.ko" "$ROOT/lib/modules/ipv6.ko"
ln -sf "$KREL/srv6_core.ko" "$ROOT/lib/modules/srv6_core.ko"
ln -sf "$KREL/seg6_conflict.ko" "$ROOT/lib/modules/seg6_conflict.ko"

printf 'root:x:0:0:root:/root:/bin/sh\n' > "$ROOT/etc/passwd"
printf 'root:x:0:\n' > "$ROOT/etc/group"

cp "$INIT_SCRIPT" "$ROOT/init"
cp "$REPO/test/sr-iii/lib.sh" "$ROOT/test/lib.sh"
for f in negative lifecycle functional isolation netfilter netfilter-raw regression g6-repro rtnl-probe; do
	[ -f "$REPO/test/sr-iii/$f.sh" ] && cp "$REPO/test/sr-iii/$f.sh" "$ROOT/test/$f.sh"
done
[ -f "$REPO/test/sr-iv-b/allocation-fault.sh" ] && cp "$REPO/test/sr-iv-b/allocation-fault.sh" "$ROOT/test/allocation-fault.sh"
[ -f "$REPO/test/sr-iv-b/firewall-gaps.sh" ] && cp "$REPO/test/sr-iv-b/firewall-gaps.sh" "$ROOT/test/firewall-gaps.sh"
printf '%s\n' "$PROFILE" > "$ROOT/test/profile"

gcc -static -O2 -Wall -Wextra -o "$ROOT/test/udp6" "$REPO/test/sr-iii/tools/udp6.c"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/srv6sniff" "$REPO/test/sr-iii/tools/srv6sniff.c"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/tcp6" "$REPO/test/sr-iii/tools/tcp6.c"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/rtnlprobe" "$REPO/test/sr-iii/tools/rtnlprobe.c"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/sr6inject" "$REPO/test/sr-iii/tools/sr6inject.c"
gcc -static -O2 -Wall -Wextra -o "$ROOT/test/failnth" "$REPO/test/sr-iv-b/failnth.c"
chmod +x "$ROOT/init" "$ROOT/test/"*.sh "$ROOT/test/failnth"

INITRAMFS_OUT="$(realpath -m "$ROOT").cpio.gz"
(
	cd "$ROOT"
	find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9 > "$INITRAMFS_OUT"
)
echo "initramfs=$INITRAMFS_OUT"
sha256sum "$INITRAMFS_OUT"
