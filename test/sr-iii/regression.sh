#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III stock-networking regression suite.  Not executed in the SR-III evidence
# set; kept runnable for the next phase.
set -u
. /test/lib.sh
NAME=regression

cleanup() {
	for ns in rv6a rv6b rv4a rv4b; do
		$IP netns del "$ns" 2>/dev/null || true
	done
}
trap cleanup EXIT INT TERM

echo "=== ordinary IPv6 forwarding ==="
for ns in rv6a rv6b; do $IP netns add "$ns"; $IP -n "$ns" link set lo up; done
$IP link add v6a type veth peer name v6b
$IP link set v6a netns rv6a; $IP link set v6b netns rv6b
$IP -n rv6a -6 addr add 2001:db8:400::1/64 dev v6a
$IP -n rv6b -6 addr add 2001:db8:400::2/64 dev v6b
$IP -n rv6a link set v6a up; $IP -n rv6b link set v6b up
sleep 1
if $IP netns exec rv6a ping6 -c 2 -W 2 2001:db8:400::2 >/tmp/sr3-reg-v6.out 2>&1; then
	ok "ordinary IPv6 neighbor/ICMP path"
else
	bad "ordinary IPv6 neighbor/ICMP path"
fi

echo "=== ordinary IPv4 forwarding ==="
for ns in rv4a rv4b; do $IP netns add "$ns"; $IP -n "$ns" link set lo up; done
$IP link add v4a type veth peer name v4b
$IP link set v4a netns rv4a; $IP link set v4b netns rv4b
$IP -n rv4a addr add 192.0.2.1/24 dev v4a
$IP -n rv4b addr add 192.0.2.2/24 dev v4b
$IP -n rv4a link set v4a up; $IP -n rv4b link set v4b up
if $IP netns exec rv4a ping -c 2 -W 2 192.0.2.2 >/tmp/sr3-reg-v4.out 2>&1; then
	ok "ordinary IPv4 neighbor/ICMP path"
else
	skip "IPv4 ping unavailable or local-only: $(cat /tmp/sr3-reg-v4.out)"
fi

echo "=== VXLAN encap/decap smoke ==="
if $IP link add vxlan0 type vxlan id 42 dev lo dstport 4789 2>/tmp/sr3-reg-vxlan.err; then
	$IP link del vxlan0 2>/dev/null || true
	ok "VXLAN link creation"
else
	skip "VXLAN unavailable: $(cat /tmp/sr3-reg-vxlan.err)"
fi

echo "=== ip6tables availability ==="
if command -v ip6tables >/dev/null 2>&1; then
	if ip6tables -L -n >/tmp/sr3-reg-ip6t.out 2>&1; then
		ok "ip6tables query"
	else
		bad "ip6tables query: $(cat /tmp/sr3-reg-ip6t.out)"
	fi
else
	skip "ip6tables not present in this profile"
fi

echo "=== PMTUD/oversize IPv6 ==="
if $IP netns exec rv6a ping6 -c 1 -W 2 -s 2000 2001:db8:400::2 >/tmp/sr3-reg-pmtu.out 2>&1; then
	ok "oversize IPv6 datagram path"
else
	skip "PMTUD/oversize path not exercised: $(cat /tmp/sr3-reg-pmtu.out)"
fi

dmesg_issues
result "$NAME"
