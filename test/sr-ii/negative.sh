#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Negative control before the standalone SRv6 module is loaded.
set -u
PASS=0
FAIL=0

ok() { echo "PASS negative: $*"; PASS=$((PASS + 1)); }
bad() { echo "FAIL negative: $*"; FAIL=$((FAIL + 1)); }

/sbin/ip netns add neg 2>/dev/null || true
/sbin/ip -n neg link set lo up

if /sbin/ip -n neg -6 route add 2001:db8:100::1/128 \
	encap seg6local action End.DT6 table 100 dev lo >/tmp/neg-seg6local.out 2>&1; then
	bad "seg6local route accepted without the module"
else
	ok "seg6local route rejected without the module: $(cat /tmp/neg-seg6local.out)"
fi

if /sbin/ip -n neg -6 route add 2001:db8:2::1/128 \
	encap seg6 mode encap segs 2001:db8:100::1 dev lo >/tmp/neg-seg6.out 2>&1; then
	bad "seg6 encap route accepted without the module"
else
	ok "seg6 encap route rejected without the module: $(cat /tmp/neg-seg6.out)"
fi

/sbin/ip netns del neg 2>/dev/null || true
echo "SRII_NEGATIVE_PASS=$PASS SRII_NEGATIVE_FAIL=$FAIL"
[ "$FAIL" -eq 0 ]
