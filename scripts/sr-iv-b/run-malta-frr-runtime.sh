#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build (if needed) and run the SR-IV-B B1 Malta FRR runtime in QEMU, capturing
# the serial log.  The guest starts mgmtd, zebra and staticd, configures an
# ordinary static route through vtysh and powers off.  No physical hardware is
# touched.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
RUNTIME="${RUNTIME:-$REPO/.work/sr-iv-b/malta-frr-runtime}"
MALTA_TREE="${MALTA_TREE:-$REPO/.work/sr-iii-b/linux-malta}"
LOG="${LOG:-$REPO/manifests/sr-iv-b/evidence/frr-runtime.log}"
TIMEOUT="${TIMEOUT:-600}"

if [ ! -f "$RUNTIME/init" ] || [ ! -f "$RUNTIME.cpio.gz" ]; then
	"$REPO/scripts/sr-iv-b/build-malta-frr-runtime.sh" OUT="$RUNTIME"
fi
for f in "$RUNTIME.cpio.gz" "$MALTA_TREE/vmlinux"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done
mkdir -p "$(dirname "$LOG")"

set +e
timeout "$TIMEOUT" qemu-system-mipsel -M malta -cpu 34Kf -m 512 \
	-nographic -no-reboot \
	-kernel "$MALTA_TREE/vmlinux" -initrd "$RUNTIME.cpio.gz" \
	-append "console=ttyS0 panic=-1 loglevel=7" \
	-netdev user,id=n0 -device e1000,netdev=n0 \
	> "$LOG" 2>&1
rc=$?
set -e

echo "qemu rc=$rc; log=$LOG"
grep -E 'MALTA_FRR_RUNTIME|registers with mgmtd|192\.0\.2\.0/24|MGMtd_START_FAIL|ZEBRA_START_FAIL|STATICD_START_FAIL' \
	"$LOG" || true
[ "$rc" -eq 0 ] || exit "$rc"
grep -q '192\.0\.2\.0/24 via 10\.0\.2\.2 dev eth0' "$LOG" || {
	echo "ordinary static route not present in the kernel" >&2
	exit 1
}
grep -q 'registers with mgmtd (client-id: 2)' "$LOG" || {
	echo "staticd did not register with mgmtd" >&2
	exit 1
}
