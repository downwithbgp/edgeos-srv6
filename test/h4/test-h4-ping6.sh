#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Self-test for the H4 bounded ping6 wrapper. No network and no root.
set -u

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
WRAP=$HERE/h4-ping6
WORK=$(mktemp -d "${TMPDIR:-/tmp}/h4-ping6-test.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

cat >"$WORK/fake-ping6" <<'EOF'
#!/bin/sh
mode=${FAKE_PING_MODE:-delivered}
echo "PING 2001:db8::2(2001:db8::2) 56 data bytes"
case "$mode" in
delivered)
	echo "64 bytes from 2001:db8::2: icmp_seq=1 ttl=64 time=0.3 ms"
	echo "3 packets transmitted, 3 received, 0% packet loss"
	exit 0
	;;
noreply)
	echo "3 packets transmitted, 0 received, 100% packet loss"
	exit 1
	;;
partial)
	echo "3 packets transmitted, 2 received, 33% packet loss"
	exit 0
	;;
invocation)
	echo "Invalid command"
	exit 1
	;;
unreachable)
	echo "connect: Network is unreachable"
	exit 2
	;;
timeout)
	sleep 5
	exit 0
	;;
esac
echo "unexpected fake mode"
exit 9
EOF
chmod +x "$WORK/fake-ping6"

cat >"$WORK/fake-timeout" <<'EOF'
#!/bin/sh
if [ "${1:-}" = "-t" ]; then
	shift
	sec=$1
	shift
else
	sec=$1
	shift
fi
"$@" &
pid=$!
( sleep "$sec"; kill -TERM "$pid" 2>/dev/null ) &
watch=$!
wait "$pid"
rc=$?
kill "$watch" 2>/dev/null || true
wait "$watch" 2>/dev/null || true
exit "$rc"
EOF
chmod +x "$WORK/fake-timeout"

run_case() {
	name=$1
	mode=$2
	want_rc=$3
	want_class=$4
	bound=${5:-10}
	out=$(FAKE_PING_MODE="$mode" H4_PING6="$WORK/fake-ping6" \
		H4_TIMEOUT="$WORK/fake-timeout" H4_PING6_ID="$name" \
		sh "$WRAP" eth0 2001:db8::2 3 "$bound" 2>&1)
	rc=$?
	if [ "$rc" -ne "$want_rc" ]; then
		printf '%s\n' "$out"
		echo "FAIL $name rc=$rc want=$want_rc"
		return 1
	fi
	if ! printf '%s' "$out" | grep -q "H4_PING6 $want_class"; then
		printf '%s\n' "$out"
		echo "FAIL $name missing H4_PING6 $want_class"
		return 1
	fi
	echo "PASS $name ($want_class)"
}

run_case delivered delivered 0 DELIVERED || exit 1
run_case no-reply noreply 1 NO_REPLY || exit 1
run_case partial partial 1 PARTIAL || exit 1
run_case invocation invocation 2 INVOCATION_FAILURE || exit 1
run_case unreachable unreachable 1 NO_REPLY || exit 1
run_case timeout timeout 3 TIMEOUT 1 || exit 1

out=$(H4_PING6="$WORK/missing-ping6" H4_TIMEOUT="$WORK/fake-timeout" \
	H4_PING6_ID=missing sh "$WRAP" eth0 2001:db8::2 3 10 2>&1)
rc=$?
if [ "$rc" -ne 4 ] || ! printf '%s' "$out" | grep -q "H4_PING6 COLLECTOR_FAILURE"; then
	printf '%s\n' "$out"
	echo "FAIL missing-binary rc=$rc"
	exit 1
fi
echo "PASS missing-binary (COLLECTOR_FAILURE)"

echo "H4_PING6_SELFTEST PASS"
