#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H7-C: dynamic locator reachability on the legacy reference router.
# R1 (this guest, 4.14.54) peers with R2 (modern container) over an isolated
# IPv6 BGP session.  R3 (second modern container) originates a locator that
# R2 relays.  The service SID is static/native; only the locator reachability
# is dynamic.  No VPN service provisioning is claimed.
#
# Serial markers let the host correlate the container receiver log:
#   H7C_LEARNED / H7C_WITHDRAWN / H7C_RESTORED / H7C_RESTARTED
# and the datagram markers H7C-D1..D4.

IP=/sbin/ip
FRR=/usr/lib/edgeos-frr/10.7.1/bin
PASS=0
FAIL=0
SKIP=0
ok() { PASS=$((PASS + 1)); echo "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); echo "FAIL: $*"; }
skip() { SKIP=$((SKIP + 1)); echo "SKIP: $*"; }
note() { echo "INFO: $*"; }

vt() { $FRR/vtysh "$@" 2>&1; }
route_line() { $IP -6 route show "$1" 2>/dev/null | head -1; }

start_frr() {
	mkdir -p /run/edgeos-frr/frr /run/edgeos-frr/lib/frr /var/tmp/frr
	$FRR/mgmtd --log stdout --log-level debug -i /run/edgeos-frr/mgmtd.pid \
		-u root -g root >/tmp/mgmtd.out 2>&1 &
	sleep 2
	$FRR/zebra -f /etc/frr/zebra.conf --log stdout --log-level debug \
		-i /run/edgeos-frr/zebra.pid -z /run/edgeos-frr/zserv.api \
		-u root -g root >/tmp/zebra.out 2>&1 &
	sleep 2
	$FRR/staticd --log stdout --log-level debug \
		-i /run/edgeos-frr/staticd.pid -z /run/edgeos-frr/zserv.api \
		-u root -g root >/tmp/staticd.out 2>&1 &
	sleep 1
	$FRR/bgpd -f /etc/frr/bgpd.conf --log stdout --log-level debug \
		-i /run/edgeos-frr/bgpd.pid -z /run/edgeos-frr/zserv.api \
		-u root -g root >/tmp/bgpd.out 2>&1 &
	sleep 2
}

restart_bgpd() {
	[ -f /run/edgeos-frr/bgpd.pid ] && kill "$(cat /run/edgeos-frr/bgpd.pid)" 2>/dev/null
	sleep 2
	$FRR/bgpd -f /etc/frr/bgpd.conf --log stdout --log-level debug \
		-i /run/edgeos-frr/bgpd.pid -z /run/edgeos-frr/zserv.api \
		-u root -g root >/tmp/bgpd-restart.out 2>&1 &
	sleep 3
}

wait_frr() {
	i=0
	while [ $i -lt 90 ]; do
		d="$(vt -c 'show daemons' 2>/dev/null)"
		if echo "$d" | grep -q mgmtd && echo "$d" | grep -q zebra \
			&& echo "$d" | grep -q staticd \
			&& echo "$d" | grep -q bgpd; then
			return 0
		fi
		sleep 1
		i=$((i + 1))
	done
	echo "FRR registration timeout: $d"
	return 1
}

wait_route() {
	# wait_route PREFIX SECONDS
	i=0
	while [ $i -lt "$2" ]; do
		[ -n "$(route_line "$1")" ] && return 0
		sleep 1
		i=$((i + 1))
	done
	return 1
}

wait_route_gone() {
	i=0
	while [ $i -lt "$2" ]; do
		[ -z "$(route_line "$1")" ] && return 0
		sleep 1
		i=$((i + 1))
	done
	return 1
}

send() {
	# send MARKER
	/test/udp6 send 2001:db8:bb::10 4789 "$1" 64 >/tmp/send.out 2>&1
	echo "SENT $1 rc=$?"
}

echo "=== H7-C dynamic locator reachability ==="
$IP -6 addr add 2001:db8:1::1/64 dev eth0 2>/dev/null
$IP link set eth0 up
$IP link set lo up

echo "=== start FRR ==="
start_frr
if ! wait_frr; then
	echo "H7C_RESULT fail=1 pass=0"
	exit 1
fi
ok "mgmtd, zebra, staticd and bgpd registered"

$FRR/vtysh >/tmp/bgp-conf.out 2>&1 <<'VTY'
configure terminal
router bgp 65001
bgp router-id 10.0.0.1
no bgp ebgp-requires-policy
no bgp default ipv4-unicast
neighbor 2001:db8:1::2 remote-as 65002
neighbor 2001:db8:1::2 timers 3 9
address-family ipv6 unicast
neighbor 2001:db8:1::2 activate
exit-address-family
end
VTY
cat /tmp/bgp-conf.out
sleep 3

echo "=== session establishment / locator receipt ==="
if wait_route 2001:db8:300::/48 120; then
	ok "dynamically learned locator 2001:db8:300::/48 reached the kernel FIB"
else
	bad "locator 2001:db8:300::/48 was not learned"
fi
learned="$(route_line 2001:db8:300::/48)"
echo "  learned route: ${learned:-<none>}"
case "$learned" in
	*"proto bgp"*) ok "BGP-learned locator carries proto bgp" ;;
	*) bad "learned locator does not carry proto bgp" ;;
esac
echo "  route get 2001:db8:300::1:"
$IP -6 route get 2001:db8:300::1 2>&1
vt -c 'show bgp ipv6 unicast summary'
vt -c 'show ipv6 route 2001:db8:300::/48'
echo "H7C_LEARNED"

echo "=== SRv6 delivery over the dynamic locator ==="
$IP -6 route replace 2001:db8:bb::/64 encap seg6 mode encap \
	segs 2001:db8:300::1 dev eth0 proto 99
send H7C-D1
sleep 2

echo "=== locator withdrawal ==="
if wait_route_gone 2001:db8:300::/48 150; then
	ok "locator withdrawal removed the kernel route"
else
	bad "locator withdrawal did not remove the kernel route"
fi
echo "H7C_WITHDRAWN"
send H7C-D2
sleep 2

echo "=== locator restoration ==="
if wait_route 2001:db8:300::/48 120; then
	ok "locator restoration reinstalled the kernel route"
else
	bad "locator restoration did not reinstall the kernel route"
fi
echo "H7C_RESTORED"
send H7C-D3
sleep 2

echo "=== bgpd restart and reconvergence ==="
restart_bgpd
$FRR/vtysh >/tmp/bgp-reapply.out 2>&1 <<'VTY'
configure terminal
router bgp 65001
bgp router-id 10.0.0.1
no bgp ebgp-requires-policy
no bgp default ipv4-unicast
neighbor 2001:db8:1::2 remote-as 65002
neighbor 2001:db8:1::2 timers 3 9
address-family ipv6 unicast
neighbor 2001:db8:1::2 activate
exit-address-family
end
VTY
sleep 5
if wait_frr && wait_route 2001:db8:300::/48 120; then
	ok "bgpd restart reconverged and the locator route returned"
else
	bad "bgpd restart did not reconverge"
fi
echo "H7C_RESTARTED"
send H7C-D4
sleep 2
vt -c 'show bgp ipv6 unicast summary'

echo "H7C_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
