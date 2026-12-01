#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H3 preserve-mode drill.
#
# Forces the harness into its preserve path at the selected checkpoint and
# verifies that it leaves the experimental namespaces, SID state and logs in
# place.  The drill then performs the explicit, evidence-preserving cleanup:
# copy the console to a file outside the namespaces, delete the namespaces,
# wait for the module references to drain and verify absence.  This is a
# disposable Malta rehearsal; a real preserve event remains owner-coordinated.
#
# Usage: H3_TOOLS=/test H3_IP=/sbin/ip preserve-drill.sh [A|B|C|D|E]
set -u

TAG=${1:-B}
HARNESS=${H3_HARNESS:-/test/h3-forwarding.sh}
IP=${H3_IP:-/sbin/ip}
TOOLS=${H3_TOOLS:-/tmp/h3/bin}
MODULE=${H3_MODULE:-srv6_core}
LOGDIR=${H3_LOG_DIR:-/tmp/h3/logs/preserve}
CONSOLE="$LOGDIR/console"
EVIDENCE="$LOGDIR/preserved-evidence.txt"
SID_DT6=2001:db8:ffff::10
DRAIN_SECONDS=${H3_DRAIN_SECONDS:-30}

mkdir -p "$LOGDIR" || exit 1
H3_DRILL_PRESERVE="$TAG" \
H3_IP="$IP" \
H3_TOOLS="$TOOLS" \
H3_LOG_DIR="$LOGDIR" \
H3_MODULE="$MODULE" \
	sh "$HARNESS" >"$CONSOLE" 2>&1
rc=$?

fail=0
[ "$rc" -ne 0 ] || {
	echo "FAIL: preserve drill exited 0"
	fail=1
}
grep -q 'H3_ABORT_MODE preserve' "$CONSOLE" || {
	echo "FAIL: harness did not report preserve mode"
	fail=1
}
grep -q "H3_ABORTED checkpoint=H3-${TAG}" "$CONSOLE" || {
	echo "FAIL: harness did not abort at H3-${TAG}"
	fail=1
}
grep -q "H3_DRILL_PRESERVE_TRIGGERED checkpoint=H3-${TAG}" "$CONSOLE" || {
	echo "FAIL: preserve trigger marker missing"
	fail=1
}

# The preserve path must leave the experimental state in place.
for ns in h3src h3mid h3term h3dst; do
	if ! "$IP" netns list 2>/dev/null | awk '{print $1}' | grep -qx "$ns"; then
		echo "FAIL: namespace $ns was not preserved"
		fail=1
	fi
done
if ! "$IP" -n h3term -6 route show "$SID_DT6/128" 2>/dev/null |
	grep -q 'End.DT6 table 100'; then
	echo "FAIL: terminal SID route was not preserved"
	fail=1
fi

# Preserve the diagnostic evidence before any cleanup.
if [ -s "$CONSOLE" ]; then
	cat "$CONSOLE" >"$EVIDENCE" || fail=1
else
	echo "FAIL: preserve console is empty"
	fail=1
fi
[ -s "$EVIDENCE" ] || {
	echo "FAIL: preserved evidence file is empty"
	fail=1
}

# Explicit safe cleanup after the evidence copy.
for ns in h3dst h3term h3mid h3src; do
	"$IP" netns del "$ns" 2>/dev/null || true
done
for link in h3s0 h3m0 h3m1 h3t0 h3t1 h3d0 h3a0 h3a1; do
	"$IP" link del "$link" 2>/dev/null || true
done
i=0
refs=$(awk -v m="$MODULE" '$1 == m { print $3; exit }' /proc/modules 2>/dev/null)
while [ "$i" -lt "$DRAIN_SECONDS" ]; do
	if [ -z "$refs" ] || [ "$refs" = "0" ]; then
		break
	fi
	sleep 1
	i=$((i + 1))
	refs=$(awk -v m="$MODULE" '$1 == m { print $3; exit }' /proc/modules 2>/dev/null)
done
if [ -n "$refs" ] && [ "$refs" != "0" ]; then
	echo "FAIL: module references did not drain: $refs"
	fail=1
fi

for ns in h3src h3mid h3term h3dst; do
	if "$IP" netns list 2>/dev/null | awk '{print $1}' | grep -qx "$ns"; then
		echo "FAIL: namespace $ns survived preserve cleanup"
		fail=1
	fi
done
if "$IP" link show 2>/dev/null | grep -qE 'h3(s0|m0|m1|t0|t1|d0|a0|a1)'; then
	echo "FAIL: experimental interface survived preserve cleanup"
	fail=1
fi
[ -s "$EVIDENCE" ] || {
	echo "FAIL: preserved evidence did not survive cleanup"
	fail=1
}

if [ "$fail" -ne 0 ]; then
	echo "--- preserve console ---"
	cat "$CONSOLE"
	echo "H3_PRESERVE_DRILL FAIL"
	exit 1
fi
echo "H3_PRESERVE_DRILL PASS checkpoint=H3-$TAG evidence=$EVIDENCE"
