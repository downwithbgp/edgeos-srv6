#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build the statically linked MIPS32r2 test tools used by the H3 harness.
#
# The tools are the committed SR-III sources.  The pinned cross image and the
# expected hashes make the physical staging artifacts reproducible.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="${OUT:-$REPO/.work/h3/tools}"
CROSS_IMAGE="${CROSS_IMAGE:-lochnair/debian-crossenv:mipsel@sha256:91cbaa3d5fbacdc69c848a5b9e5b66c38204f94fad3fb65746a09e473af5bc40}"

EXPECTED_UDP6="2d4abfacc32cf3a5aa706fad5a0fe846a40493879a75f62bdafda73a3a1c6801"
EXPECTED_TCP6="12e220b82b9b2b0f3774529dfd57f23869684cfabf1649d22ec909f074b26ac4"
EXPECTED_SNIFF="4011e136c4be7f6f72140a57f31f96977194c687a7dab17d7d4c62eebce2681b"
EXPECTED_RTNL="13d560a58ff437e5aa95ccdc043d33416f49b6c8f9bda4153fdf4aa86378c816"

command -v docker >/dev/null 2>&1 || {
	echo "error: docker is required to build the MIPS tools" >&2
	exit 1
}
mkdir -p "$OUT"

docker run --rm \
	-v "$REPO:$REPO" \
	-w "$REPO" \
	"$CROSS_IMAGE" \
	sh -c '
		set -e
		CC=mipsel-linux-gnu-gcc
		$CC -static -O2 -Wall -Wextra -o "'"$OUT"'/udp6" test/sr-iii/tools/udp6.c
		$CC -static -O2 -Wall -Wextra -o "'"$OUT"'/tcp6" test/sr-iii/tools/tcp6.c
		$CC -static -O2 -Wall -Wextra -o "'"$OUT"'/srv6sniff" test/sr-iii/tools/srv6sniff.c
		$CC -static -O2 -Wall -Wextra -o "'"$OUT"'/rtnlprobe" test/sr-iii/tools/rtnlprobe.c
	'

actual_udp6="$(sha256sum "$OUT/udp6" | awk '{print $1}')"
actual_tcp6="$(sha256sum "$OUT/tcp6" | awk '{print $1}')"
actual_sniff="$(sha256sum "$OUT/srv6sniff" | awk '{print $1}')"
actual_rtnl="$(sha256sum "$OUT/rtnlprobe" | awk '{print $1}')"

printf 'udp6     %s\n' "$actual_udp6"
printf 'tcp6     %s\n' "$actual_tcp6"
printf 'srv6sniff %s\n' "$actual_sniff"
printf 'rtnlprobe %s\n' "$actual_rtnl"

rc=0
[ "$actual_udp6" = "$EXPECTED_UDP6" ] || {
	echo "error: udp6 hash changed; expected $EXPECTED_UDP6" >&2
	rc=1
}
[ "$actual_tcp6" = "$EXPECTED_TCP6" ] || {
	echo "error: tcp6 hash changed; expected $EXPECTED_TCP6" >&2
	rc=1
}
[ "$actual_sniff" = "$EXPECTED_SNIFF" ] || {
	echo "error: srv6sniff hash changed; expected $EXPECTED_SNIFF" >&2
	rc=1
}
[ "$actual_rtnl" = "$EXPECTED_RTNL" ] || {
	echo "error: rtnlprobe hash changed; expected $EXPECTED_RTNL" >&2
	rc=1
}
if [ "$rc" -ne 0 ] && [ "${H3_ALLOW_TOOL_HASH_CHANGE:-0}" != "1" ]; then
	exit 1
fi
echo "H3 tools built in $OUT"
