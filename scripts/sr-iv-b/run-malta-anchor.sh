#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build and run the SR-IV-B B2 SID-anchor matrix in the disposable Malta
# 4.14.54 legacy reference guest.  No physical hardware is touched.
#
# Inputs default to the artifacts of the preceding Malta reference builds;
# override MALTA_TREE, MODULE_KO, BUSYBOX, IPROUTE2_IP or MIPS_TOOLS_DIR when
# rebuilding them.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MALTA_TREE="${MALTA_TREE:-$REPO/.work/sr-iii-b/linux-malta}"
WORK="${WORK:-$REPO/.work/sr-iv-b/malta-anchor}"
LOG="${LOG:-$REPO/manifests/sr-iv-b/evidence/malta-anchor.log}"
TIMEOUT="${TIMEOUT:-900}"
BUSYBOX="${BUSYBOX:-$REPO/.work/sr-iii-c/malta-root/bin/busybox}"
IPROUTE2_IP="${IPROUTE2_IP:-$REPO/.work/sr-iii-c/malta-root/sbin/ip}"
MIPS_TOOLS_DIR="${MIPS_TOOLS_DIR:-$REPO/.work/sr-iii-c/malta-tools}"
MODULE_KO="${MODULE_KO:-$REPO/.work/sr-iii-c/malta-root/lib/modules/srv6_core.ko}"

for f in "$MALTA_TREE/vmlinux" "$MALTA_TREE/drivers/net/dummy.ko" \
	"$BUSYBOX" "$IPROUTE2_IP" "$MODULE_KO"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done

mkdir -p "$WORK" "$(dirname "$LOG")"
OUT="$WORK/root"
MALTA_TREE="$MALTA_TREE" \
MODULE_KO="$MODULE_KO" \
BUSYBOX="$BUSYBOX" \
IPROUTE2_IP="$IPROUTE2_IP" \
MIPS_TOOLS_DIR="$MIPS_TOOLS_DIR" \
INIT_SCRIPT="$REPO/test/sr-iv-b/sid-anchor-init" \
EXTRA_MODULES="$MALTA_TREE/drivers/net/dummy.ko" \
EXTRA_TEST_FILES="$REPO/test/sr-iv-b/sid-anchor.sh" \
OUT="$OUT" \
	"$REPO/scripts/sr-iii/build-malta-initramfs.sh"

INITRAMFS="$OUT.cpio.gz"
set +e
timeout "$TIMEOUT" qemu-system-mipsel -M malta -cpu 34Kf -m 512 \
	-nographic -no-reboot \
	-kernel "$MALTA_TREE/vmlinux" -initrd "$INITRAMFS" \
	-append "console=ttyS0 panic=-1 loglevel=7" \
	-netdev user,id=n0 -device e1000,netdev=n0 \
	> "$LOG" 2>&1
rc=$?
set -e

echo "qemu rc=$rc; log=$LOG"
grep -E 'SRIVB_ANCHOR|^PASS:|^FAIL:|^SKIP:|BUG:|Oops|WARNING:|cut here' \
	"$LOG" || true
if ! grep -q 'SRIVB_ANCHOR_RESULT' "$LOG"; then
	echo "guest did not report SRIVB_ANCHOR_RESULT" >&2
	exit 1
fi
grep 'SRIVB_ANCHOR_RESULT' "$LOG"
rc_guest="$(sed -n 's/.*SRIVB_ANCHOR_RC=\([0-9]*\).*/\1/p' "$LOG" | tail -1)"
[ "${rc_guest:-1}" -eq 0 ]
