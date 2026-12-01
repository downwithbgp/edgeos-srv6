#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build and run the SR-IV-B B4 firewall-gap suite in the disposable x86-64
# legacy netfilter guest.  No physical hardware or production configuration is
# touched.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
KERNEL_TREE="${KERNEL_TREE:-$REPO/.work/sr-iii/linux-nf}"
KERNEL_IMAGE="${KERNEL_IMAGE:-$KERNEL_TREE/arch/x86/boot/bzImage}"
MODULE_KO="${MODULE_KO:-$REPO/.work/sr-iv-b/module-nf/srv6_core.ko}"
CONFLICT_KO="${CONFLICT_KO:-$REPO/.work/sr-iii/conflict-nf/seg6_conflict.ko}"
OUT="${OUT:-$REPO/.work/sr-iv-b/initramfs-firewall-gaps}"
LOG="${LOG:-$REPO/manifests/sr-iv-b/evidence/firewall-gaps.log}"
TIMEOUT="${TIMEOUT:-900}"
ACCEL="${ACCEL:-kvm}"
QEMU_USE_SUDO="${QEMU_USE_SUDO:-1}"

for f in "$KERNEL_IMAGE" "$MODULE_KO" "$CONFLICT_KO"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done

rm -rf "$OUT"
KERNEL_TREE="$KERNEL_TREE" \
MODULE_KO="$MODULE_KO" \
CONFLICT_KO="$CONFLICT_KO" \
PROFILE=firewall_gaps \
INIT_SCRIPT="$REPO/test/sr-iv-b/firewall-gaps-init" \
OUT="$OUT" \
	"$REPO/scripts/sr-iii/build-initramfs.sh"

INITRAMFS="$OUT.cpio.gz"
[ -f "$INITRAMFS" ] || { echo "missing initramfs: $INITRAMFS" >&2; exit 1; }

mkdir -p "$(dirname "$LOG")"
set +e
KERNEL_IMAGE="$KERNEL_IMAGE" \
INITRAMFS="$INITRAMFS" \
OUT="$LOG" \
TIMEOUT="$TIMEOUT" \
ACCEL="$ACCEL" \
QEMU_USE_SUDO="$QEMU_USE_SUDO" \
	"$REPO/scripts/sr-iii/run-qemu.sh"
rc=$?
set -e

echo "qemu rc=$rc; log=$LOG"
grep -E 'SRIVB_FIREWALL_GAPS|^PASS:|^FAIL:|^SKIP:|SRIII_TEST_RC|BUG:|Oops|WARNING:|cut here' \
	"$LOG" || true
exit "$rc"
