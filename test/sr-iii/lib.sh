#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Shared SR-III legacy-guest test helpers.  BusyBox ash compatible.
IP=/sbin/ip
PASS=0
FAIL=0
SKIP=0

ok() {
	echo "PASS: $*"
	PASS=$((PASS + 1))
}

bad() {
	echo "FAIL: $*"
	FAIL=$((FAIL + 1))
}

skip() {
	echo "SKIP: $*"
	SKIP=$((SKIP + 1))
}

result() {
	name="$1"
	echo "SRIII_${name}_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
	[ "$FAIL" -eq 0 ]
}

cleanup_topology() {
	for ns in src left r1 r2 right modern svc; do
		$IP netns del "$ns" 2>/dev/null || true
	done
}

ns_exec() {
	ns="$1"
	shift
	$IP netns exec "$ns" "$@"
}

sysctl_fwd() {
	for ns in left r1 r2; do
		$IP netns exec "$ns" sh -c \
			'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding' || return 1
	done
}

# Five-node chain used by functional, isolation and lifecycle tests:
#   src -- left(encap) -- r1(intermediate SID) -- r2(terminal SID) -- right
# Each link is a veth pair moved into the endpoint namespaces.
setup_topology() {
	cleanup_topology
	for ns in src left r1 r2 right; do
		$IP netns add "$ns" || return 1
		$IP -n "$ns" link set lo up || return 1
	done

	$IP link add src0 type veth peer name left0 || return 1
	$IP link set src0 netns src || return 1
	$IP link set left0 netns left || return 1
	$IP link add left1 type veth peer name r1l || return 1
	$IP link set left1 netns left || return 1
	$IP link set r1l netns r1 || return 1
	$IP link add r1r type veth peer name r2l || return 1
	$IP link set r1r netns r1 || return 1
	$IP link set r2l netns r2 || return 1
	$IP link add r2r type veth peer name right0 || return 1
	$IP link set r2r netns r2 || return 1
	$IP link set right0 netns right || return 1

	$IP -n src -6 addr add 2001:db8:10::1/64 dev src0 || return 1
	$IP -n left -6 addr add 2001:db8:10::2/64 dev left0 || return 1
	$IP -n left -6 addr add 2001:db8:11::1/64 dev left1 || return 1
	$IP -n r1 -6 addr add 2001:db8:11::2/64 dev r1l || return 1
	$IP -n r1 -6 addr add 2001:db8:12::1/64 dev r1r || return 1
	$IP -n r2 -6 addr add 2001:db8:12::2/64 dev r2l || return 1
	$IP -n r2 -6 addr add 2001:db8:13::1/64 dev r2r || return 1
	$IP -n right -6 addr add 2001:db8:13::2/64 dev right0 || return 1
	$IP -n right -6 addr add 2001:db8:100::1/64 dev right0 || return 1

	for nd in "src src0" "left left0" "left left1" "r1 r1l" "r1 r1r" \
		  "r2 r2l" "r2 r2r" "right right0"; do
		set -- $nd
		$IP -n "$1" link set "$2" up || return 1
	done
	sysctl_fwd || return 1
	# Let duplicate address detection and neighbour discovery settle.
	sleep 2
	return 0
}

add_common_routes() {
	# Source and return path.
	$IP -n src -6 route add 2001:db8:100::1/128 via 2001:db8:10::2 || return 1
	$IP -n right -6 route add 2001:db8:10::/64 via 2001:db8:13::1 || return 1
	$IP -n right -6 route add 2001:db8:100::1/128 dev right0 || return 1

	# left is the SRv6 ingress; it needs a route to every first SID.
	for sid in 2001:db8:ffff::1 2001:db8:ffff::2 2001:db8:ffff::3 \
		   2001:db8:ffff::10 2001:db8:ffff::11; do
		$IP -n left -6 route add "$sid/128" via 2001:db8:11::2 || return 1
	done
	# r1 can reach the terminal SIDs and the intermediate service network.
	for sid in 2001:db8:ffff::10 2001:db8:ffff::11; do
		$IP -n r1 -6 route add "$sid/128" via 2001:db8:12::2 || return 1
	done
	$IP -n r1 -6 route add 2001:db8:100::1/128 via 2001:db8:12::2 || return 1
	# Return path for bidirectional TCP/ICMPv6 tests.
	$IP -n r1 -6 route add 2001:db8:10::/64 via 2001:db8:11::1 || return 1
	$IP -n r2 -6 route add 2001:db8:10::/64 via 2001:db8:12::1 || return 1
	return 0
}

install_sid_routes() {
	# Intermediate endpoints on r1.
	$IP -n r1 -6 route add 2001:db8:ffff::1/128 \
		encap seg6local action End dev r1r || return 1
	$IP -n r1 -6 route add 2001:db8:ffff::2/128 \
		encap seg6local action End.X nh6 2001:db8:12::2 dev r1r || return 1
	$IP -n r1 -6 route add 2001:db8:ffff::3/128 \
		encap seg6local action End.T table 200 dev r1r || return 1
	$IP -n r1 -6 route add 2001:db8:ffff::10/128 via 2001:db8:12::2 table 200 || return 1

	# Terminal endpoints on r2.
	$IP -n r2 -6 route add 2001:db8:ffff::10/128 \
		encap seg6local action End.DT6 table 100 dev r2r || return 1
	$IP -n r2 -6 route add 2001:db8:ffff::11/128 \
		encap seg6local action End.DX6 nh6 2001:db8:13::2 dev r2r || return 1
	$IP -n r2 -6 route add 2001:db8:100::1/128 dev r2r table 100 || return 1
	$IP -n r2 -6 route add 2001:db8:100::1/128 via 2001:db8:13::2 || return 1
	return 0
}

set_encap_route() {
	segs="$1"
	$IP -n left -6 route replace 2001:db8:100::1/128 \
		encap seg6 mode encap segs "$segs" dev left1
}

delete_sid_routes() {
	$IP -n r1 -6 route del 2001:db8:ffff::1/128 2>/dev/null || true
	$IP -n r1 -6 route del 2001:db8:ffff::2/128 2>/dev/null || true
	$IP -n r1 -6 route del 2001:db8:ffff::3/128 2>/dev/null || true
	$IP -n r1 -6 route del 2001:db8:ffff::10/128 table 200 2>/dev/null || true
	$IP -n r2 -6 route del 2001:db8:ffff::10/128 2>/dev/null || true
	$IP -n r2 -6 route del 2001:db8:ffff::11/128 2>/dev/null || true
	$IP -n r2 -6 route del 2001:db8:100::1/128 table 100 2>/dev/null || true
	$IP -n r2 -6 route del 2001:db8:100::1/128 2>/dev/null || true
}

# Start a capture; caller stores the PID.  Captures are bounded by -t.
start_sniff() {
	out="$1"
	iface="$2"
	marker="$3"
	timeout="${4:-2}"
	/test/srv6sniff -i "$iface" -m "$marker" -t "$timeout" -c 1 >"$out" 2>&1 &
	echo $!
}

dmesg_issues() {
	dmesg | grep -E 'BUG:|Oops|WARNING:|KASAN|general protection|refcount_t|possible circular locking|list_del corruption|use-after-free' | grep -v 'RCU callback double-/use-after-free debug enabled' || true
}
