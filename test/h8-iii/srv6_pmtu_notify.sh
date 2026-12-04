#!/bin/bash
# SPDX-License-Identifier: GPL-2.0
#
# Regression test: an oversized packet handed to an LWT seg6 encapsulation
# route must be reported to the original sender with an ICMPv6 Packet Too Big.
#
# Rationale.  For an LWT seg6 encap route the packet is expanded inside
# seg6_output_core() before dst_output() runs, so the egress MTU check in
# __ip6_finish_output()/ip6_fragment() sees the *encapsulated* skb.  When the
# outer packet does not fit, the ICMPv6 error that results quotes the outer
# header and is addressed to the outer source -- the tunnel ingress itself.
# Nothing relays it to the inner sender, unlike ip6_tnl (which checks the MTU
# in ip6_tnl_xmit() before pushing the outer header and relays downstream PTBs
# in ip6_tnl_err()).  The inner sender therefore never learns and black-holes.
#
# The test asserts the required behaviour, so it fails on an affected
# kernel/configuration and passes once the effective inner MTU is advertised on
# the encapsulation route (or the kernel relays the error).
#
#   SELFTEST_SCENARIO=lwt      SRv6 LWT encapsulation (default).  The assertion
#                             is the required behaviour, so this exits 1 on an
#                             affected kernel and would exit 0 on a corrected one.
#   SELFTEST_SCENARIO=ip6ip6   the same assertion through an ip6ip6 tunnel, which
#                             does notify the inner sender.  This is the positive
#                             control that proves the assertion is satisfiable.
#
# Note: advertising the effective inner MTU on the encapsulation route does not
# help -- IPv6 forwarding no longer honours per-route MTU metrics -- so there is
# no configuration-only correction for the LWT path.  That is why the control
# changes the encapsulation mechanism rather than a route attribute.
#
# Topology (all namespaces, no external dependency):
#
#   ns_src 2001:db8:1::1/64 --- 2001:db8:1::2 ns_rtr 2001:db8:2::1 --- 2001:db8:2::2 ns_dst
#                                      |
#                                      +-- 2001:db8:cafe::1/128 encap seg6 segs 2001:db8:100::1
#                                          2001:db8:100::1/128 via 2001:db8:2::2
#   ns_dst decaps 2001:db8:100::1 with End.DT6 and owns 2001:db8:cafe::1/128 on lo
#
set -u

NS_SRC=h8iii-src; NS_RTR=h8iii-rtr; NS_DST=h8iii-dst
SID=2001:db8:100::1; DEST=2001:db8:cafe::1
SRC_MAC=02:00:00:00:00:11; RTR_R0_MAC=02:00:00:00:00:12
RTR_R1_MAC=02:00:00:00:00:13; DST_MAC=02:00:00:00:00:14
UNDERLAY_MTU=1500; SRV6_OVERHEAD=64
INNER_MTU=$((UNDERLAY_MTU - SRV6_OVERHEAD))
SCENARIO=${SELFTEST_SCENARIO:-lwt}

cleanup()
{
	for n in "$NS_SRC" "$NS_RTR" "$NS_DST"; do
		ip netns del "$n" 2>/dev/null
	done
}

fail() { echo "FAIL: $*"; exit 1; }
pass() { echo "PASS: $*"; }

setup()
{
	ip netns add "$NS_SRC" || return 1
	ip netns add "$NS_RTR" || return 1
	ip netns add "$NS_DST" || return 1

	ip link add veth-s0 netns "$NS_SRC" type veth peer name veth-r0 netns "$NS_RTR"
	ip link add veth-r1 netns "$NS_RTR" type veth peer name veth-d0 netns "$NS_DST"
	ip -n "$NS_SRC" link set veth-s0 address "$SRC_MAC"
	ip -n "$NS_RTR" link set veth-r0 address "$RTR_R0_MAC"
	ip -n "$NS_RTR" link set veth-r1 address "$RTR_R1_MAC"
	ip -n "$NS_DST" link set veth-d0 address "$DST_MAC"

	ip -n "$NS_SRC" link set veth-s0 up
	ip -n "$NS_SRC" addr add 2001:db8:1::1/64 dev veth-s0 nodad
	ip -n "$NS_SRC" -6 route add "$DEST"/128 via 2001:db8:1::2

	ip -n "$NS_RTR" link set veth-r0 up
	ip -n "$NS_RTR" addr add 2001:db8:1::2/64 dev veth-r0 nodad
	ip -n "$NS_RTR" link set veth-r1 up
	ip -n "$NS_RTR" addr add 2001:db8:2::1/64 dev veth-r1 nodad
	ip netns exec "$NS_RTR" sysctl -qw net.ipv6.conf.all.forwarding=1
	ip netns exec "$NS_RTR" sysctl -qw net.ipv6.conf.all.seg6_enabled=1
	ip -n "$NS_RTR" link set veth-r0 mtu "$UNDERLAY_MTU"

	# Forwarding mechanism under test.
	if [ "$SCENARIO" = "ip6ip6" ]; then
		ip -n "$NS_RTR" -6 tunnel add tun6 mode ip6ip6 \
			local 2001:db8:1::2 remote 2001:db8:2::2 ttl 64
		ip -n "$NS_RTR" link set tun6 up
		ip -n "$NS_RTR" link set tun6 mtu "$INNER_MTU"
		ip -n "$NS_RTR" -6 route add "$DEST"/128 dev tun6
		ip -n "$NS_RTR" -6 route add "$SID"/128 via 2001:db8:2::2 dev veth-r1
		# mirror tunnel so the destination can decapsulate
		ip -n "$NS_DST" -6 tunnel add tun6 mode ip6ip6 \
			local 2001:db8:2::2 remote 2001:db8:1::2 ttl 64
		ip -n "$NS_DST" link set tun6 up
	else
		ip -n "$NS_RTR" -6 route add "$DEST"/128 \
			encap seg6 mode encap segs "$SID" dev veth-r0
		ip -n "$NS_RTR" -6 route add "$SID"/128 via 2001:db8:2::2 dev veth-r1
	fi

	ip -n "$NS_DST" link set veth-d0 up
	ip -n "$NS_DST" addr add 2001:db8:2::2/64 dev veth-d0 nodad
	ip -n "$NS_DST" addr add "$DEST"/128 dev lo nodad
	if [ "$SCENARIO" != "ip6ip6" ]; then
		ip -n "$NS_DST" -6 route add "$SID"/128 \
			encap seg6local action End.DT6 table 255 dev veth-d0
	fi
	ip -n "$NS_DST" -6 route add 2001:db8:1::/64 via 2001:db8:2::1

	ip -n "$NS_SRC" -6 neigh add 2001:db8:1::2 dev veth-s0 lladdr "$RTR_R0_MAC" nud permanent
	ip -n "$NS_RTR" -6 neigh add 2001:db8:1::1 dev veth-r0 lladdr "$SRC_MAC" nud permanent
	ip -n "$NS_RTR" -6 neigh add 2001:db8:2::2 dev veth-r1 lladdr "$DST_MAC" nud permanent
	ip -n "$NS_DST" -6 neigh add 2001:db8:2::1 dev veth-d0 lladdr "$RTR_R1_MAC" nud permanent
}

# $1: payload size.  Prints the ping output.
probe() { ip netns exec "$NS_SRC" ping -M do -s "$1" -c 1 -W 3 "$DEST" 2>&1; }

if [ "$(id -u)" -ne 0 ]; then
	echo "SKIP: need root privileges"
	exit 4
fi
for tool in ip ping sysctl; do
	command -v "$tool" >/dev/null || { echo "SKIP: $tool not found"; exit 4; }
done

trap cleanup EXIT
cleanup
setup || fail "topology setup failed"

echo "scenario=$SCENARIO kernel=$(uname -r) inner_mtu=$INNER_MTU"
echo "ENCAP_ROUTE $(ip -n "$NS_RTR" -6 route show "$DEST"/128)"
echo "ROUTE_GET $(ip -n "$NS_RTR" -6 route get "$DEST" | head -1)"

# Positive forwarding control: a packet below the inner MTU must deliver.
if probe 1300 | grep -q "1 received"; then
	pass "positive control: a 1300-byte DF packet is delivered"
else
	fail "positive control: a 1300-byte DF packet was not delivered"
fi

# Discriminating PMTUD assertion: a packet that fits the underlay but not
# the encapsulation must be reported to the sender and must not deliver.
OUT=$(probe 1400)
if echo "$OUT" | grep -q "1 received"; then
	fail "an oversized packet was delivered; the inner MTU is not enforced"
fi
if echo "$OUT" | grep -qi "packet too big\|message too long"; then
	pass "an oversized packet is reported to the sender with ICMPv6 PTB"
	exit 0
fi

echo "DEFECT: the oversized packet was dropped without any ICMPv6 PTB"
echo "        reaching the original sender (the tunnel ingress consumed it)"
exit 1
