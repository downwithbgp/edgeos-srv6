#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# shellcheck disable=SC2034  # shared configuration consumed by sourcing scripts
# Shared environment for the Phase SR-I research scripts.
#
# These scripts are off-device only. They never call insmod/modprobe, never
# touch a router and never write outside $SR_I_WORKDIR (except the optional
# source archives the caller points them at).

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

SR_I_WORKDIR="${SR_I_WORKDIR:-$REPO_ROOT/.work}"
SR_I_ARTIFACTS="${SR_I_ARTIFACTS:-$SR_I_WORKDIR/artifacts}"
SR_I_EXTRACTED="${SR_I_EXTRACTED:-$SR_I_WORKDIR/extracted}"
SR_I_REPORTS="${SR_I_REPORTS:-$SR_I_WORKDIR/reports}"
SR_I_CROSS_IMAGE="${SR_I_CROSS_IMAGE:-lochnair/debian-crossenv:mipsel@sha256:91cbaa3d5fbacdc69c848a5b9e5b66c38204f94fad3fb65746a09e473af5bc40}"

FIRMWARE_NAME="ER-e50.v3.0.1.5862409.tar"
FIRMWARE_SHA256="e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d"
FIRMWARE_URL="https://dl.ui.com/firmwares/edgemax/3.0.1/$FIRMWARE_NAME"

GPL_ARCHIVE_NAME="GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2"
GPL_ARCHIVE_SHA256="4f2ba6fd6b8655582e9090bbc1da96c656cd46841992376811a014970b149fb9"
GPL_KERNEL_TGZ="source/kernel_5753457-g001c7c22e530.tgz"
GPL_KERNEL_TGZ_SHA256="5c190663fadd93b54fa3322f64d2cc5f1b83f3282f162474ace5c7c11e8b80a7"

UPSTREAM_NAME="linux-4.14.54.tar.xz"
UPSTREAM_SHA256="451642ac28c539a91072f1fb83b1c061d6d44df870ddf5562400ade5e1c4b6c6"
UPSTREAM_URL="https://cdn.kernel.org/pub/linux/kernel/v4.x/$UPSTREAM_NAME"

die() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

note() {
	printf '==> %s\n' "$*" >&2
}

require_cmd() {
	command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

require_file() {
	[ -f "$1" ] || die "required file not found: $1"
}

sha256_of() {
	sha256sum "$1" | awk '{print $1}'
}

verify_hash() {
	local file="$1" expected="$2" actual
	require_file "$file"
	actual="$(sha256_of "$file")"
	[ "$actual" = "$expected" ] || die "hash mismatch for $file: expected $expected, got $actual"
}

ensure_dir() {
	mkdir -p "$1"
}

# Run a command in the cross environment.  The kernel tree is mounted
# read-only; the build directory is writable.
run_cross() {
	local workdir="$1"
	shift
	require_cmd docker
	docker run --rm \
		-v "$SR_I_KERNEL_TREE:$SR_I_KERNEL_TREE:ro" \
		-v "$workdir:$workdir" \
		-w "$workdir" \
		"$SR_I_CROSS_IMAGE" \
		bash -lc "$*"
}
