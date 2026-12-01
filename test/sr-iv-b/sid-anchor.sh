#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-IV-B B2: SID route-anchor qualification in the Malta 4.14.54 legacy
# reference.  The same topology and table-100 End.DT6 path is used for every
# anchor:
#
#   src -- veth -- rt (SID route dev ANCHOR, table 100) -- veth -- dst
#
# Measurements per anchor: installed route type, actual End.DT6 forwarding,
# administrative down/up, interface removal, route recovery and namespace
# teardown.  dummy.ko is loaded only in this disposable reference guest.
set -u

IP=/sbin/ip
SID=2001:db8:ffff::10
SERVICE=2001:db8:100::1
PORT=4789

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

cleanup() {
	for ns in src rt dst; do
		$IP netns del "$ns" 2>/dev/null || true
	done
}
trap cleanup EXIT INT TERM

module_ref() {
	awk '$1 == "srv6_core" { print $3 }' /proc/modules
}

anchor_dev() {
	case "$1" in
	dummy) echo sr0 ;;
	veth) echo anc0 ;;
	eth) echo eth0 ;;
	lo) echo lo ;;
	esac
}

# The vendor iproute2 in the reference image has no working veth peer parser
# ("Garbage instead of arguments \"peer ...\""), so try the known grammars and
# fall back to a kernel-auto-named pair followed by renames.
VETH_SYNTAX=""

veth_try() {
	syntax="$1"
	a="$2"
	b="$3"
	case "$syntax" in
	plain)
		$IP link add "$a" type veth peer name "$b" 2>/dev/null
		;;
	named)
		$IP link add name "$a" type veth peer name "$b" 2>/dev/null
		;;
	peeronly)
		$IP link add "$a" type veth peer "$b" 2>/dev/null
		;;
	auto)
		$IP link add type veth 2>/dev/null &&
			$IP link set veth0 name "$a" 2>/dev/null &&
			$IP link set veth1 name "$b" 2>/dev/null
		;;
	esac
	rc=$?
	if [ $rc -ne 0 ]; then
		$IP link del "$a" 2>/dev/null || true
		$IP link del veth0 2>/dev/null || true
		$IP link del veth1 2>/dev/null || true
	fi
	return $rc
}

make_veth_pair() {
	a="$1"
	b="$2"
	if [ -n "$VETH_SYNTAX" ]; then
		veth_try "$VETH_SYNTAX" "$a" "$b"
		return $?
	fi
	for syntax in plain named peeronly auto; do
		if veth_try "$syntax" "$a" "$b"; then
			VETH_SYNTAX="$syntax"
			echo "VETH_SYNTAX=$syntax"
			return 0
		fi
	done
	return 1
}

setup_case() {
	cleanup
	for ns in src rt dst; do
		$IP netns add "$ns" || return 1
		$IP -n "$ns" link set lo up || return 1
	done
	make_veth_pair src0 in0 || return 1
	$IP link set src0 netns src || return 1
	$IP link set in0 netns rt || return 1
	make_veth_pair out0 dst0 || return 1
	$IP link set out0 netns rt || return 1
	$IP link set dst0 netns dst || return 1
	$IP -n src -6 addr add 2001:db8:10::1/64 dev src0 || return 1
	$IP -n rt -6 addr add 2001:db8:10::2/64 dev in0 || return 1
	$IP -n rt -6 addr add 2001:db8:13::1/64 dev out0 || return 1
	$IP -n dst -6 addr add 2001:db8:13::2/64 dev dst0 || return 1
	$IP -n dst -6 addr add "$SERVICE/64" dev dst0 || return 1
	for spec in "src src0" "rt in0" "rt out0" "dst dst0"; do
		set -- $spec
		$IP -n "$1" link set "$2" up || return 1
	done
	$IP netns exec rt sh -c \
		'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding' || return 1
	$IP -n src -6 route add "$SID/128" via 2001:db8:10::2 || return 1
	$IP -n src -6 route add "$SERVICE/128" encap seg6 mode encap \
		segs "$SID" dev src0 || return 1
	$IP -n rt -6 route add "$SERVICE/128" dev out0 table 100 || return 1
	sleep 2
	return 0
}

anchor_create() {
	case "$1" in
	dummy)
		$IP -n rt link add sr0 type dummy || return 1
		$IP -n rt link set sr0 up || return 1
		;;
	veth)
		make_veth_pair anc0 anc1 || return 1
		$IP link set anc0 netns rt || return 1
		$IP link set anc1 netns rt || return 1
		$IP -n rt link set anc0 up || return 1
		$IP -n rt link set anc1 up || return 1
		;;
	eth)
		$IP link set eth0 netns rt || return 1
		$IP -n rt link set eth0 up || return 1
		;;
	lo)
		$IP -n rt link set lo up || return 1
		;;
	esac
}

anchor_destroy() {
	case "$1" in
	dummy|veth)
		$IP -n rt link del "$(anchor_dev "$1")" || return 1
		;;
	eth)
		$IP -n rt link set eth0 netns 1 || return 1
		;;
	lo)
		return 0
		;;
	esac
}

route_line() {
	$IP -n rt -6 route show "$SID/128" 2>/dev/null | head -1
}

route_type() {
	line="$(route_line)"
	case "$line" in
	"") echo none ;;
	unreachable*) echo unreachable ;;
	*) echo unicast ;;
	esac
}

install_sid() {
	dev="$(anchor_dev "$1")"
	$IP -n rt -6 route replace "$SID/128" encap seg6local action End.DT6 \
		table 100 dev "$dev" >/tmp/sid-install.out 2>&1
	rc=$?
	if [ $rc -ne 0 ]; then
		echo "install($dev): $(cat /tmp/sid-install.out)"
	fi
	return $rc
}

forward_once() {
	$IP netns exec dst /test/udp6 recv "$PORT" 4 >/tmp/recv.out 2>&1 &
	rpid=$!
	sleep 1
	$IP netns exec src /test/udp6 send "$SERVICE" "$PORT" anchor-payload 128 \
		>/tmp/send.out 2>&1
	wait "$rpid"
	grep -q '^RECEIVED' /tmp/recv.out
}

expect_route() {
	got="$(route_type)"
	echo "  route: $(route_line)"
	if [ "$got" = "$2" ]; then
		ok "$1: route type $got"
	else
		bad "$1: route type $got (expected $2)"
	fi
}

expect_forward() {
	if forward_once; then
		got=yes
		echo "  recv: $(grep '^RECEIVED' /tmp/recv.out | head -1)"
	else
		got=no
		echo "  send: $(cat /tmp/send.out)"
		echo "  recv: $(cat /tmp/recv.out)"
	fi
	if [ "$got" = "$2" ]; then
		ok "$1: End.DT6 forwarding $got"
	else
		bad "$1: End.DT6 forwarding $got (expected $2)"
	fi
}

run_case() {
	anchor="$1"
	want_type="$2"
	want_fwd="$3"
	dev="$(anchor_dev "$anchor")"

	echo "=== anchor $anchor ($dev) ==="
	if ! setup_case; then
		bad "$anchor: topology setup"
		return
	fi
	if ! anchor_create "$anchor"; then
		bad "$anchor: anchor creation"
		cleanup
		return
	fi
	if ! install_sid "$anchor"; then
		bad "$anchor: SID route install rejected"
		cleanup
		return
	fi
	sleep 1
	expect_route "$anchor" "$want_type"
	expect_forward "$anchor" "$want_fwd"

	echo "--- anchor $anchor: administrative transitions ---"
	if $IP -n rt link set "$dev" down 2>/dev/null; then
		sleep 1
		down_type="$(route_type)"
		echo "  route after down: $(route_line)"
		if forward_once; then
			down_fwd=yes
		else
			down_fwd=no
		fi
		if [ "$down_fwd" = no ]; then
			ok "$anchor: admin down stops End.DT6 forwarding (route $down_type)"
		else
			bad "$anchor: End.DT6 forwarding survived admin down"
		fi
		$IP -n rt link set "$dev" up 2>/dev/null || true
		sleep 1
		up_type="$(route_type)"
		if [ "$up_type" = none ]; then
			if install_sid "$anchor"; then
				up_type=reinstalled
			else
				bad "$anchor: route reinstall after admin up"
				cleanup
				return
			fi
		fi
		expect_forward "$anchor admin-up" "$want_fwd"
	else
		bad "$anchor: anchor link set down"
	fi

	echo "--- anchor $anchor: interface removal ---"
	if [ "$anchor" = lo ]; then
		skip "$anchor: interface removal (loopback is not removable)"
	else
		if anchor_destroy "$anchor"; then
			sleep 1
			removed_type="$(route_type)"
			echo "  route after removal: $(route_line)"
			if [ "$removed_type" = none ]; then
				ok "$anchor: interface removal discarded the SID route"
			else
				bad "$anchor: SID route survived interface removal (type $removed_type)"
			fi
			if ! anchor_create "$anchor"; then
				bad "$anchor: anchor recreation"
				cleanup
				return
			fi
			if install_sid "$anchor"; then
				sleep 1
				expect_forward "$anchor interface-recovery" "$want_fwd"
			else
				bad "$anchor: SID route reinstall after interface recovery"
			fi
		else
			bad "$anchor: interface removal"
		fi
	fi

	echo "--- anchor $anchor: namespace teardown ---"
	refs_before="$(module_ref)"
	cleanup
	sleep 1
	refs_after="$(module_ref)"
	echo "  module refs: ${refs_before:-?} -> ${refs_after:-missing}"
	if [ "${refs_after:-missing}" = "0" ]; then
		ok "$anchor: namespace teardown released all module references"
	else
		bad "$anchor: module references after teardown: ${refs_before:-?} -> ${refs_after:-missing}"
	fi
	if [ "$anchor" = eth ] && [ ! -e /sys/class/net/eth0 ]; then
		bad "$anchor: eth0 did not return to the root namespace"
	fi
}

run_case dummy unicast yes
run_case veth unicast yes
run_case eth unicast yes
run_case lo unreachable no

echo "=== unload ==="
if rmmod srv6_core; then
	ok "srv6_core unloaded after all teardown"
else
	bad "srv6_core unload after all teardown"
fi
if rmmod dummy; then
	ok "dummy unloaded after all teardown"
else
	bad "dummy unload after all teardown"
fi

ISSUES="$(dmesg | grep -E 'BUG:|Oops|WARNING:|general protection|refcount_t|possible circular locking|list_del corruption|use-after-free' | grep -v 'debug enabled' || true)"
if [ -n "$ISSUES" ]; then
	echo "SRIVB_ANCHOR_DMESG_ISSUES"
	echo "$ISSUES"
	bad "kernel diagnostics reported issues"
else
	ok "no kernel diagnostics"
fi

echo "SRIVB_ANCHOR_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
[ "$FAIL" -eq 0 ]
