#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build a fresh instrumented Linux 4.14.54 x86-64 kernel from the SR-II base config.
#
# Usage:
#   scripts/sr-iii/build-instrumented-kernel.sh KERNEL_TREE CONFIG_FRAGMENT OUT_LOG
#
# KERNEL_TREE must already be a copy of the SR-II 4.14.54 tree.  The script runs
# mrproper, applies the committed SR-II base config plus the SR-III fragment, and
# records the resulting .config and artifact hashes.
set -euo pipefail

KERNEL_TREE="${1:?kernel tree}"
FRAGMENT="${2:?config fragment}"
LOG="${3:?log path}"
JOBS="${JOBS:-$(nproc)}"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
BASE_CONFIG="$REPO/manifests/sr-ii/kernel-config-a.txt"
KERNEL_TREE="$(realpath "$KERNEL_TREE")"

case "$KERNEL_TREE" in
"$REPO"/.work/*) ;;
*) echo "refusing to mrproper a tree outside $REPO/.work: $KERNEL_TREE" >&2; exit 1 ;;
esac

[ -f "$BASE_CONFIG" ] || { echo "missing $BASE_CONFIG" >&2; exit 1; }
[ -f "$FRAGMENT" ] || { echo "missing $FRAGMENT" >&2; exit 1; }
mkdir -p "$(dirname "$LOG")"

{
	echo "build_tree=$KERNEL_TREE"
	echo "fragment=$FRAGMENT"
	echo "base_config=$BASE_CONFIG"
	make -C "$KERNEL_TREE" mrproper
	cat "$BASE_CONFIG" "$FRAGMENT" > "$KERNEL_TREE/.config"
	make -C "$KERNEL_TREE" ARCH=x86_64 olddefconfig
	while read -r line; do
		case "$line" in
		CONFIG_*=y)
			opt="${line%%=*}"
			grep -q "^${opt}=y$" "$KERNEL_TREE/.config" || {
				echo "requested $opt was not enabled" >&2
				exit 1
			}
			;;
		esac
	done < "$FRAGMENT"
	grep -E '^CONFIG_(KASAN|KASAN_INLINE|LOCKDEP|PROVE_LOCKING|PROVE_RCU|DEBUG_ATOMIC_SLEEP|DEBUG_LIST|DEBUG_OBJECTS|REFCOUNT_FULL|DEBUG_KMEMLEAK|SLUB_DEBUG|DEBUG_PAGEALLOC|FAILSLAB|FAULT_INJECTION|DEBUG_INFO|STACKTRACE)=' "$KERNEL_TREE/.config" || true
	make -C "$KERNEL_TREE" -j"$JOBS" ARCH=x86_64 bzImage modules
	sha256sum "$KERNEL_TREE/.config" \
		"$KERNEL_TREE/arch/x86/boot/bzImage" \
		"$KERNEL_TREE/vmlinux" \
		"$KERNEL_TREE/net/ipv6/ipv6.ko"
} > "$LOG" 2>&1
echo "log=$LOG"
tail -20 "$LOG"
