#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build and run the SR-IV-B B3 FRR static-SID programming test in the
# disposable Malta 4.14.54 legacy reference guest.  The B1 runtime root is
# copied, the SRv6/dummy modules and test files are added, and QEMU is run
# with a user-mode NIC.  No physical hardware is touched.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
BASE="${BASE:-$REPO/.work/sr-iv-b/malta-frr-runtime}"
WORK="${WORK:-$REPO/.work/sr-iv-b/malta-frr-sid}"
LOG="${LOG:-$REPO/manifests/sr-iv-b/evidence/frr-sid.log}"
TIMEOUT="${TIMEOUT:-1200}"
MALTA_TREE="${MALTA_TREE:-$REPO/.work/sr-iii-b/linux-malta}"
DUMMY_KO="${DUMMY_KO:-$MALTA_TREE/drivers/net/dummy.ko}"
UDP6="${UDP6:-$REPO/.work/sr-iii-c/malta-tools/udp6}"

if [ ! -f "$BASE/init" ]; then
	"$REPO/scripts/sr-iv-b/build-malta-frr-runtime.sh" OUT="$BASE"
fi
if [ "$(realpath -m "$WORK")" = "$(realpath -m "$BASE")" ]; then
	echo "WORK must differ from BASE" >&2
	exit 1
fi

for f in "$BASE/init" "$BASE/sbin/ip" "$BASE/lib/modules/ipv6.ko" \
	"$BASE/lib/modules/srv6_core.ko" "$MALTA_TREE/vmlinux" "$DUMMY_KO" \
	"$UDP6"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done

rm -rf "$WORK"
cp -a "$BASE" "$WORK"
cp "$DUMMY_KO" "$WORK/lib/modules/dummy.ko"
mkdir -p "$WORK/test"
cp "$UDP6" "$WORK/test/udp6"
cp "$REPO/test/sr-iv-b/frr-sid-init" "$WORK/init"
cp "$REPO/test/sr-iv-b/frr-sid.sh" "$WORK/test/frr-sid.sh"
ln -sf busybox "$WORK/bin/kill"
chmod +x "$WORK/init" "$WORK/test/"*

(
	cd "$WORK"
	find . -print0 | cpio --null -o -H newc 2>/dev/null | gzip -9
) > "$WORK.cpio.gz"

set +e
timeout "$TIMEOUT" qemu-system-mipsel -M malta -cpu 34Kf -m 512 \
	-nographic -no-reboot \
	-kernel "$MALTA_TREE/vmlinux" -initrd "$WORK.cpio.gz" \
	-append "console=ttyS0 panic=-1 loglevel=7" \
	-netdev user,id=n0 -device e1000,netdev=n0 \
	> "$LOG" 2>&1
rc=$?
set -e

echo "qemu rc=$rc; log=$LOG"
grep -E 'SRIVB_FRR_SID|^PASS:|^FAIL:|^SKIP:|BUG:|Oops|WARNING:|cut here' \
	"$LOG" || true
if ! grep -q 'SRIVB_FRR_SID_RESULT' "$LOG"; then
	echo "guest did not report SRIVB_FRR_SID_RESULT" >&2
	exit 1
fi
grep 'SRIVB_FRR_SID_RESULT' "$LOG"
guest_rc="$(sed -n 's/.*SRIVB_FRR_SID_RC=\([0-9]*\).*/\1/p' "$LOG" | tail -1)"
[ "${guest_rc:-1}" -eq 0 ]
