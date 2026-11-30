#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Rebuild the vendor 4.14.54-UBNT kernel/modules from the GPL source and the
# committed config.  This is heavy; it is for reproducing the section-level
# comparison, not for routine checks.
#
# Required (one of):
#   SR_I_GPL_ARCHIVE   local GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2
#   SR_I_KERNEL_SOURCE unpacked kernel source tree (contains net/ipv6/)
# Optional:
#   SR_I_WORKDIR       work directory (default $REPO_ROOT/.work)
#   SR_I_CROSS_IMAGE   cross container (default lochnair/debian-crossenv:mipsel)
#   SR_I_BUILD_JOBS    make -j value (default: nproc)
set -euo pipefail
# shellcheck disable=SC1091
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

require_cmd docker
require_cmd tar

BUILD_ROOT="$SR_I_WORKDIR/kernel-build"
SRC_ROOT="$SR_I_WORKDIR/kernel-src"

if [ -n "${SR_I_KERNEL_SOURCE:-}" ]; then
	[ -d "$SR_I_KERNEL_SOURCE/net/ipv6" ] || die "SR_I_KERNEL_SOURCE is not a kernel tree: $SR_I_KERNEL_SOURCE"
	SRC_TREE="$SR_I_KERNEL_SOURCE"
else
	[ -n "${SR_I_GPL_ARCHIVE:-}" ] || die "set SR_I_KERNEL_SOURCE or SR_I_GPL_ARCHIVE"
	verify_hash "$SR_I_GPL_ARCHIVE" "$GPL_ARCHIVE_SHA256"
	ensure_dir "$SRC_ROOT"
	if [ ! -d "$SRC_ROOT/kernel/net/ipv6" ]; then
		note "extracting the full vendor kernel source (large)"
		tar -xjf "$SR_I_GPL_ARCHIVE" -C "$SRC_ROOT" "$GPL_KERNEL_TGZ"
		tar -xzf "$SRC_ROOT/$GPL_KERNEL_TGZ" -C "$SRC_ROOT"
	fi
	SRC_TREE="$SRC_ROOT/kernel"
fi

[ -f "$REPO_ROOT/research/kernel-config/4.14.54-UBNT.config" ] || die "committed config missing"

note "copying source to $BUILD_ROOT"
rm -rf "$BUILD_ROOT"
mkdir -p "$BUILD_ROOT"
cp -a "$SRC_TREE/." "$BUILD_ROOT/"
cp "$REPO_ROOT/research/kernel-config/4.14.54-UBNT.config" "$BUILD_ROOT/.config"

JOBS="${SR_I_BUILD_JOBS:-$(nproc)}"
note "building with $JOBS jobs"
docker run --rm \
	-v "$BUILD_ROOT:$BUILD_ROOT" \
	-w "$BUILD_ROOT" \
	"$SR_I_CROSS_IMAGE" \
	bash -lc "make ARCH=mips CROSS_COMPILE=mipsel-linux-gnu- olddefconfig && \
	          make -j$JOBS ARCH=mips CROSS_COMPILE=mipsel-linux-gnu- vmlinux modules"

[ -f "$BUILD_ROOT/net/ipv6/ipv6.ko" ] || die "build did not produce net/ipv6/ipv6.ko"
note "rebuilt ipv6.ko: $BUILD_ROOT/net/ipv6/ipv6.ko"
sha256sum "$BUILD_ROOT/net/ipv6/ipv6.ko"
note "compare with: SR_I_REBUILT_IPV6_KO=$BUILD_ROOT/net/ipv6/ipv6.ko scripts/research/verify-provenance.sh"
