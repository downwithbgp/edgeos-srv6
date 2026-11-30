#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III-C G6 minimal route-recovery reproduction.
#
# Three nodes, one guest:
#   src -- r2 (End.DT6) -- right
#
# The test separates the two hypotheses that SR-III-B could not distinguish:
#   A. stale service-table route/destination state after route withdrawal,
#   B. the sender's outer SRv6 route still selecting the table-402 SID.
#
# It also pins the inner source address and proves the transmitted source with
# a packet capture, so the source-dependent assertion is not a source-selection
# artifact.
set -u
. /test/lib.sh
NAME=g6

SID41=2001:db8:ffff::41
SID42=2001:db8:ffff::42
SERVICE=2001:db8:100::1

cleanup() {
	for ns in src r2 right; do
		$IP netns del "$ns" 2>/dev/null || true
	done
}
trap cleanup EXIT INT TERM

setup() {
	cleanup
	for ns in src r2 right; do
		$IP netns add "$ns" || return 1
		$IP -n "$ns" link set lo up || return 1
	done
	$IP link add src0 type veth peer name r2l || return 1
	$IP link set src0 netns src || return 1
	$IP link set r2l netns r2 || return 1
	$IP link add r2r type veth peer name right0 || return 1
	$IP link set r2r netns r2 || return 1
	$IP link set right0 netns right || return 1

	$IP -n src -6 addr add 2001:db8:10::1/64 dev src0 || return 1
	$IP -n src -6 addr add 2001:db8:10::3/64 dev src0 nodad || return 1
	$IP -n r2 -6 addr add 2001:db8:10::2/64 dev r2l || return 1
	$IP -n r2 -6 addr add 2001:db8:13::1/64 dev r2r || return 1
	$IP -n right -6 addr add 2001:db8:13::2/64 dev right0 || return 1
	$IP -n right -6 addr add "$SERVICE/64" dev right0 || return 1
	for nd in "src src0" "r2 r2l" "r2 r2r" "right right0"; do
		set -- $nd
		$IP -n "$1" link set "$2" up || return 1
	done
	$IP -n r2 -6 route add 2001:db8:100::/64 via 2001:db8:13::2 || true
	$IP -n src -6 route add "$SID41/128" via 2001:db8:10::2 || return 1
	$IP -n src -6 route add "$SID42/128" via 2001:db8:10::2 || return 1
	$IP -n right -6 route add 2001:db8:10::/64 via 2001:db8:13::1 || return 1
	$IP netns exec r2 sh -c 'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding' || return 1
	sleep 2
	return 0
}

install_dt6() {
	$IP -n r2 -6 route add "$SID41/128" \
		encap seg6local action End.DT6 table 401 dev r2r || return 1
	$IP -n r2 -6 route add "$SID42/128" \
		encap seg6local action End.DT6 table 402 dev r2r || return 1
	$IP -n r2 -6 route add "$SERVICE/128" dev r2r table 401 || return 1
	$IP -n r2 -6 route add unreachable "$SERVICE/128" table 402 || return 1
	return 0
}

set_outer() {
	$IP -n src -6 route del "$SERVICE/128" 2>/dev/null || true
	$IP -n src -6 route add "$SERVICE/128" \
		encap seg6 mode encap segs "$1" dev src0
}

state() {
	echo "--- state: $*"
	echo "table 401:"; $IP -n r2 -6 route show table 401
	echo "table 402:"; $IP -n r2 -6 route show table 402
	echo "r2 neigh:"; $IP -n r2 -6 neigh show
	echo "src route:"; $IP -n src -6 route show "$SERVICE/128"
	echo "src lookup:"; $IP -n src -6 route get "$SERVICE" from 2001:db8:10::1 || true
	for c in Ip6InNoRoutes Ip6OutNoRoutes Ip6InAddrErrors Ip6InDiscards \
		 Udp6InErrors Udp6NoPorts; do
		printf '%s=%s ' "$c" "$(grep -w "$c" /proc/net/snmp6 | awk '{print $2}')"
	done
	echo
}

# send_once PORT MARKER [SRC]
send_once() {
	port="$1"; marker="$2"; src="${3:-}"
	if [ -n "$src" ]; then
		UDP6_SRC="$src" $IP netns exec src /test/udp6 send \
			"$SERVICE" "$port" "$marker" >/tmp/g6-send.out 2>&1
	else
		$IP netns exec src /test/udp6 send \
			"$SERVICE" "$port" "$marker" >/tmp/g6-send.out 2>&1
	fi
}

# expect_delivery PORT MARKER TIMEOUT EXPECT(recv|timeout) [SRC]
expect_delivery() {
	port="$1"; marker="$2"; tmo="$3"; expect="$4"; src="${5:-}"
	$IP netns exec right /test/udp6 recv "$port" "$tmo" \
		>/tmp/g6-recv.out 2>&1 &
	rpid=$!
	sleep 0.3
	send_once "$port" "$marker" "$src"
	send_rc=$?
	wait "$rpid" 2>/dev/null || true
	cat /tmp/g6-send.out
	cat /tmp/g6-recv.out
	[ "$send_rc" -eq 0 ] || bad "$marker: sender failed"
	if [ "$expect" = recv ]; then
		if grep -q 'RECEIVED' /tmp/g6-recv.out; then
			ok "$marker: delivered"
		else
			bad "$marker: expected delivery"
		fi
	else
		if grep -q 'TIMEOUT' /tmp/g6-recv.out; then
			ok "$marker: correctly not delivered"
		else
			bad "$marker: expected no delivery"
		fi
	fi
}

# capture_src PORT MARKER SRC EXPECTED_SRC
capture_src() {
	port="$1"; marker="$2"; src="$3"; want="$4"
	$IP netns exec src /test/srv6sniff -i src0 -m "$marker" -t 3 -c 1 \
		>/tmp/g6-sniff.out 2>&1 &
	spid=$!
	sleep 0.3
	$IP netns exec right /test/udp6 recv "$port" 2 >/tmp/g6-recv.out 2>&1 &
	rpid=$!
	sleep 0.3
	send_once "$port" "$marker" "$src"
	wait "$rpid" 2>/dev/null || true
	wait "$spid" 2>/dev/null || true
	cat /tmp/g6-sniff.out
	if grep -q "src=$want" /tmp/g6-sniff.out; then
		ok "$marker: transmitted source is $want"
	else
		bad "$marker: transmitted source is not $want"
	fi
}

setup || { bad "topology setup"; result "$NAME"; exit 1; }
install_dt6 || { bad "SID/table setup"; result "$NAME"; exit 1; }

echo "=== phase 1: baseline delivery ==="
set_outer "$SID41" || bad "outer SID41 route"
state "baseline"
$IP netns exec src /test/srv6sniff -i src0 -m g6-baseline -t 3 -c 1 >/tmp/g6-encap.out 2>&1 &
spid=$!
sleep 0.3
expect_delivery 5501 g6-baseline 3 recv 2001:db8:10::1
wait "$spid" 2>/dev/null || true
cat /tmp/g6-encap.out
if grep -q 'SRH' /tmp/g6-encap.out && grep -q 'seg=2001:db8:ffff::41' /tmp/g6-encap.out; then
	ok "baseline outer packet is SRv6-encapsulated to SID41"
else
	bad "baseline outer packet is not SRv6-encapsulated to SID41"
fi

echo "=== phase 2: reproduce SR-III-B sequence (outer still SID42) ==="
set_outer "$SID42" || bad "outer SID42 route"
$IP -n r2 -6 route del "$SERVICE/128" table 401 || bad "delete table 401 route"
state "withdrawn, outer SID42"
expect_delivery 5502 g6-b42-withdrawn 2 timeout 2001:db8:10::1
$IP -n r2 -6 route add "$SERVICE/128" dev r2r table 401 || bad "re-add table 401 route"
$IP -n r2 -6 route replace "$SERVICE/128" dev r2r table 401 || bad "replace table 401 route"
state "re-added, outer SID42"
expect_delivery 5503 g6-b42-readd 3 timeout 2001:db8:10::1

echo "=== phase 3: same route state, correct outer SID41 ==="
set_outer "$SID41" || bad "restore outer SID41 route"
state "re-added, outer SID41"
expect_delivery 5504 g6-a41-readd 3 recv 2001:db8:10::1

echo "=== phase 4: correct withdraw/re-add sequence ==="
$IP -n r2 -6 route del "$SERVICE/128" table 401 || bad "delete table 401 route (phase 4)"
state "withdrawn, outer SID41"
expect_delivery 5505 g6-a41-withdrawn 2 timeout 2001:db8:10::1
$IP -n r2 -6 route add "$SERVICE/128" dev r2r table 401 || bad "re-add table 401 route (phase 4)"
state "re-added, outer SID41 (phase 4)"
expect_delivery 5506 g6-a41-readd2 3 recv 2001:db8:10::1

echo "=== phase 5: explicit source-dependent routing ==="
$IP -n r2 -6 route replace unreachable "$SERVICE/128" table 401 || \
	bad "replace table 401 with unreachable"
$IP -n r2 -6 route add "$SERVICE/128" from 2001:db8:10::3 dev r2r table 401 || \
	bad "add source-dependent table 401 route"
state "source-dependent, outer SID41"
expect_delivery 5507 g6-src3 3 recv 2001:db8:10::3
expect_delivery 5508 g6-src1 2 timeout 2001:db8:10::1
capture_src 5509 g6-cap-src3 2001:db8:10::3 2001:db8:10::3
capture_src 5510 g6-cap-src1 2001:db8:10::1 2001:db8:10::1

echo "=== phase 6: recovery after neighbour flush ==="
$IP -n r2 -6 route del "$SERVICE/128" from 2001:db8:10::3 table 401 2>/dev/null || true
$IP -n r2 -6 route replace "$SERVICE/128" dev r2r table 401 || bad "restore default 401 route"
$IP -n r2 -6 neigh flush dev r2r || true
state "neighbour flushed, outer SID41"
echo "inner lookup after flush:"
$IP -n r2 -6 route get 2001:db8:100::1 from 2001:db8:10::1 iif r2r table 401 || true
$IP netns exec r2 /test/srv6sniff -i r2r -m g6-neighflush -t 8 -c 1 \
	>/tmp/g6-neigh.sniff 2>&1 &
spid=$!
$IP netns exec right /test/udp6 recv 5511 8 >/tmp/g6-neigh.recv 2>&1 &
rpid=$!
sleep 0.5
for i in 1 2 3 4; do
	send_once 5511 "g6-neighflush-$i" 2001:db8:10::1
	sleep 1
done
wait "$rpid" 2>/dev/null || true
wait "$spid" 2>/dev/null || true
cat /tmp/g6-neigh.recv
cat /tmp/g6-neigh.sniff
echo "r2 neigh after flush sends:"; $IP -n r2 -6 neigh show
echo "router-originated ping to service:"
$IP netns exec r2 ping6 -c 1 -W 2 "$SERVICE" 2>&1 || true
echo "r2 neigh after ping:"; $IP -n r2 -6 neigh show
expect_delivery 5512 g6-after-ping 4 recv 2001:db8:10::1
if grep -q 'RECEIVED' /tmp/g6-neigh.recv; then
	ok "delivery recovers after neighbour flush with repeated sends"
else
	bad "delivery does not recover after neighbour flush"
fi

dmesg_issues
result "$NAME"
