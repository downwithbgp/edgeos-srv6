#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III-B netfilter traversal and boundary tests.
set -u
. /test/lib.sh
NAME=netfilter

SID_END=2001:db8:ffff::1
SID_DT6=2001:db8:ffff::10
SID_BAD=2001:db8:eeee::1
SERVICE=2001:db8:100::1

cleanup() { cleanup_topology; }
trap cleanup EXIT INT TERM

count_for() {
	$IP netns exec r2 ip6tables -L -v -n 2>/dev/null |
		awk -v c="$1" 'index($0,c) {print $1; exit}'
}

count_mangle_for() {
	$IP netns exec r2 ip6tables -t mangle -L PREROUTING -v -n 2>/dev/null |
		awk -v c="$1" 'index($0,c) {print $1; exit}'
}

send_udp() {
	port="$1"
	marker="$2"
	$IP netns exec right /test/udp6 recv "$port" 4 >"/tmp/sr3-nf-$marker.recv" 2>&1 &
	rpid=$!
	sleep 0.3
	$IP netns exec src /test/udp6 send "$SERVICE" "$port" "$marker" >"/tmp/sr3-nf-$marker.send" 2>&1
	rc=$?
	wait "$rpid" 2>/dev/null || true
	return "$rc"
}

setup_topology || { bad "topology setup"; result "$NAME"; exit 1; }
add_common_routes || { bad "common routes"; result "$NAME"; exit 1; }
install_sid_routes || { bad "SID routes"; result "$NAME"; exit 1; }
$IP -n r2 -6 route add "$SID_BAD/128" \
	encap seg6local action End.DT6 table 100 dev r2r
$IP -n left -6 route add "$SID_BAD/128" via 2001:db8:11::2
$IP -n r1 -6 route add "$SID_BAD/128" via 2001:db8:12::2

if ! command -v ip6tables >/dev/null 2>&1; then
	skip "ip6tables userspace unavailable"
	result "$NAME"
	exit 0
fi
if ! $IP netns exec r2 ip6tables -L -n >/tmp/sr3-nf-init.out 2>&1; then
	bad "ip6tables cannot query tables: $(cat /tmp/sr3-nf-init.out)"
	result "$NAME"
	exit 1
fi

echo "=== traversal counters ==="
$IP netns exec r2 ip6tables -F
$IP netns exec r2 ip6tables -X
$IP netns exec r2 ip6tables -P INPUT ACCEPT
$IP netns exec r2 ip6tables -P FORWARD ACCEPT
$IP netns exec r2 ip6tables -P OUTPUT ACCEPT
$IP netns exec r2 ip6tables -A INPUT -d 2001:db8:ffff::/48 -m comment --comment sr3-outer-in -j ACCEPT
$IP netns exec r2 ip6tables -A FORWARD -d 2001:db8:ffff::/48 -m comment --comment sr3-outer-fwd -j ACCEPT
$IP netns exec r2 ip6tables -A FORWARD -p udp -m comment --comment sr3-inner-fwd -j ACCEPT
$IP netns exec r2 ip6tables -A INPUT -p udp -m comment --comment sr3-inner-in -j ACCEPT
$IP netns exec r2 ip6tables -Z
set_encap_route "$SID_END,$SID_DT6"
if send_udp 5501 "sr3-nf-counter"; then
	ok "packet delivered with counter rules"
else
	bad "packet delivery with counter rules failed"
fi
in_count=$(count_for sr3-outer-in)
fwd_count=$(count_for sr3-inner-fwd)
outer_fwd=$(count_for sr3-outer-fwd)
echo "COUNTER outer_input=${in_count:-0} outer_forward=${outer_fwd:-0} inner_forward=${fwd_count:-0}"
if [ "${in_count:-0}" -gt 0 ]; then
	ok "outer SRv6 packet traversed INPUT counter"
else
	echo "NOTE: outer SRv6 packet did not traverse INPUT; PREROUTING is the measured boundary"
fi
if [ "${fwd_count:-0}" -gt 0 ]; then
	ok "decapsulated inner packet traversed FORWARD counter"
else
	bad "decapsulated inner packet did not traverse FORWARD counter"
fi

echo "=== outer PREROUTING visibility ==="
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d 2001:db8:ffff::/48 -m comment --comment sr3-outer-pre -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
set_encap_route "$SID_END,$SID_DT6"
send_udp 5507 "sr3-nf-pre-counter" >/dev/null 2>&1 || true
pre_count=$(count_mangle_for sr3-outer-pre)
echo "COUNTER outer_prerouting=${pre_count:-0}"
if [ "${pre_count:-0}" -gt 0 ]; then
	ok "outer SRv6 packet is visible in mangle PREROUTING"
else
	bad "outer SRv6 packet is not visible in mangle PREROUTING"
fi
$IP netns exec r2 ip6tables -t mangle -I PREROUTING 1 -d 2001:db8:ffff::/48 -j DROP
send_udp 5508 "sr3-nf-pre-drop" >/dev/null 2>&1 || true
if grep -q 'TIMEOUT' /tmp/sr3-nf-sr3-nf-pre-drop.recv 2>/dev/null; then
	ok "mangle PREROUTING DROP prevents service delivery"
else
	bad "mangle PREROUTING DROP did not prevent service delivery"
fi
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1

echo "=== outer DROP boundary ==="
$IP netns exec r2 ip6tables -t mangle -I PREROUTING 1 -d 2001:db8:ffff::/48 -j DROP
if send_udp 5502 "sr3-nf-outer-drop"; then
	if grep -q 'TIMEOUT' /tmp/sr3-nf-sr3-nf-outer-drop.recv 2>/dev/null; then
		ok "outer DROP prevents service delivery"
	else
		bad "outer DROP did not prevent service delivery"
	fi
else
	skip "outer DROP test sender failed"
fi
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1
$IP netns exec r2 ip6tables -t mangle -F PREROUTING

echo "=== locator-prefix filtering ==="
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d 2001:db8:ffff::/48 -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d 2001:db8:eeee::/48 -j DROP
set_encap_route "$SID_END,$SID_DT6"
send_udp 5503 "sr3-nf-locator-ok" >/dev/null 2>&1 || true
if grep -q 'RECEIVED' /tmp/sr3-nf-sr3-nf-locator-ok.recv 2>/dev/null; then
	ok "locator-prefix allow delivered valid SID"
else
	bad "locator-prefix allow dropped valid SID"
fi
set_encap_route "$SID_BAD"
send_udp 5504 "sr3-nf-locator-bad" >/dev/null 2>&1 || true
if grep -q 'TIMEOUT' /tmp/sr3-nf-sr3-nf-locator-bad.recv 2>/dev/null; then
	ok "locator-prefix filter dropped unauthorized SID"
else
	bad "locator-prefix filter did not drop unauthorized SID"
fi
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1

echo "=== inner-packet policy ==="
$IP netns exec r2 ip6tables -I FORWARD 1 -d "$SERVICE" -j DROP
set_encap_route "$SID_END,$SID_DT6"
send_udp 5505 "sr3-nf-inner-drop" >/dev/null 2>&1 || true
if grep -q 'TIMEOUT' /tmp/sr3-nf-sr3-nf-inner-drop.recv 2>/dev/null; then
	ok "inner FORWARD DROP prevents service delivery"
else
	bad "inner FORWARD DROP did not prevent service delivery (inner bypass?)"
fi
$IP netns exec r2 ip6tables -D FORWARD 1

echo "=== fail-closed policy ==="
$IP netns exec r2 ip6tables -F
$IP netns exec r2 ip6tables -t mangle -F PREROUTING
$IP netns exec r2 ip6tables -P INPUT ACCEPT
$IP netns exec r2 ip6tables -P FORWARD DROP
$IP netns exec r2 ip6tables -P OUTPUT ACCEPT
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d 2001:db8:ffff::/48 -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -j DROP
$IP netns exec r2 ip6tables -A FORWARD -p udp -d "$SERVICE" -j ACCEPT
set_encap_route "$SID_END,$SID_DT6"
send_udp 5506 "sr3-nf-failclosed" >/dev/null 2>&1 || true
if grep -q 'RECEIVED' /tmp/sr3-nf-sr3-nf-failclosed.recv 2>/dev/null; then
	ok "fail-closed policy with explicit allows delivered"
else
	bad "fail-closed policy blocked the explicitly allowed path"
fi

dmesg_issues
result "$NAME"
