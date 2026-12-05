#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build the SR-II legacy x86-64 reference kernel from the committed config.
set -euo pipefail

: "${KERNEL_SOURCE:?set KERNEL_SOURCE to an unpacked Linux 4.14.54 source tree}"
OUT="${OUT:-$PWD/.work/sr-ii/linux-4.14.54}"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
CONFIG="$REPO/manifests/sr-ii/kernel-config-a.txt"
[ -f "$CONFIG" ] || { echo "missing $CONFIG" >&2; exit 1; }

mkdir -p "$OUT"
cp -a "$KERNEL_SOURCE/." "$OUT/"
cp "$CONFIG" "$OUT/.config"
make -C "$OUT" ARCH=x86_64 olddefconfig
make -C "$OUT" -j"${JOBS:-$(nproc)}" ARCH=x86_64 bzImage modules
ls -l "$OUT/arch/x86/boot/bzImage" "$OUT/net/ipv6/ipv6.ko"
