#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Extract the firmware, upstream reference and (optionally) the GPL kernel
# source.  No target-router interaction.
set -euo pipefail
# shellcheck disable=SC1091
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

require_cmd tar
require_cmd unsquashfs
ensure_dir "$SR_I_EXTRACTED"

FW_TAR="$SR_I_ARTIFACTS/$FIRMWARE_NAME"
UPSTREAM_TAR="$SR_I_ARTIFACTS/$UPSTREAM_NAME"
verify_hash "$FW_TAR" "$FIRMWARE_SHA256"
verify_hash "$UPSTREAM_TAR" "$UPSTREAM_SHA256"

FW_DIR="$SR_I_EXTRACTED/firmware"
if [ ! -f "$FW_DIR/squashfs.tmp" ]; then
	ensure_dir "$FW_DIR"
	note "extracting $FW_TAR"
	tar -xf "$FW_TAR" -C "$FW_DIR"
fi

ROOTFS="$FW_DIR/rootfs"
if [ ! -f "$ROOTFS/lib/modules/4.14.54-UBNT/kernel/net/ipv6/ipv6.ko" ]; then
	note "extracting SquashFS rootfs"
	set +e
	unsquashfs -f -d "$ROOTFS" "$FW_DIR/squashfs.tmp" >/dev/null 2>&1
	rc=$?
	set -e
	# unsquashfs returns 2 for minor extraction warnings on some hosts.
	[ "$rc" -eq 0 ] || [ "$rc" -eq 2 ] || die "unsquashfs failed (rc=$rc)"
	require_file "$ROOTFS/lib/modules/4.14.54-UBNT/kernel/net/ipv6/ipv6.ko"
fi

UPSTREAM_DIR="$SR_I_EXTRACTED/upstream/linux-4.14.54"
if [ ! -d "$UPSTREAM_DIR" ]; then
	ensure_dir "$SR_I_EXTRACTED/upstream"
	note "extracting $UPSTREAM_TAR"
	tar -xf "$UPSTREAM_TAR" -C "$SR_I_EXTRACTED/upstream"
fi

GPL_DIR="$SR_I_EXTRACTED/gpl"
GPL_KERNEL_DIR="$SR_I_EXTRACTED/gpl-kernel"
if [ -n "${SR_I_GPL_ARCHIVE:-}" ]; then
	verify_hash "$SR_I_GPL_ARCHIVE" "$GPL_ARCHIVE_SHA256"
	if [ ! -f "$GPL_DIR/$GPL_KERNEL_TGZ" ]; then
		ensure_dir "$GPL_DIR/source"
		note "extracting $GPL_KERNEL_TGZ from the GPL archive (this can take minutes)"
		tar -xjf "$SR_I_GPL_ARCHIVE" -C "$GPL_DIR" "$GPL_KERNEL_TGZ"
	fi
	verify_hash "$GPL_DIR/$GPL_KERNEL_TGZ" "$GPL_KERNEL_TGZ_SHA256"
	if [ ! -f "$GPL_KERNEL_DIR/kernel/net/ipv6/seg6_local.c" ]; then
		ensure_dir "$GPL_KERNEL_DIR"
		note "extracting key kernel source files"
		tar -xzf "$GPL_DIR/$GPL_KERNEL_TGZ" -C "$GPL_KERNEL_DIR" \
			kernel/net/ipv6/seg6.c \
			kernel/net/ipv6/seg6_iptunnel.c \
			kernel/net/ipv6/seg6_local.c \
			kernel/net/ipv6/seg6_hmac.c \
			kernel/net/ipv6/Makefile \
			kernel/net/core/lwtunnel.c \
			kernel/include/net/lwtunnel.h \
			kernel/include/net/seg6.h \
			kernel/include/uapi/linux/seg6_local.h \
			kernel/arch/mips/configs/ubnt_er_e50_defconfig
	fi
else
	note "SR_I_GPL_ARCHIVE not set; skipping GPL source extraction"
fi

note "firmware rootfs: $ROOTFS"
note "upstream tree:   $UPSTREAM_DIR"
[ -d "$GPL_KERNEL_DIR/kernel" ] && note "GPL kernel:      $GPL_KERNEL_DIR"
