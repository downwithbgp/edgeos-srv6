#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Boot an SR-III legacy x86-64 guest and capture its serial log.
set -euo pipefail

: "${KERNEL_IMAGE:?set KERNEL_IMAGE}"
: "${INITRAMFS:?set INITRAMFS}"
OUT="${OUT:-$PWD/.work/sr-iii/qemu.log}"
TIMEOUT="${TIMEOUT:-600}"
MEMORY="${MEMORY:-2048}"
SMP="${SMP:-2}"
ACCEL="${ACCEL:-kvm}"
mkdir -p "$(dirname "$OUT")"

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

set +e
timeout "$TIMEOUT" "${QEMU[@]}" \
	"${ACCEL_ARGS[@]}" \
	-machine pc \
	-smp "$SMP" \
	-m "$MEMORY" \
	-nographic \
	-no-reboot \
	-kernel "$KERNEL_IMAGE" \
	-initrd "$INITRAMFS" \
	-append "console=ttyS0 panic=-1 loglevel=7" \
	2>&1 | tee "$OUT"
rc=${PIPESTATUS[0]}
set -e

echo "qemu rc=$rc; log=$OUT"
grep -E 'SRIII_|SRII_|KASAN|BUG:|Oops|WARNING:|possible circular|refcount_t' "$OUT" || true
if grep -q 'SRIII_TEST_RC=1' "$OUT"; then
	echo "guest reported SRIII_TEST_RC=1"
	exit 1
fi
if ! grep -q 'SRIII_TEST_RC=0' "$OUT"; then
	echo "guest did not report SRIII_TEST_RC=0"
	exit 1
fi
exit "$rc"
