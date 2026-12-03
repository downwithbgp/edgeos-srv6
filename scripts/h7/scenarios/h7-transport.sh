#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H8-06: legacy router as SRv6 transport/intermediate endpoint.
# The legacy 4.14.54 guest forwards an SRv6-encapsulated packet between two
# isolated logical routers without terminating it and without any VRF.
# The egress endpoint (right) is a local namespace with the qualified module;
# this proves transit participation only, not a VRF service PE function.
IP=/sbin/ip
PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); echo "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); echo "FAIL: $*"; }

make_pair() {
	$IP link add type veth || return 1
	$IP link set veth0 name "$1" || return 1
	$IP link set veth1 name "$2" || return 1
}
make_pair wan0 left0
make_pair out0 right0
$IP netns add left 2>/dev/null || true
$IP netns add right 2>/dev/null || true
$IP link set left0 netns left
$IP link set right0 netns right
$IP -6 addr add 2001:db8:10::2/64 dev wan0
$IP -6 addr add 2001:db8:20::1/64 dev out0
$IP -n left -6 addr add 2001:db8:10::1/64 dev left0
$IP -n right -6 addr add 2001:db8:20::2/64 dev right0
$IP link set wan0 up; $IP link set out0 up
$IP -n left link set left0 up; $IP -n left link set lo up
$IP -n right link set right0 up; $IP -n right link set lo up
echo 1 > /proc/sys/net/ipv6/conf/all/forwarding
# Transit interfaces keep seg6_enabled=0: the SRH is forwarded opaquely.
$IP netns exec right sh -c 'echo 1 > /proc/sys/net/ipv6/conf/right0/seg6_enabled'
$IP netns exec right sh -c 'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding'
$IP netns exec left sh -c 'echo 1 > /proc/sys/net/ipv6/conf/left0/seg6_enabled'

# Egress endpoint in the right namespace: table-based End.DT6 + service.
$IP -n right link add svc0 type dummy 2>/dev/null || true
$IP -n right link set svc0 up
$IP -n right -6 addr add 2001:db8:bb::10/64 dev svc0
$IP -n right -6 route replace 2001:db8:300::1/128 encap seg6local \
	action End.DT6 table 300 dev svc0
$IP -n right -6 route replace 2001:db8:bb::/64 dev svc0 table 300

# Transport path: left -> this guest (forward only) -> right.
$IP -n left -6 route replace 2001:db8:300::/48 via 2001:db8:10::2
$IP -6 route replace 2001:db8:300::/48 via 2001:db8:20::2
$IP -n left -6 route replace 2001:db8:bb::/64 encap seg6 mode encap \
	segs 2001:db8:300::1 dev left0

echo "=== path sanity ==="
$IP -n left -6 route replace 2001:db8:20::/64 via 2001:db8:10::2
echo "left ping right: $(ping6 -c 1 -W 2 2001:db8:20::2 2>&1 | tail -1)"
$IP netns exec left ping6 -c 1 -W 2 2001:db8:20::2 2>&1 | tail -2
echo "left route get SID: $($IP netns exec left $IP -6 route get 2001:db8:300::1 2>&1)"
echo "right SID: $($IP -n right -6 route show 2001:db8:300::1/128 2>&1)"
echo "=== transport forwarding ==="
$IP -n right /test/udp6 recv 4789 6 >/tmp/recv.out 2>&1 &
rpid=$!
sleep 1
$IP -n left /test/udp6 send 2001:db8:bb::10 4789 H7-TRANSPORT 128 \
	>/tmp/send.out 2>&1
wait "$rpid"
if grep -q '^RECEIVED' /tmp/recv.out; then
	ok "SRv6 packet traversed the legacy router without termination"
else
	bad "SRv6 packet did not traverse the legacy router"
fi
echo "  host SID route: $($IP -6 route show 2001:db8:300::1/128 2>&1)"
echo "  host transit route: $($IP -6 route show 2001:db8:300::/48 2>&1)"
if [ -z "$($IP -6 route show 2001:db8:300::1/128 2>/dev/null)" ]; then
	ok "the legacy router holds no local SID for the transit prefix"
else
	bad "the legacy router terminated the transit prefix"
fi

echo "H7TRANS_RESULT pass=$PASS fail=$FAIL"
