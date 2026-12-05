#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H7 legacy transport reference node (Malta 4.14.54).
#
# The node is a plain IPv6 router between two modern SRv6 PEs.  It carries
# ordinary IPv6, transparent SRv6 transit and two explicitly configured local
# SIDs (End and End.X).  It uses no Linux VRF devices.
IP=/sbin/ip
PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); echo "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); echo "FAIL: $*"; }
note() { echo "INFO: $*"; }

echo "=== H7 legacy transport reference ==="
$IP link set lo up
$IP link set eth0 up 2>/dev/null || bad "eth0 missing"
$IP link set eth1 up 2>/dev/null || bad "eth1 missing"
$IP -6 addr add 2001:db8:12::2/64 dev eth0 2>/dev/null || true
$IP -6 addr add 2001:db8:23::1/64 dev eth1 2>/dev/null || true
echo 1 > /proc/sys/net/ipv6/conf/all/forwarding
echo 0 > /proc/sys/net/ipv6/conf/all/accept_ra 2>/dev/null || true
echo 1 > /proc/sys/net/ipv6/conf/eth0/seg6_enabled 2>/dev/null || \
	bad "eth0 seg6_enabled unavailable"
echo 1 > /proc/sys/net/ipv6/conf/eth1/seg6_enabled 2>/dev/null || \
	bad "eth1 seg6_enabled unavailable"
echo 1 > /proc/sys/net/ipv6/conf/eth0/forwarding 2>/dev/null || true
echo 1 > /proc/sys/net/ipv6/conf/eth1/forwarding 2>/dev/null || true

# Locator reachability is static on the transport node; the PEs learn each
# other's locators dynamically via BGP through this node.
$IP -6 route add 2001:db8:1:1::/64 via 2001:db8:12::1 dev eth0 2>/dev/null || true
$IP -6 route add 2001:db8:2:2::/64 via 2001:db8:23::2 dev eth1 2>/dev/null || true

# Local SIDs for the transport qualification.  End advances the SRH; End.X
# forwards to the PE2 underlay neighbor.  The frozen legacy kernel accepts
# nh6 and silently ignores the oif attribute.
$IP -6 route add 2001:db8:55:0::1/128 encap seg6local action End dev eth0
if [ $? -eq 0 ]; then ok "End SID installed"; else bad "End SID install"; fi
$IP -6 route add 2001:db8:55:0::2/128 encap seg6local action End.X \
	nh6 2001:db8:23::2 oif eth1 dev eth0
if [ $? -eq 0 ]; then ok "End.X SID installed"; else bad "End.X SID install"; fi

echo "LEGACY_END_ROUTE $($IP -6 route show 2001:db8:55:0::1/128)"
echo "LEGACY_ENDX_ROUTE $($IP -6 route show 2001:db8:55:0::2/128)"
echo "LEGACY_ALL_FORWARDING $(cat /proc/sys/net/ipv6/conf/all/forwarding)"
echo "LEGACY_ALL_SEG6 $(cat /proc/sys/net/ipv6/conf/all/seg6_enabled)"
echo "LEGACY_DEFAULT_SEG6 $(cat /proc/sys/net/ipv6/conf/default/seg6_enabled)"
echo "LEGACY_ETH0_SEG6 $(cat /proc/sys/net/ipv6/conf/eth0/seg6_enabled)"
echo "LEGACY_ETH1_SEG6 $(cat /proc/sys/net/ipv6/conf/eth1/seg6_enabled)"

vrf_count=0
for i in /sys/class/net/*; do
	case "$i" in
	*/vrf*) vrf_count=$((vrf_count + 1)) ;;
	esac
done
echo "LEGACY_VRF_COUNT=$vrf_count"
if [ "$vrf_count" -eq 0 ]; then ok "no Linux VRF devices"; else bad "VRF devices present"; fi
echo "LEGACY_RESULT pass=$PASS fail=$FAIL"
echo "LEGACY_READY"

while :; do
	sleep 5
done
