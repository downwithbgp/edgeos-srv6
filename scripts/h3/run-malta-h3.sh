#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
# Build and run the H3 harness in the disposable Malta 4.14.54 reference guest.
#
# The guest uses the exact EdgeOS 3.0.1 ip binary and the statically linked
# MIPS test tools, but the Malta reference srv6_core.ko (the vendor candidate
# has UBNT vermagic and cannot load on the reference kernel).  No physical
# hardware is touched.
set -euo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MALTA_TREE="${MALTA_TREE:-$REPO/.work/sr-iii-b/linux-malta}"
MODULE_KO="${MODULE_KO:-$REPO/.work/sr-iii-c/malta-root/lib/modules/srv6_core.ko}"
BUSYBOX="${BUSYBOX:-$REPO/.work/sr-iii-c/malta-root/bin/busybox}"
MIPS_TOOLS_DIR="${MIPS_TOOLS_DIR:-$REPO/.work/h3/tools}"
EDGEOS_ROOT="${EDGEOS_ROOT:-$REPO/.work/h3/extracted/rootfs}"
EDGEOS_IP_SHA256="${EDGEOS_IP_SHA256:-a60e853dd0652bad0ed1557e90d89c904a196fac43993dcb4557a32e01142c15}"
WORK="${WORK:-$REPO/.work/h3/malta}"
LOG="${LOG:-$REPO/.work/h3/malta-h3.log}"
TIMEOUT="${TIMEOUT:-1200}"
MALTA_MODULE_SHA256="${MALTA_MODULE_SHA256:-5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486}"
MALTA_VMLINUX_SHA256="1148b496e71a3000d3b1a4b1f28ff5e8743ea7f3be491f67915bcb96da9a425d"
MALTA_IPV6_SHA256="064011ff7f89e50bc2f84c51c8d8c432d57f59a204bca309490f8bf23e29dbf5"
TOOL_UDP6_SHA256="2d4abfacc32cf3a5aa706fad5a0fe846a40493879a75f62bdafda73a3a1c6801"
TOOL_TCP6_SHA256="12e220b82b9b2b0f3774529dfd57f23869684cfabf1649d22ec909f074b26ac4"
TOOL_SNIFF_SHA256="4011e136c4be7f6f72140a57f31f96977194c687a7dab17d7d4c62eebce2681b"
TOOL_RTNL_SHA256="13d560a58ff437e5aa95ccdc043d33416f49b6c8f9bda4153fdf4aa86378c816"

for f in "$MALTA_TREE/vmlinux" "$MALTA_TREE/net/ipv6/ipv6.ko" "$MODULE_KO" \
	"$BUSYBOX" "$MIPS_TOOLS_DIR/udp6" "$MIPS_TOOLS_DIR/tcp6" \
	"$MIPS_TOOLS_DIR/srv6sniff" "$EDGEOS_ROOT/sbin/ip"; do
	[ -f "$f" ] || { echo "missing input: $f" >&2; exit 1; }
done

actual_module="$(sha256sum "$MODULE_KO" | awk '{print $1}')"
if [ "$actual_module" != "$MALTA_MODULE_SHA256" ]; then
	echo "error: Malta module hash $actual_module does not match $MALTA_MODULE_SHA256" >&2
	exit 1
fi
actual_ip="$(sha256sum "$EDGEOS_ROOT/sbin/ip" | awk '{print $1}')"
if [ "$actual_ip" != "$EDGEOS_IP_SHA256" ]; then
	echo "error: EdgeOS ip hash $actual_ip does not match $EDGEOS_IP_SHA256" >&2
	exit 1
fi
for spec in "$MALTA_TREE/vmlinux:$MALTA_VMLINUX_SHA256" \
	"$MALTA_TREE/net/ipv6/ipv6.ko:$MALTA_IPV6_SHA256" \
	"$MIPS_TOOLS_DIR/udp6:$TOOL_UDP6_SHA256" \
	"$MIPS_TOOLS_DIR/tcp6:$TOOL_TCP6_SHA256" \
	"$MIPS_TOOLS_DIR/srv6sniff:$TOOL_SNIFF_SHA256" \
	"$MIPS_TOOLS_DIR/rtnlprobe:$TOOL_RTNL_SHA256"; do
	path=${spec%:*}
	expected=${spec##*:}
	actual="$(sha256sum "$path" | awk '{print $1}')"
	if [ "$actual" != "$expected" ]; then
		echo "error: input hash $path is $actual, expected $expected" >&2
		exit 1
	fi
done

mkdir -p "$WORK" "$(dirname "$LOG")"
STAGE="$WORK/edgeos-runtime.$$"
mkdir -p "$STAGE/sbin" "$STAGE/lib/mipsel-linux-gnu"
cp "$EDGEOS_ROOT/sbin/ip" "$STAGE/sbin/ip"
cp "$EDGEOS_ROOT/lib/mipsel-linux-gnu/ld-2.24.so" \
	"$EDGEOS_ROOT/lib/mipsel-linux-gnu/libc-2.24.so" \
	"$EDGEOS_ROOT/lib/mipsel-linux-gnu/libdl-2.24.so" \
	"$STAGE/lib/mipsel-linux-gnu/"
ln -s mipsel-linux-gnu/ld-2.24.so "$STAGE/lib/ld.so.1"
ln -s libc-2.24.so "$STAGE/lib/mipsel-linux-gnu/libc.so.6"
ln -s libdl-2.24.so "$STAGE/lib/mipsel-linux-gnu/libdl.so.2"
tar -C "$STAGE" -cf "$WORK/edgeos-runtime.tar" .

OUT="$WORK/root"
MALTA_TREE="$MALTA_TREE" \
MODULE_KO="$MODULE_KO" \
BUSYBOX="$BUSYBOX" \
IPROUTE2_IP="$EDGEOS_ROOT/sbin/ip" \
MIPS_TOOLS_DIR="$MIPS_TOOLS_DIR" \
INIT_SCRIPT="$REPO/test/h3/h3-init" \
EXTRA_TEST_FILES="$REPO/test/h3/h3-forwarding.sh $REPO/test/h3/abort-drill.sh $REPO/test/h3/preserve-drill.sh $WORK/edgeos-runtime.tar" \
OUT="$OUT" \
	"$REPO/scripts/sr-iii/build-malta-initramfs.sh"

INITRAMFS="$OUT.cpio.gz"
set +e
timeout "$TIMEOUT" qemu-system-mipsel -M malta -cpu 34Kf -m 512 \
	-nographic -no-reboot \
	-kernel "$MALTA_TREE/vmlinux" -initrd "$INITRAMFS" \
	-append "console=ttyS0 panic=-1 loglevel=7" \
	> "$LOG" 2>&1
rc=$?
set -e

echo "qemu rc=$rc; log=$LOG"
grep -E 'H3_(BOOT|IP_VERSION|EDGEOS_RUNTIME|MAIN_RC|DRILL_RC|ABORT_DRILL|PRESERVE_RC|PRESERVE_DRILL|INIT_RMMOD|INIT_DONE)|^H3-[A-E]_RESULT|^H3_TEARDOWN_RESULT|^H3_(ABORTED|COMPLETE|OVERALL_RESULT|ABORT_MODE)' "$LOG" || true

fail=0
grep -q 'H3_IP_VERSION ip utility, iproute2-ss171113' "$LOG" || {
	echo "FAIL: the exact EdgeOS ip binary did not run" >&2
	fail=1
}
grep -q 'H3_MAIN_RC=0' "$LOG" || {
	echo "FAIL: main harness did not pass" >&2
	fail=1
}
grep -q 'H3_ABORT_DRILL PASS' "$LOG" || {
	echo "FAIL: abort drill did not pass" >&2
	fail=1
}
grep -q 'H3_PRESERVE_DRILL PASS' "$LOG" || {
	echo "FAIL: preserve-mode drill did not pass" >&2
	fail=1
}
grep -q 'H3_PRESERVE_RC=0' "$LOG" || {
	echo "FAIL: preserve-mode drill did not report rc 0" >&2
	fail=1
}
grep -q 'H3_INIT_RMMOD PASS' "$LOG" || {
	echo "FAIL: one normal removal did not pass" >&2
	fail=1
}
grep -q 'H3_INIT_DONE' "$LOG" || {
	echo "FAIL: guest did not complete" >&2
	fail=1
}
if grep -E 'BUG:|Oops|WARNING:|KASAN|general protection|refcount_t|possible circular locking|list_del corruption|use-after-free' "$LOG" |
	grep -vE 'RCU callback double-' | grep -q .; then
	echo "FAIL: unexpected kernel diagnostics" >&2
	fail=1
fi
if [ "$fail" -ne 0 ]; then
	echo "--- log tail ---" >&2
	tail -80 "$LOG" >&2
	exit 1
fi
echo "H3 Malta rehearsal PASS"
