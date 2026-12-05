#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H3 abort-path drill.
#
# Runs the real harness with a deliberate checkpoint failure and verifies that
# it aborts at that checkpoint, tears down the experimental namespaces, leaves
# the candidate module loaded at refcount 0 and reports the failure.  The
# module is not removed here; the caller performs the single normal removal.
#
# Usage: H3_TOOLS=/test H3_IP=/sbin/ip abort-drill.sh [A|B|C|D|E]
set -u

TAG=${1:-B}
HARNESS=${H3_HARNESS:-/test/h3-forwarding.sh}
IP=${H3_IP:-/sbin/ip}
TOOLS=${H3_TOOLS:-/tmp/h3/bin}
LOGDIR=${H3_LOG_DIR:-/tmp/h3/logs/abort-drill}
DRILL_LOG="$LOGDIR/console"

mkdir -p "$LOGDIR" || exit 1
H3_DRILL_FAIL="$TAG" \
H3_IP="$IP" \
H3_TOOLS="$TOOLS" \
H3_LOG_DIR="$LOGDIR" \
H3_UNLOAD_MODULE=0 \
	sh "$HARNESS" >"$DRILL_LOG" 2>&1
rc=$?

fail=0
[ "$rc" -ne 0 ] || {
	echo "FAIL: drill exited 0"
	fail=1
}
grep -q "H3_${TAG}_RESULT FAIL" "$DRILL_LOG" || {
	echo "FAIL: checkpoint ${TAG} did not report FAIL"
	fail=1
}
grep -q "H3_ABORTED checkpoint=H3-${TAG}" "$DRILL_LOG" || {
	echo "FAIL: abort did not stop at H3-${TAG}"
	fail=1
}
grep -q 'H3_TEARDOWN_RESULT PASS' "$DRILL_LOG" || {
	echo "FAIL: teardown did not report PASS"
	fail=1
}
for ns in h3src h3mid h3term h3dst; do
	if "$IP" netns list 2>/dev/null | awk '{print $1}' | grep -qx "$ns"; then
		echo "FAIL: namespace $ns survived the abort drill"
		fail=1
	fi
done
refs=$(awk -v m="${H3_MODULE:-srv6_core}" '$1 == m { print $3; exit }' /proc/modules 2>/dev/null)
if [ "${refs:-absent}" != "0" ]; then
	echo "FAIL: module refcount after drill is ${refs:-absent}, expected 0"
	fail=1
fi
if [ "$fail" -ne 0 ]; then
	echo "--- drill console ---"
	cat "$DRILL_LOG"
	echo "H3_ABORT_DRILL FAIL"
	exit 1
fi
echo "H3_ABORT_DRILL PASS checkpoint=H3-$TAG"
