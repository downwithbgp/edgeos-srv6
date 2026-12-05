#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III stock negative controls.  Must run with ipv6.ko loaded and srv6_core
# absent.
set -u
. /test/lib.sh
NAME=negative

cleanup() {
	$IP netns del neg 2>/dev/null || true
}
trap cleanup EXIT INT TERM

$IP netns add neg 2>/dev/null || true
$IP -n neg link set lo up

if $IP -n neg -6 route add 2001:db8:100::1/128 \
	encap seg6local action End.DT6 table 100 dev lo >/tmp/sr3-neg-local.out 2>&1; then
	bad "seg6local route accepted without srv6_core"
elif grep -q 'lwt encapsulation type not supported' /tmp/sr3-neg-local.out; then
	ok "seg6local route rejected with expected lwt error"
else
	bad "seg6local rejection was not the expected lwt error: $(cat /tmp/sr3-neg-local.out)"
fi

if $IP -n neg -6 route add 2001:db8:2::1/128 \
	encap seg6 mode encap segs 2001:db8:100::1 dev lo >/tmp/sr3-neg-encap.out 2>&1; then
	bad "seg6 encap route accepted without srv6_core"
elif grep -q 'lwt encapsulation type not supported' /tmp/sr3-neg-encap.out; then
	ok "seg6 encap route rejected with expected lwt error"
else
	bad "seg6 rejection was not the expected lwt error: $(cat /tmp/sr3-neg-encap.out)"
fi

result "$NAME"
