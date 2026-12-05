#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-II legacy QEMU functional/lifecycle tests.
# Run after ipv6.ko and srv6_core.ko are loaded.
set -u
PASS=0
FAIL=0
SKIP=0

ok() { echo "PASS: $*"; PASS=$((PASS + 1)); }
bad() { echo "FAIL: $*"; FAIL=$((FAIL + 1)); }
skip() { echo "SKIP: $*"; SKIP=$((SKIP + 1)); }
run() { echo "+ $*"; "$@"; }

cleanup() {
	for ns in left router right; do
		/sbin/ip netns del "$ns" 2>/dev/null || true
	done
}
trap cleanup EXIT INT TERM

# Duplicate registration must fail cleanly.
if insmod /lib/modules/srv6_core.ko 2>/tmp/dup-insmod.out; then
	bad "duplicate insmod unexpectedly succeeded"
else
	ok "duplicate registration rejected: $(cat /tmp/dup-insmod.out)"
fi

# ---------------------------------------------------------------------------
# Topology:
#   left  -- l0/r0 -- router -- r1/l1 -- right
#   left 2001:db8:1::1/64, router 2001:db8:1::2/64 and 2001:db8:2::2/64
#   right 2001:db8:2::1/64
# ---------------------------------------------------------------------------
for ns in left router right; do
	/sbin/ip netns add "$ns" || { bad "netns add $ns"; exit 1; }
	/sbin/ip -n "$ns" link set lo up
done

/sbin/ip link add l0 type veth peer name r0 || bad "veth l0/r0"
/sbin/ip link set l0 netns left
/sbin/ip link set r0 netns router
/sbin/ip link add r1 type veth peer name l1 || bad "veth r1/l1"
/sbin/ip link set r1 netns router
/sbin/ip link set l1 netns right

/sbin/ip -n left addr add 2001:db8:1::1/64 dev l0
/sbin/ip -n router addr add 2001:db8:1::2/64 dev r0
/sbin/ip -n router addr add 2001:db8:2::2/64 dev r1
/sbin/ip -n right addr add 2001:db8:2::1/64 dev l1
for nsdev in "left l0" "router r0" "router r1" "right l1"; do
	set -- $nsdev
	/sbin/ip -n "$1" link set "$2" up
done

/sbin/ip netns exec router /bin/sh -c 'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding'
sleep 1

/sbin/ip -n left -6 route add 2001:db8:2::/64 via 2001:db8:1::2
/sbin/ip -n right -6 route add 2001:db8:1::/64 via 2001:db8:2::2
/sbin/ip -n left -6 route add 2001:db8:100::1/128 via 2001:db8:1::2

# Basic native forwarding control (no SRv6 route yet).
sleep 1
if /sbin/ip netns exec left ping6 -c 3 -W 2 2001:db8:2::1 >/tmp/native.out 2>&1; then
	ok "native IPv6 forwarding control"
else
	bad "native IPv6 forwarding control: $(cat /tmp/native.out)"
fi

# ---------------------------------------------------------------------------
# Table-based End.DT6.
# ---------------------------------------------------------------------------
/sbin/ip -n router -6 route add 2001:db8:2::/64 dev r1 table 100
/sbin/ip -n router -6 route add 2001:db8:100::1/128 \
	encap seg6local action End.DT6 table 100 dev r1
if [ $? -eq 0 ]; then
	ok "End.DT6 SID installed"
else
	bad "End.DT6 SID installation"
fi

/sbin/ip -n left -6 route add 2001:db8:2::1/128 \
	encap seg6 mode encap segs 2001:db8:100::1 dev l0
if [ $? -eq 0 ]; then
	ok "SEG6 encapsulation route installed"
else
	bad "SEG6 encapsulation route installation"
fi

# Capture the outer packet while sending one UDP datagram.
/sbin/ip netns exec router timeout 5 /test/sniff6 r0 >/tmp/outer.txt 2>&1 &
SNIFF_PID=$!
sleep 1
/sbin/ip netns exec right /test/udp6 recv 5001 5 >/tmp/recv1.out 2>&1 &
RECV_PID=$!
sleep 0.3
/sbin/ip netns exec left /test/udp6 send 2001:db8:2::1 5001 srii-basic >/tmp/send1.out 2>&1
wait "$RECV_PID"
if grep -q 'RECEIVED 10 bytes' /tmp/recv1.out 2>/dev/null; then
	ok "encapsulated UDP delivered through End.DT6"
else
	bad "encapsulated UDP delivery: $(cat /tmp/recv1.out 2>/dev/null)"
fi
wait "$SNIFF_PID" 2>/dev/null || true
if grep -q 'SNIFF_SRH' /tmp/outer.txt 2>/dev/null; then
	ok "outer packet contains an IPv6 SRH"
else
	bad "outer packet capture did not show an SRH: $(head -5 /tmp/outer.txt 2>/dev/null)"
fi
echo "--- outer capture ---"
cat /tmp/outer.txt 2>/dev/null

# `/sbin/ip route get` should reflect the SRv6 encap route.
if /sbin/ip -n left -6 route get 2001:db8:2::1 2>/dev/null | grep -q 'seg6'; then
	ok "route lookup reports seg6 encapsulation"
else
	bad "route lookup does not report seg6 encapsulation"
fi

# Installation-only smoke tests for the other supported actions.  These do
# not claim forwarding qualification.
check_install() {
	local name="$1" sid="$2"
	shift 2
	if /sbin/ip -n router -6 route add "$sid/128" 		encap seg6local "$@" dev r1 >/tmp/install.out 2>&1; then
		ok "$name SID installed (installation only)"
	else
		bad "$name SID installation: $(cat /tmp/install.out)"
	fi
	/sbin/ip -n router -6 route del "$sid/128" 2>/dev/null || true
}
check_install "End" 2001:db8:110::1 action End
check_install "End.X" 2001:db8:111::1 action End.X nh6 2001:db8:2::1
check_install "End.T" 2001:db8:112::1 action End.T table 100
check_install "End.DX6" 2001:db8:113::1 action End.DX6 nh6 2001:db8:2::1
check_install "End.DX4" 2001:db8:114::1 action End.DX4 nh4 192.0.2.1

# ---------------------------------------------------------------------------
# Table isolation: table 200 must not fall back to table 100.
# ---------------------------------------------------------------------------
/sbin/ip -n router -6 route add unreachable 2001:db8:2::/64 table 200
/sbin/ip -n router -6 route add 2001:db8:200::1/128 \
	encap seg6local action End.DT6 table 200 dev r1
/sbin/ip -n left -6 route add 2001:db8:200::1/128 via 2001:db8:1::2
/sbin/ip -n left -6 route add 2001:db8:2::99/128 \
	encap seg6 mode encap segs 2001:db8:200::1 dev l0
/sbin/ip netns exec right /test/udp6 recv 5002 3 >/tmp/recv2.out 2>&1 &
RECV2_PID=$!
sleep 0.3
/sbin/ip netns exec left /test/udp6 send 2001:db8:2::99 5002 srii-isolated >/tmp/send2.out 2>&1
wait "$RECV2_PID"
if grep -q 'TIMEOUT' /tmp/recv2.out 2>/dev/null; then
	ok "table 200 unreachable route did not fall back to table 100"
else
	bad "table isolation: $(cat /tmp/recv2.out 2>/dev/null)"
fi
if /sbin/ip -n router -6 route show table 200 2>/dev/null | grep -q 'unreachable'; then
	ok "table 200 route present and separate"
else
	bad "table 200 route missing"
fi

# ---------------------------------------------------------------------------
# Module lifecycle: active SID must pin the module.
# ---------------------------------------------------------------------------
if rmmod srv6_core 2>/tmp/rmmod-busy.out; then
	bad "rmmod succeeded while SRv6 routes were active"
else
	ok "rmmod refused while SRv6 routes were active: $(cat /tmp/rmmod-busy.out)"
fi

# Remove SIDs/routes, then unload.
/sbin/ip -n left -6 route del 2001:db8:2::1/128 2>/dev/null || true
/sbin/ip -n left -6 route del 2001:db8:2::99/128 2>/dev/null || true
/sbin/ip -n left -6 route del 2001:db8:100::1/128 2>/dev/null || true
/sbin/ip -n left -6 route del 2001:db8:200::1/128 2>/dev/null || true
/sbin/ip -n router -6 route del 2001:db8:100::1/128 2>/dev/null || true
/sbin/ip -n router -6 route del 2001:db8:200::1/128 2>/dev/null || true
/sbin/ip -n router -6 route flush table 100 2>/dev/null || true
/sbin/ip -n router -6 route flush table 200 2>/dev/null || true
sleep 0.2

if rmmod srv6_core 2>/tmp/rmmod-clean.out; then
	ok "rmmod succeeded after route cleanup"
else
	bad "rmmod failed after route cleanup: $(cat /tmp/rmmod-clean.out)"
fi

# ---------------------------------------------------------------------------
# Repeated load/unload.
# ---------------------------------------------------------------------------
if insmod /lib/modules/srv6_core.ko 2>/tmp/insmod2.out; then
	ok "repeated insmod"
else
	bad "repeated insmod: $(cat /tmp/insmod2.out)"
fi
if rmmod srv6_core 2>/tmp/rmmod2.out; then
	ok "repeated rmmod"
else
	bad "repeated rmmod: $(cat /tmp/rmmod2.out)"
fi

# ---------------------------------------------------------------------------
# Stress: forwarding while replacing the SRv6 route.  This is a smoke test,
# not a substitute for the seeded stress suite.
# ---------------------------------------------------------------------------
if insmod /lib/modules/srv6_core.ko 2>/tmp/insmod3.out; then
	/sbin/ip -n router -6 route add 2001:db8:2::/64 dev r1 table 100
	/sbin/ip -n router -6 route add 2001:db8:100::1/128 \
		encap seg6local action End.DT6 table 100 dev r1
	/sbin/ip -n left -6 route add 2001:db8:2::1/128 \
		encap seg6 mode encap segs 2001:db8:100::1 dev l0
	(
		i=0
		while [ "$i" -lt 20 ]; do
			/sbin/ip -n left -6 route replace 2001:db8:2::1/128 \
				encap seg6 mode encap segs 2001:db8:100::1 dev l0 \
				>/dev/null 2>&1 || true
			i=$((i + 1))
		done
	) &
	REPLACE_PID=$!
	i=0
	while [ "$i" -lt 10 ]; do
		/sbin/ip netns exec left ping6 -c 1 -W 1 2001:db8:2::1 >/dev/null 2>&1 || true
		i=$((i + 1))
	done
	wait "$REPLACE_PID" 2>/dev/null || true
	ok "route-replacement stress loop completed"
else
	bad "stress insmod failed: $(cat /tmp/insmod3.out)"
fi

echo "SRII_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
[ "$FAIL" -eq 0 ]
