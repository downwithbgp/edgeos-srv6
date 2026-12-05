#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Boot the SR-II legacy 4.14.54 guest and capture the test log.
set -euo pipefail

: "${KERNEL_IMAGE:?set KERNEL_IMAGE}"
: "${INITRAMFS:?set INITRAMFS}"
OUT="${OUT:-$PWD/.work/sr-ii/qemu-a.log}"
TIMEOUT="${TIMEOUT:-120}"
ACCEL="${ACCEL:-kvm}"

mkdir -p "$(dirname "$OUT")"
set +e
if [ "${QEMU_USE_SUDO:-0}" = "1" ]; then
	QEMU=(sudo -n qemu-system-x86_64)
else
	QEMU=(qemu-system-x86_64)
fi
if [ "$ACCEL" = "tcg" ]; then
	ACCEL_ARGS=(-accel tcg -cpu max)
else
	ACCEL_ARGS=(-enable-kvm -cpu host)
fi
timeout "$TIMEOUT" "${QEMU[@]}" \
	"${ACCEL_ARGS[@]}" \
	-machine pc \
	-smp 2 \
	-m 1024 \
	-nographic \
	-no-reboot \
	-kernel "$KERNEL_IMAGE" \
	-initrd "$INITRAMFS" \
	-append "console=ttyS0 panic=-1 loglevel=7" \
	2>&1 | tee "$OUT"
rc=${PIPESTATUS[0]}
set -e

echo "qemu rc=$rc; log=$OUT"
grep -E 'SRII_RESULT|SRII_TEST_RC|SRII_FAIL|SRII_DMESG_ISSUES' "$OUT" || true
exit "$rc"
