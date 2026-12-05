#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Modern-Linux native SRv6 reference smoke test (host kernel, isolated netns).
# This is Environment B's native reference, not legacy<->modern interop.
set -u
IP=/usr/sbin/ip
UDP6="${UDP6:-$PWD/.work/sr-ii/udp6}"
PASS=0; FAIL=0
ok(){ echo "PASS modern-native: $*"; PASS=$((PASS+1)); }
bad(){ echo "FAIL modern-native: $*"; FAIL=$((FAIL+1)); }
cleanup(){ for n in ml mr mright; do $IP netns del "$n" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM

for n in ml mr mright; do $IP netns add "$n" || exit 1; $IP -n "$n" link set lo up; done
$IP link add ml0 type veth peer name mr0
$IP link set ml0 netns ml; $IP link set mr0 netns mr
$IP link add mr1 type veth peer name mright0
$IP link set mr1 netns mr; $IP link set mright0 netns mright
$IP -n ml addr add 2001:db8:11::1/64 dev ml0
$IP -n mr addr add 2001:db8:11::2/64 dev mr0
$IP -n mr addr add 2001:db8:12::2/64 dev mr1
$IP -n mright addr add 2001:db8:12::1/64 dev mright0
for nd in "ml ml0" "mr mr0" "mr mr1" "mright mright0"; do set -- $nd; $IP -n "$1" link set "$2" up; done
sleep 2
$IP netns exec mr /bin/sh -c 'for f in all default mr0 mr1; do echo 1 > /proc/sys/net/ipv6/conf/$f/forwarding; done'
$IP netns exec mr /bin/sh -c 'cat /proc/sys/net/ipv6/conf/all/forwarding /proc/sys/net/ipv6/conf/mr1/forwarding'
$IP -n ml -6 route add 2001:db8:12::/64 via 2001:db8:11::2
$IP -n mright -6 route add 2001:db8:11::/64 via 2001:db8:12::2
$IP -n mr -6 route add 2001:db8:12::/64 dev mr1 table 100
$IP -n mr -6 route add 2001:db8:100::1/128 encap seg6local action End.DT6 table 100 dev mr1
$IP -n ml -6 route add 2001:db8:100::1/128 via 2001:db8:11::2
$IP -n ml -6 route add 2001:db8:12::1/128 encap seg6 mode encap segs 2001:db8:100::1 dev ml0
$IP -n mr -6 route show table 100
$IP -n mr -6 route get table 100 2001:db8:12::1 || true
$IP netns exec mr timeout 5 tcpdump -n -i mr1 -c 2 -vv ip6 >/tmp/modern-mr1.txt 2>&1 &
TP=$!
$IP netns exec mr timeout 5 tcpdump -n -i mr0 -c 2 -vv ip6 >/tmp/modern-mr0.txt 2>&1 &
TP0=$!
$IP netns exec mright "$UDP6" recv 5101 5 >/tmp/modern-recv.out 2>&1 &
RP=$!
sleep 0.5
$IP netns exec ml "$UDP6" send 2001:db8:12::1 5101 modern-native >/tmp/modern-send.out 2>&1
wait "$RP"
wait "$TP" 2>/dev/null || true
wait "$TP0" 2>/dev/null || true
echo '--- mr1 capture ---'; cat /tmp/modern-mr1.txt 2>/dev/null
echo '--- mr0 capture ---'; cat /tmp/modern-mr0.txt 2>/dev/null
$IP -n mr -6 neigh show
if grep -q 'RECEIVED' /tmp/modern-recv.out; then ok "native End.DT6 UDP delivery"; else bad "$(cat /tmp/modern-recv.out)"; fi
if $IP -n ml -6 route get 2001:db8:12::1 | grep -q seg6; then ok "native encap route lookup"; else bad "native route lookup"; fi
echo "MODERN_NATIVE_RESULT pass=$PASS fail=$FAIL"
[ "$FAIL" -eq 0 ]
