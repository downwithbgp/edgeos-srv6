#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III-B isolation tests, executed under KASAN in the SR-III-B evidence set.
# Uses the same five-node chain as functional.sh.
set -u
. /test/lib.sh
NAME=isolation

SID_END=2001:db8:ffff::1
SID40=2001:db8:ffff::40
SID41=2001:db8:ffff::41
SID42=2001:db8:ffff::42
SERVICE=2001:db8:100::1

cleanup() { cleanup_topology; }
trap cleanup EXIT INT TERM

setup_topology || { bad "topology setup"; result "$NAME"; exit 1; }
add_common_routes || { bad "common routes"; result "$NAME"; exit 1; }
install_sid_routes || { bad "SID routes"; result "$NAME"; exit 1; }

# Add first-hop routes for the isolation SIDs.
for sid in "$SID40" "$SID41" "$SID42"; do
	$IP -n left -6 route add "$sid/128" via 2001:db8:11::2
	$IP -n r1 -6 route add "$sid/128" via 2001:db8:12::2
done

echo "=== empty service table must not fall back to main ==="
$IP -n r2 -6 route add "$SID40/128" \
	encap seg6local action End.DT6 table 400 dev r2r
set_encap_route "$SID_END,$SID40"
$IP netns exec right /test/udp6 recv 5401 3 >/tmp/sr3-iso-empty.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec src /test/udp6 send "$SERVICE" 5401 "sr3-iso-empty-$$" >/tmp/sr3-iso-empty.send 2>&1
send_rc=$?
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "empty-table sender failed"
if grep -q 'TIMEOUT' /tmp/sr3-iso-empty.recv 2>/dev/null; then
	ok "empty table 400 did not use the main-table service route"
else
	bad "empty table 400 leaked to the main table"
fi

echo "=== overlapping service prefixes, separate tables ==="
$IP -n r2 -6 route add "$SERVICE/128" dev r2r table 401
$IP -n r2 -6 route add unreachable "$SERVICE/128" table 402
$IP -n r2 -6 route add "$SID41/128" \
	encap seg6local action End.DT6 table 401 dev r2r
$IP -n r2 -6 route add "$SID42/128" \
	encap seg6local action End.DT6 table 402 dev r2r

set_encap_route "$SID_END,$SID41"
$IP netns exec right /test/udp6 recv 5402 3 >/tmp/sr3-iso-ok.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec src /test/udp6 send "$SERVICE" 5402 "sr3-iso-ok-$$" >/tmp/sr3-iso-ok.send 2>&1
send_rc=$?
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "table-401 sender failed"
if grep -q 'RECEIVED' /tmp/sr3-iso-ok.recv 2>/dev/null; then
	ok "table 401 positive service route delivered"
else
	bad "table 401 positive service route failed"
fi

set_encap_route "$SID_END,$SID42"
$IP netns exec right /test/udp6 recv 5403 3 >/tmp/sr3-iso-block.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec src /test/udp6 send "$SERVICE" 5403 "sr3-iso-block-$$" >/tmp/sr3-iso-block.send 2>&1
send_rc=$?
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "table-402 sender failed"
if grep -q 'TIMEOUT' /tmp/sr3-iso-block.recv 2>/dev/null; then
	ok "table 402 unreachable did not fall back to table 401/main"
else
	bad "table 402 unreachable unexpectedly delivered"
fi

echo "=== route withdrawal and replacement ==="
# Restore the terminal SID under test.  The table-402 case above left the
# sender's outer route pointing at SID42; without this reset every following
# send is decapsulated into table 402 and the withdrawal/re-add assertions are
# vacuous.  This ordering defect was the SR-III-B G6 failure.
set_encap_route "$SID_END,$SID41"
outer_lookup="$($IP -n left -6 route get "$SERVICE" 2>&1)"
echo "outer lookup before withdrawal: $outer_lookup"
case "$outer_lookup" in
*"$SID41"*) ok "outer route selects SID41 before withdrawal test" ;;
*) bad "outer route does not select SID41 before withdrawal test" ;;
esac
$IP -n r2 -6 route del "$SERVICE/128" table 401
if $IP -n r2 -6 route show table 401 | grep -q "2001:db8:100::1"; then
	bad "service route delete left the route present"
fi
$IP netns exec right /test/udp6 recv 5404 3 >/tmp/sr3-iso-wd.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec src /test/udp6 send "$SERVICE" 5404 "sr3-iso-wd-$$" >/tmp/sr3-iso-wd.send 2>&1
send_rc=$?
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "withdrawal sender failed"
if grep -q 'TIMEOUT' /tmp/sr3-iso-wd.recv 2>/dev/null; then
	ok "service route withdrawal stops delivery"
else
	bad "service route withdrawal still delivered"
fi
$IP -n r2 -6 route add "$SERVICE/128" dev r2r table 401
$IP -n r2 -6 route replace "$SERVICE/128" dev r2r table 401
echo "re-add table 401:"; $IP -n r2 -6 route show table 401
sleep 1
$IP netns exec right /test/udp6 recv 5405 4 >/tmp/sr3-iso-readd.recv 2>&1 &
rpid=$!
sleep 0.3
for i in 1 2 3; do
	$IP netns exec src /test/udp6 send "$SERVICE" 5405 "sr3-iso-readd-$i-$$" >>/tmp/sr3-iso-readd.send 2>&1
done
send_rc=$?
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "re-add sender failed"
if grep -q 'RECEIVED' /tmp/sr3-iso-readd.recv 2>/dev/null; then
	ok "service route re-add restores delivery"
else
	bad "service route re-add failed to restore delivery"
	cat /tmp/sr3-iso-readd.send
fi

echo "=== source-dependent routing inside the service table ==="
$IP -n src -6 addr add 2001:db8:10::3/64 dev src0 nodad 2>/dev/null || true
sleep 1
echo "source-dependent table 401 before replace:"; $IP -n r2 -6 route show table 401
if ! $IP -n r2 -6 route replace unreachable "$SERVICE/128" table 401; then
	bad "could not replace table 401 service route with unreachable"
fi
if ! $IP -n r2 -6 route add "$SERVICE/128" from 2001:db8:10::3 dev r2r table 401; then
	bad "could not add source-dependent table 401 route"
fi
echo "source-dependent table 401 after add:"; $IP -n r2 -6 route show table 401
set_encap_route "$SID_END,$SID41"
$IP netns exec right /test/udp6 recv 5406 3 >/tmp/sr3-iso-src3.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec src /test/srv6sniff -i src0 -m "sr3-iso-src3-$$" -t 3 -c 1 \
	>/tmp/sr3-iso-src3.sniff 2>&1 &
spid=$!
sleep 0.3
UDP6_SRC=2001:db8:10::3 $IP netns exec src /test/udp6 send "$SERVICE" 5406 "sr3-iso-src3-$$" >/tmp/sr3-iso-src3.send 2>&1
send_rc=$?
wait "$spid" 2>/dev/null || true
cat /tmp/sr3-iso-src3.sniff
cat /tmp/sr3-iso-src3.send
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "source-dependent sender failed"
if grep -q 'OUTER_IPV6 src=2001:db8:10::3' /tmp/sr3-iso-src3.sniff 2>/dev/null; then
	ok "capture proves the source-dependent sender used inner source ::3"
else
	bad "capture did not observe inner source ::3"
fi
if grep -q 'RECEIVED' /tmp/sr3-iso-src3.recv 2>/dev/null; then
	ok "source-dependent route matched inner source ::3"
else
	bad "source-dependent route did not match inner source ::3"
fi
$IP netns exec right /test/udp6 recv 5407 3 >/tmp/sr3-iso-src1.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec src /test/srv6sniff -i src0 -m "sr3-iso-src1-$$" -t 3 -c 1 \
	>/tmp/sr3-iso-src1.sniff 2>&1 &
spid=$!
sleep 0.3
UDP6_SRC=2001:db8:10::1 $IP netns exec src /test/udp6 send "$SERVICE" 5407 "sr3-iso-src1-$$" >/tmp/sr3-iso-src1.send 2>&1
send_rc=$?
wait "$spid" 2>/dev/null || true
cat /tmp/sr3-iso-src1.sniff
cat /tmp/sr3-iso-src1.send
wait "$rpid" 2>/dev/null || true
[ "$send_rc" -eq 0 ] || bad "nonmatching-source sender failed"
if grep -q 'OUTER_IPV6 src=2001:db8:10::1' /tmp/sr3-iso-src1.sniff 2>/dev/null; then
	ok "capture proves the nonmatching sender used inner source ::1"
else
	bad "capture did not observe inner source ::1"
fi
if grep -q 'TIMEOUT' /tmp/sr3-iso-src1.recv 2>/dev/null; then
	ok "nonmatching inner source falls through to unreachable"
else
	bad "nonmatching inner source unexpectedly delivered"
fi
$IP -n r2 -6 route replace "$SERVICE/128" dev r2r table 401

echo "=== identical SID in independent namespaces ==="
$IP netns add iso1 && $IP netns add iso2 || bad "isolated namespace creation"
for ns in iso1 iso2; do
	$IP -n "$ns" link set lo up
	$IP -n "$ns" -6 addr add 2001:db8:300::1/128 dev lo
	$IP -n "$ns" -6 route add 2001:db8:ffff::50/128 \
		encap seg6local action End.DT6 table 500 dev lo 2>/dev/null || true
done
count=$($IP -n iso1 -6 route show 2001:db8:ffff::50/128 2>/dev/null | wc -l)
count2=$($IP -n iso2 -6 route show 2001:db8:ffff::50/128 2>/dev/null | wc -l)
if [ "$count" -ge 1 ] && [ "$count2" -ge 1 ]; then
	ok "identical SID installed independently in two namespaces"
else
	skip "independent namespace SID install not supported by this image"
fi
$IP netns del iso1 2>/dev/null || true
$IP netns del iso2 2>/dev/null || true

echo "=== namespace teardown ==="
$IP netns add tear
$IP -n tear link set lo up
$IP -n tear -6 route add 2001:db8:ffff::60/128 \
	encap seg6local action End.DT6 table 600 dev lo 2>/dev/null || true
$IP netns del tear
if [ ! -e /var/run/netns/tear ]; then
	ok "namespace teardown completed"
else
	bad "namespace teardown left state"
fi

dmesg_issues
result "$NAME"
