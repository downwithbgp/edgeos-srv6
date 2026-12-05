#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build the hardened standalone module against a prepared kernel tree.
#
# Environment:
#   KERNEL_TREE   prepared kernel tree (must have Module.symvers/modpost)
#   OUT           output/build directory
#   ARCH          kernel ARCH (default x86_64)
#   CROSS_COMPILE optional cross prefix
#   USE_DOCKER=1  run the build in SR_II_CROSS_IMAGE
set -euo pipefail

: "${KERNEL_TREE:?set KERNEL_TREE}"
: "${OUT:?set OUT}"
ARCH="${ARCH:-x86_64}"
CROSS_COMPILE="${CROSS_COMPILE:-}"
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
KERNEL_TREE="$(realpath "$KERNEL_TREE")"
OUT="$(realpath -m "$OUT")"

rm -rf "$OUT"
mkdir -p "$OUT"
cp "$REPO"/src/sr6/*.c "$REPO"/src/sr6/*.h "$REPO"/src/sr6/Makefile "$OUT/"

cmd="make -C '$KERNEL_TREE' M='$OUT' ARCH='$ARCH' CROSS_COMPILE='$CROSS_COMPILE' modules"
if [ "${USE_DOCKER:-0}" = "1" ]; then
	: "${SR_II_CROSS_IMAGE:=lochnair/debian-crossenv:mipsel@sha256:91cbaa3d5fbacdc69c848a5b9e5b66c38204f94fad3fb65746a09e473af5bc40}"
	docker run --rm \
		-v "$KERNEL_TREE:$KERNEL_TREE:ro" \
		-v "$OUT:$OUT" \
		-w "$OUT" \
		"$SR_II_CROSS_IMAGE" \
		bash -lc "$cmd"
else
	bash -lc "$cmd"
fi

[ -f "$OUT/srv6_core.ko" ] || { echo "srv6_core.ko not produced" >&2; exit 1; }
echo "module: $OUT/srv6_core.ko"
sha256sum "$OUT/srv6_core.ko"
modinfo "$OUT/srv6_core.ko" | grep -E '^(description|license|depends|vermagic):' || true
echo "undefined imports: $(nm -u "$OUT/srv6_core.ko" 2>/dev/null | wc -l)"
