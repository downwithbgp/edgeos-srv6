#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Fetch the public artifacts used by the SR-I study.  Idempotent.
set -euo pipefail
# shellcheck disable=SC1091
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

ensure_dir "$SR_I_ARTIFACTS"

fetch_verify() {
	local url="$1" dest="$2" expected="$3"
	if [ -f "$dest" ] && [ "$(sha256_of "$dest")" = "$expected" ]; then
		note "already present: $dest"
		return 0
	fi
	note "downloading $url"
	curl -fL --retry 3 --connect-timeout 20 -o "$dest.part" "$url"
	verify_hash "$dest.part" "$expected"
	mv "$dest.part" "$dest"
}

fetch_verify "$FIRMWARE_URL" "$SR_I_ARTIFACTS/$FIRMWARE_NAME" "$FIRMWARE_SHA256"
fetch_verify "$UPSTREAM_URL" "$SR_I_ARTIFACTS/$UPSTREAM_NAME" "$UPSTREAM_SHA256"

if [ -n "${SR_I_GPL_ARCHIVE:-}" ]; then
	verify_hash "$SR_I_GPL_ARCHIVE" "$GPL_ARCHIVE_SHA256"
	note "GPL archive verified: $SR_I_GPL_ARCHIVE"
else
	cat >&2 <<'EOF'
GPL archive not supplied.  Set SR_I_GPL_ARCHIVE to the local
GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2 file to reproduce the full provenance
comparison.  The firmware and upstream artifacts above are sufficient for
the stock-module and ABI checks.
EOF
fi

note "artifacts in $SR_I_ARTIFACTS"
