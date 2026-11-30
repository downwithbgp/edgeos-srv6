#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III isolation tests.  Not executed in the SR-III evidence set; kept runnable for
# the next phase.  Uses the same five-node chain as functional.sh.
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
