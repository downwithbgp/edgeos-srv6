#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-IV-B B3: program a classic table-based End.DT6 SID through FRR 10.7.1
# (vtysh/mgmtd -> zebra -> staticd -> ZAPI -> kernel) in the Malta 4.14.54
# reference guest, using the B2-qualified sr0 dummy anchor, and verify actual
# forwarding.  No physical hardware and no production state are touched.
set -u

IP=/sbin/ip
FRR=/usr/lib/edgeos-frr/10.7.1/bin
SID=2001:db8:ffff:10::
LOC=srivb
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
	for d in mgmtd zebra staticd; do
		pf="/run/edgeos-frr/$d.pid"
		[ -f "$pf" ] && kill "$(cat "$pf")" 2>/dev/null || true
	done
	for ns in src dst; do
		$IP netns del "$ns" 2>/dev/null || true
	done
}
trap cleanup EXIT INT TERM

make_veth_pair() {
	a="$1"
	b="$2"
	$IP link add type veth || return 1
	$IP link set veth0 name "$a" || return 1
	$IP link set veth1 name "$b" || return 1
}

setup_topology() {
	$IP link add sr0 type dummy || return 1
	$IP link set sr0 up || return 1
	$IP link set lo up || return 1
	$IP link set eth0 up 2>/dev/null || true
	$IP netns add src || return 1
	$IP netns add dst || return 1
	$IP -n src link set lo up || return 1
	$IP -n dst link set lo up || return 1
	make_veth_pair src0 in0 || return 1
	$IP link set src0 netns src || return 1
	make_veth_pair out0 dst0 || return 1
	$IP link set dst0 netns dst || return 1
	$IP -n src -6 addr add 2001:db8:10::1/64 dev src0 || return 1
	$IP -6 addr add 2001:db8:10::2/64 dev in0 || return 1
	$IP -6 addr add 2001:db8:13::1/64 dev out0 || return 1
	$IP -n dst -6 addr add 2001:db8:13::2/64 dev dst0 || return 1
	$IP -n dst -6 addr add "$SERVICE/64" dev dst0 || return 1
	$IP -n src link set src0 up || return 1
	$IP -n dst link set dst0 up || return 1
	$IP link set in0 up || return 1
	$IP link set out0 up || return 1
	echo 1 > /proc/sys/net/ipv6/conf/all/forwarding || return 1
	$IP -6 route add "$SERVICE/128" dev out0 table 254 || return 1
	$IP -n src -6 route add "$SID/128" via 2001:db8:10::2 || return 1
	$IP -n src -6 route add "$SERVICE/128" encap seg6 mode encap \
		segs "$SID" dev src0 || return 1
	sleep 2
	return 0
}

frr_alive() {
	for d in mgmtd zebra staticd; do
		pf="/run/edgeos-frr/$d.pid"
		[ -f "$pf" ] || return 1
		pid="$(cat "$pf")"
		ps | grep -q "^ *$pid " || return 1
	done
	return 0
}

start_frr() {
	mkdir -p /run/frr /run/edgeos-frr /run/edgeos-frr/frr \
		/run/edgeos-frr/lib/frr /var/tmp/frr /var/run/frr /var/log
	$FRR/mgmtd --log stdout --log-level debug \
		-i /run/edgeos-frr/mgmtd.pid -u root -g root \
		>/tmp/mgmtd.out 2>&1 &
	sleep 2
	$FRR/zebra -f /etc/frr/zebra.conf --log stdout --log-level debug \
		-i /run/edgeos-frr/zebra.pid -z /run/edgeos-frr/zserv.api \
		-u root -g root >/tmp/zebra.out 2>&1 &
	sleep 2
	$FRR/staticd --log stdout --log-level debug \
		-i /run/edgeos-frr/staticd.pid -z /run/edgeos-frr/zserv.api \
		-u root -g root >/tmp/staticd.out 2>&1 &
	sleep 3
}

vtysh_out() {
	label="$1"
	shift
	echo "--- vtysh $label ---"
	$FRR/vtysh "$@" 2>&1
	echo "--- end vtysh $label ---"
}

route_line() {
	$IP -6 route show "$SID/128" 2>/dev/null | head -1
}

route_type() {
	line="$(route_line)"
	case "$line" in
	"") echo none ;;
	unreachable*) echo unreachable ;;
	*) echo unicast ;;
	esac
}

forward_once() {
	$IP netns exec dst /test/udp6 recv "$PORT" 5 >/tmp/recv.out 2>&1 &
	rpid=$!
	sleep 1
	$IP netns exec src /test/udp6 send "$SERVICE" "$PORT" frr-sid 128 \
		>/tmp/send.out 2>&1
	wait "$rpid"
	grep -q '^RECEIVED' /tmp/recv.out
}

dump_logs() {
	echo "=== mgmtd log (tail) ==="
	tail -80 /tmp/mgmtd.out 2>/dev/null
	echo "=== zebra SRv6/ZAPI/netlink lines ==="
	grep -iE 'srv6|sid|zapi|seg6|netlink|route.*(add|install)|error|warn' \
		/tmp/zebra.out 2>/dev/null | tail -120
	echo "=== staticd SRv6 lines ==="
	grep -iE 'srv6|sid|zapi|seg6|error|warn|locator' \
		/tmp/staticd.out 2>/dev/null | tail -120
	echo "=== zebra log (tail) ==="
	tail -80 /tmp/zebra.out 2>/dev/null
	echo "=== staticd log (tail) ==="
	tail -80 /tmp/staticd.out 2>/dev/null
}

echo "=== topology ==="
if ! setup_topology; then
	bad "topology setup"
	dmesg
	echo "SRIVB_FRR_SID_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
	exit 1
fi
ok "sr0 dummy anchor and src/rt/dst topology"

echo "=== kernel SID route must be absent before FRR ==="
pre_line="$(route_line)"
echo "  sID route before FRR: ${pre_line:-<none>}"
if [ -z "$pre_line" ]; then
	ok "no SID route before FRR configuration"
else
	bad "SID route present before FRR configuration"
fi

echo "=== start FRR ==="
start_frr
if frr_alive; then
	ok "mgmtd, zebra and staticd are running"
else
	bad "FRR daenaes did not start"
	dump_logs
	echo "SRIVB_FRR_SID_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
	exit 1
fi

echo "=== enable debug ==="
$FRR/vtysh -c 'debug zebra srv6' -c 'debug zebra zapi' \
	-c 'debug zebra dplane' -c 'debug static srv6' 2>&1

echo "=== zebra locator ==="
$FRR/vtysh >/tmp/vtysh-locator.out 2>&1 <<EOF
configure terminal
segment-routing
srv6
locators
locator $LOC
prefix 2001:db8:ffff::/48
exit
exit
exit
exit
end
EOF
cat /tmp/vtysh-locator.out
sleep 2
locator_show="$(vtysh_out "locator" -c 'show segment-routing srv6 locator')"
echo "$locator_show"
if echo "$locator_show" | grep -q "$LOC"; then
	ok "zebra locator $LOC is present"
else
	bad "zebra locator $LOC is missing"
fi

echo "=== staticd uDT6 SID ==="
$FRR/vtysh >/tmp/vtysh-sid.out 2>&1 <<EOF
configure terminal
segment-routing
srv6
static-sids
sid $SID/128 locator $LOC behavior uDT6 vrf default
exit
exit
exit
end
EOF
cat /tmp/vtysh-sid.out
sleep 4
sid_show="$(vtysh_out "sid" -c 'show segment-routing srv6 sid')"
echo "$sid_show"
if echo "$sid_show" | grep -q "$SID"; then
	ok "staticd SID $SID is present"
else
	bad "staticd SID $SID is missing"
fi
vtysh_out "running-config" -c 'show running-config'
vtysh_out "frr-ipv6-route" -c 'show ipv6 route'

echo "=== kernel SID route ==="
sid_line="$(route_line)"
type="$(route_type)"
echo "  sID route after FRR: ${sid_line:-<none>}"
if [ -n "$sid_line" ]; then
	ok "FRR installed a SID route in the kernel"
else
	bad "FRR did not install a SID route in the kernel"
fi
if [ "$type" = unicast ]; then
	ok "SID route type is unicast"
elif [ "$type" = unreachable ]; then
	bad "SID route type is unreachable"
else
	bad "SID route type is $type"
fi
if echo "$sid_line" | grep -q 'dev sr0'; then
	ok "SID route is anchored on sr0"
else
	bad "SID route is not anchored on sr0"
fi
echo "--- table 254 routes ---"
$IP -6 route show table 254
echo "--- route get $SID ---"
$IP -6 route get "$SID" 2>&1

echo "=== End.DT6 forwarding through the FRR-installed SID ==="
if forward_once; then
	ok "End.DT6 forwarding through the FRR-installed SID"
	echo "  recv: $(grep '^RECEIVED' /tmp/recv.out | head -1)"
else
	bad "End.DT6 forwarding through the FRR-installed SID"
	echo "  send: $(cat /tmp/send.out)"
	echo "  recv: $(cat /tmp/recv.out)"
fi

echo "=== SID withdrawal ==="
$FRR/vtysh >/tmp/vtysh-sid-del.out 2>&1 <<EOF
configure terminal
segment-routing
srv6
static-sids
no sid $SID/128
exit
exit
exit
end
EOF
cat /tmp/vtysh-sid-del.out
sleep 3
post_line="$(route_line)"
echo "  sID route after withdrawal: ${post_line:-<none>}"
if [ -z "$post_line" ]; then
	ok "SID withdrawal removed the kernel route"
else
	bad "SID route survived withdrawal"
fi

echo "=== daemon evidence ==="
dump_logs

ISSUES="$(dmesg | grep -E 'BUG:|Oops|WARNING:|general protection|refcount_t|possible circular locking|list_del corruption|use-after-free' | grep -v 'debug enabled' || true)"
if [ -n "$ISSUES" ]; then
	echo "SRIVB_FRR_SID_DMESG_ISSUES"
	echo "$ISSUES"
	bad "kernel diagnostics reported issues"
else
	ok "no kernel diagnostics"
fi

echo "SRIVB_FRR_SID_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
[ "$FAIL" -eq 0 ]
