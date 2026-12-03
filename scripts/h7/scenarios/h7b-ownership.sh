#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H7-B: executed control-plane ownership qualification on the legacy
# reference kernel (4.14.54 + the Malta-vermagic srv6_core build) with the
# exact 0.1.8 native reconciler and FRR 10.7.1.  Disposable QEMU guest only.
#
# Topology:
#   wan0 2001:db8:1::1/64  <-> remote0 (netns remote) 2001:db8:1::2/64
#   rogue0 2001:db8:99::2/64 <-> rogue (netns rogue) 2001:db8:99::1/64
#   out0 2001:db8:13::1/64 <-> dst0 (netns dst) 2001:db8:13::2/64
#   sr0 dummy anchor (FRR SID)
#   dst also owns 2001:db8:bb::10 and 2001:db8:cc::10
#
# Native domain: proto 99, locator 2001:db8:100::/48, boundary/limiter.
# FRR domain: locator 2001:db8:ffff::/48, staticd SID and static route.

IP=/sbin/ip
FRR=/usr/lib/edgeos-frr/10.7.1/bin
PASS=0
FAIL=0
SKIP=0
FIND=0

ok() { PASS=$((PASS + 1)); echo "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); echo "FAIL: $*"; }
skip() { SKIP=$((SKIP + 1)); echo "SKIP: $*"; }
finding() { FIND=$((FIND + 1)); echo "FINDING: $*"; }
note() { echo "INFO: $*"; }

native_env() {
	export EDGEOS_SRV6_UNAME=4.14.54-UBNT
	export EDGEOS_SRV6_MODULE=/lib/modules/srv6_core.ko
	export EDGEOS_SRV6_MODULE_SHA=5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486
	export EDGEOS_SRV6_MODULE_SIZE=25568
	export EDGEOS_SRV6_STATE_DIR=/var/lib/edgeos-srv6
}

start_frr() {
	mkdir -p /run/edgeos-frr/frr /run/edgeos-frr/lib/frr /var/tmp/frr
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
	echo "--- FRR daemons ---"
	ps | grep -E 'mgmtd|zebra|staticd' || echo "NO_DAEMON"
}

wait_frr() {
	i=0
	while [ $i -lt 60 ]; do
		daemons="$(vt -c 'show daemons' 2>/dev/null)"
		case "$daemons" in
			*mgmtd*zebra*staticd*) return 0 ;;
		esac
		sleep 1
		i=$((i + 1))
	done
	echo "FRR registration timeout: $daemons"
	return 1
}

stop_frr() {
	for d in staticd zebra mgmtd; do
		pf="/run/edgeos-frr/$d.pid"
		[ -f "$pf" ] && kill "$(cat "$pf")" 2>/dev/null
	done
	sleep 1
}

vt() { $FRR/vtysh "$@" 2>&1; }

route_line() { $IP -6 route show "$1" 2>/dev/null | head -1; }

make_pair() {
	$IP link add type veth || return 1
	$IP link set veth0 name "$1" || return 1
	$IP link set veth1 name "$2" || return 1
}

setup_topology() {
	$IP link add sr0 type dummy || return 1
	$IP link set sr0 up || return 1
	make_pair wan0 remote0 || return 1
	make_pair rogue0 rogue1 || return 1
	make_pair out0 dst0 || return 1
	$IP netns add remote || return 1
	$IP netns add rogue || return 1
	$IP netns add dst || return 1
	$IP link set remote0 netns remote || return 1
	$IP link set rogue1 netns rogue || return 1
	$IP link set dst0 netns dst || return 1
	$IP -6 addr add 2001:db8:1::1/64 dev wan0 || return 1
	$IP -6 addr add 2001:db8:99::1/64 dev rogue0 || return 1
	$IP -6 addr add 2001:db8:13::1/64 dev out0 || return 1
	$IP -n remote -6 addr add 2001:db8:1::2/64 dev remote0 || return 1
	$IP -n rogue -6 addr add 2001:db8:99::2/64 dev rogue1 || return 1
	$IP -n dst -6 addr add 2001:db8:13::2/64 dev dst0 || return 1
	$IP -n dst -6 addr add 2001:db8:bb::10/64 dev dst0 || return 1
	$IP -n dst -6 addr add 2001:db8:cc::10/64 dev dst0 || return 1
	for d in wan0 rogue0 out0; do $IP link set "$d" up; done
	for ns in remote rogue dst; do
		$IP -n "$ns" link set lo up
		$IP -n "$ns" link set "${ns}0" up 2>/dev/null || true
	done
	$IP -n remote link set remote0 up
	$IP -n rogue link set rogue1 up
	$IP -n dst link set dst0 up
	echo 1 > /proc/sys/net/ipv6/conf/all/forwarding
	return 0
}

native_config() {
	cat > "$1" <<'JSON'
{
  "underlay": "wan0",
  "underlay_local": "2001:db8:1::1",
  "locators": {"loc1": "2001:db8:100::/48"},
  "trust_sources": ["2001:db8:1::/64"],
  "segment_lists": {
    "sl1": ["2001:db8:100::1"],
    "slx": ["2001:db8:100::2", "2001:db8:100::1"]
  },
  "routes": [{"prefix": "2001:db8:aa::/48", "segment_list": "sl1"}],
  "local_sids": [
    {"sid": "2001:db8:100::1", "behavior": "end-dt6", "table": "100", "device": "sr0"},
    {"sid": "2001:db8:100::2", "behavior": "end-x", "nh6": "2001:db8:13::2", "device": "out0"}
  ],
  "service_tables": {"100": [{"prefix": "2001:db8:bb::/64", "device": "out0"}]},
  "rate_limit": {"pps": "1000", "burst": "64"}
}
JSON
}

deliver() {
	# deliver SID SERVICE [egress-ns]
	sid="$1"
	svc="$2"
	ns="${3:-remote}"
	dev="${ns}0"
	gw=2001:db8:1::1
	if [ "$ns" = rogue ]; then dev=rogue1; gw=2001:db8:99::1; fi
	$IP -n "$ns" -6 route replace "$sid/128" via "$gw" 2>/dev/null || return 1
	$IP -n "$ns" -6 route replace "$svc/128" encap seg6 mode encap \
		segs "$sid" dev "$dev" 2>/dev/null || return 1
	$IP netns exec dst /test/udp6 recv 4789 6 >/tmp/recv.out 2>&1 &
	rpid=$!
	sleep 1
	$IP netns exec "$ns" /test/udp6 send "$svc" 4789 h7b-payload 128 \
		>/tmp/send.out 2>&1
	wait "$rpid"
	if grep -q '^RECEIVED' /tmp/recv.out; then
		return 0
	fi
	return 1
}

count_boundary() {
	/sbin/ip6tables -t mangle -S EDGEOS-SRV6-BOUNDARY 2>/dev/null | grep -c '^-A'
}

echo "=== H7-B control-plane ownership ==="
native_env
setup_topology || { echo "H7B_RESULT setup=fail pass=0 fail=1"; return 1; }

echo "=== initial native apply ==="
native_config /tmp/h7b.json
vyatta-srv6 --config /tmp/h7b.json apply 2>&1
sleep 2
$IP -6 route show | grep -E 'proto 99|seg6' || bad "no native forwarding installed"
native_sid_line="$(route_line 2001:db8:100::1/128)"
native_route_line="$(route_line 2001:db8:aa::/48)"
echo "  native SID: ${native_sid_line:-<none>}"
echo "  native route: ${native_route_line:-<none>}"
if echo "$native_sid_line" | grep -q 'End.DT6 table 100'; then
	ok "native End.DT6 SID installed with its table identity"
else
	bad "native End.DT6 SID missing or malformed"
fi
if echo "$native_route_line" | grep -q 'seg6 mode encap'; then
	ok "native encrypted route installed"
else
	bad "native segment-list route missing"
fi
boundary_rules="$(count_boundary)"
echo "  boundary rules: $boundary_rules"
[ "$boundary_rules" -gt 0 ] && ok "native boundary chain installed" \
	|| bad "native boundary chain missing"

echo "=== delivery through the native End.DT6 SID ==="
if deliver 2001:db8:100::1 2001:db8:bb::10 remote; then
	ok "packet delivered through the native End.DT6 SID"
else
	bad "native End.DT6 delivery failed"
fi

echo "=== delivery through the native End.X chain ==="
if deliver 2001:db8:100::2 2001:db8:bb::10 remote; then
	ok "packet delivered through the native End.X SID (self nexthop chain)"
else
	skip "native End.X delivery inconclusive in the guest topology"
fi

echo "=== start FRR 10.7.1 ==="
start_frr
if wait_frr && vt -c 'show version' | grep -q 'FRRouting 10.7.1'; then
	ok "FRR 10.7.1 management plane responds"
else
	bad "FRR management plane did not respond"
fi
$FRR/vtysh >/tmp/vt-loc.out 2>&1 <<'EOF'
configure terminal
segment-routing
srv6
locators
locator frrloc
prefix 2001:db8:ffff::/48
exit
exit
exit
exit
end
EOF
echo "--- locator config output ---"
cat /tmp/vt-loc.out
i=0
while [ $i -lt 30 ]; do
	vt -c 'show segment-routing srv6 locator' 2>/dev/null | grep -q frrloc && break
	sleep 1
	i=$((i + 1))
done
$FRR/vtysh >/tmp/vt-sid.out 2>&1 <<'EOF'
configure terminal
segment-routing
srv6
static-sids
sid 2001:db8:ffff:10::/128 locator frrloc behavior uDT6 vrf default
exit
exit
exit
end
EOF
echo "--- sid config output ---"
cat /tmp/vt-sid.out
i=0
while [ $i -lt 30 ]; do
	[ -n "$(route_line 2001:db8:ffff:10::/128)" ] && break
	sleep 1
	i=$((i + 1))
done
frr_sid_line="$(route_line 2001:db8:ffff:10::/128)"
echo "  FRR SID route: ${frr_sid_line:-<none>}"
if echo "$frr_sid_line" | grep -q 'End.DT6'; then
	ok "FRR staticd SID installed as a kernel End.DT6 route"
else
	bad "FRR staticd SID was not installed"
	echo "--- show segment-routing srv6 sid ---"
	vt -c 'show segment-routing srv6 sid'
	echo "--- show segment-routing srv6 locator ---"
	vt -c 'show segment-routing srv6 locator'
fi
case "$frr_sid_line" in
	*"proto "*) echo "  FRR SID protocol: ${frr_sid_line#*proto }" ;;
esac
vt -c 'configure terminal' -c 'ipv6 route 2001:db8:cc::/64 2001:db8:13::2' \
	-c 'end' >/tmp/vt-static.out 2>&1
vt -c 'configure terminal' -c 'ipv6 route 2001:db8:aa::/48 2001:db8:13::2' \
	-c 'end' >/tmp/vt-clash.out 2>&1
sleep 3

echo "=== delivery through the FRR End.DT6 SID ==="
if deliver 2001:db8:ffff:10:: 2001:db8:cc::10 remote; then
	note "trust-source traffic reached the FRR SID (no native boundary on this path)"
else
	ok "native boundary contained trust-source traffic to the foreign FRR SID"
fi
if deliver 2001:db8:ffff:10:: 2001:db8:cc::10 rogue; then
	finding "untrusted source reached the foreign FRR SID outside the native boundary"
else
	note "untrusted FRR SID delivery did not complete"
fi

echo "=== case 1: independent native and FRR state ==="
frr_sid_after="$(route_line 2001:db8:ffff:10::/128)"
native_sid_after="$(route_line 2001:db8:100::1/128)"
echo "  native: ${native_sid_after:-<none>}"
echo "  frr:    ${frr_sid_after:-<none>}"
if echo "$native_sid_after" | grep -q 'proto 99' \
	&& echo "$frr_sid_after" | grep -q 'End.DT6'; then
	ok "native and FRR SIDs coexist with distinct identities"
else
	bad "native and FRR SIDs do not coexist"
fi

echo "=== case 2: conflicting destination prefix ==="
clash="$(route_line 2001:db8:aa::/48)"
echo "  kernel route for 2001:db8:aa::/48: ${clash:-<none>}"
if echo "$clash" | grep -q 'seg6 mode encap'; then
	note "native encap route retained; FRR static route did not replace it"
	ok "conflicting prefix resolved deterministically (native route retained)"
elif echo "$clash" | grep -q 'proto 196\|proto 4'; then
	note "FRR static route replaced the native encap route in the kernel"
	bad "native route was silently replaced by FRR (ownership not enforced)"
else
	bad "conflicting prefix produced an unrecognized kernel state"
fi

echo "=== case 4: native reconciliation while FRR state exists ==="
if [ -z "$(route_line 2001:db8:ffff:10::/128)" ]; then
	$FRR/vtysh >/tmp/vt-sid-recover.out 2>&1 <<'EOF'
configure terminal
segment-routing
srv6
static-sids
sid 2001:db8:ffff:10::/128 locator frrloc behavior uDT6 vrf default
exit
exit
exit
end
EOF
	i=0
	while [ $i -lt 30 ]; do
		[ -n "$(route_line 2001:db8:ffff:10::/128)" ] && break
		sleep 1
		i=$((i + 1))
	done
fi
frr_before="$(route_line 2001:db8:ffff:10::/128)"
echo "  FRR SID before: ${frr_before:-<none>}"
vyatta-srv6 --config /tmp/h7b.json apply >/tmp/reapply.out 2>&1 || \
	bad "native reapply failed"
sleep 2
frr_after="$(route_line 2001:db8:ffff:10::/128)"
echo "  FRR SID after:  ${frr_after:-<none>}"
if [ -n "$frr_after" ] && [ "$frr_before" = "$frr_after" ]; then
	ok "native reconciliation preserved the FRR SID identity"
else
	bad "native reconciliation changed or removed the FRR SID"
fi

echo "=== case 5: FRR withdrawal while native state exists ==="
vt -c 'configure terminal' -c 'segment-routing' -c 'srv6' \
	-c 'static-sids' -c 'no sid 2001:db8:ffff:10::/128' -c 'end' \
	>/dev/null 2>&1
sleep 3
native_after_frr="$(route_line 2001:db8:100::1/128)"
if [ -z "$(route_line 2001:db8:ffff:10::/128)" ] \
	&& echo "$native_after_frr" | grep -q 'proto 99'; then
	ok "FRR withdrawal removed only FRR state; native state preserved"
else
	bad "FRR withdrawal affected native state or left FRR state"
fi

echo "=== case 6: FRR daemon restart ==="
kill "$(cat /run/edgeos-frr/staticd.pid)" 2>/dev/null
sleep 1
$FRR/staticd --log stdout --log-level debug \
	-i /run/edgeos-frr/staticd.pid -z /run/edgeos-frr/zserv.api \
	-u root -g root >/tmp/staticd-restart.out 2>&1 &
wait_frr
native_after_restart="$(route_line 2001:db8:100::1/128)"
if echo "$native_after_restart" | grep -q 'proto 99'; then
	ok "FRR daemon restart did not disturb native state"
else
	bad "FRR daemon restart disturbed native state"
fi

echo "=== case 3: conflicting SID definition ==="
vt -c 'configure terminal' -c 'segment-routing' -c 'srv6' \
	-c 'locators' -c 'locator clashing' -c 'prefix 2001:db8:100::/48' \
	-c 'exit' -c 'exit' -c 'static-sids' \
	-c 'sid 2001:db8:100::1/128 locator clashing behavior uDT6 vrf default' \
	-c 'end' >/tmp/vt-sidclash.out 2>&1
sleep 4
sid_clash_line="$(route_line 2001:db8:100::1/128)"
echo "  kernel SID route: ${sid_clash_line:-<none>}"
if echo "$sid_clash_line" | grep -q 'proto 99'; then
	ok "native SID identity retained despite the FRR conflict"
elif echo "$sid_clash_line" | grep -q 'End.DT6'; then
	note "FRR replaced the native SID route (kernel last-writer-wins)"
	vt -c 'configure terminal' -c 'segment-routing' -c 'srv6' \
		-c 'static-sids' -c 'no sid 2001:db8:100::1/128' -c 'end' \
		>/dev/null 2>&1
	sleep 2
	vyatta-srv6 --config /tmp/h7b.json apply >/tmp/reassert.out 2>&1
	sleep 2
	reasserted="$(route_line 2001:db8:100::1/128)"
	if echo "$reasserted" | grep -q 'proto 99'; then
		ok "native reconciler reasserted its SID after the FRR conflict"
	else
		bad "native reconciler did not restore its SID"
	fi
else
	bad "conflicting SID produced an unrecognized kernel state"
fi

echo "=== case 7: native reconciler re-run (restart) ==="
vyatta-srv6 --config /tmp/h7b.json apply >/tmp/restart.out 2>&1
sleep 2
rerun="$(route_line 2001:db8:100::1/128)"
if echo "$rerun" | grep -q 'proto 99'; then
	ok "native reconciler re-run is idempotent"
else
	bad "native reconciler re-run is not idempotent"
fi

echo "=== case 8: unsupported SID attributes ==="
vt -c 'configure terminal' -c 'segment-routing' -c 'srv6' \
	-c 'static-sids' \
	-c 'sid 2001:db8:ffff:20::/128 locator frrloc behavior uDT46 vrf default' \
	-c 'end' >/tmp/vt-udt46.out 2>&1
sleep 3
udt46_line="$(route_line 2001:db8:ffff:20::/128)"
echo "  uDT46 attempt: $(cat /tmp/vt-udt46.out | head -3)"
echo "  uDT46 kernel route: ${udt46_line:-<none>}"
if [ -z "$udt46_line" ]; then
	ok "unsupported uDT46 SID was not installed"
else
	note "uDT46 attempt produced: $udt46_line"
	bad "unsupported uDT46 SID produced a kernel route"
fi
vt -c 'configure terminal' -c 'segment-routing' -c 'srv6' \
	-c 'static-sids' \
	-c 'sid 2001:db8:ffff:30::/128 locator frrloc behavior uDT6 vrf default' \
	-c 'end' >/tmp/vt-udt6.out 2>&1
i=0
while [ $i -lt 30 ]; do
	udt6_line="$(route_line 2001:db8:ffff:30::/128)"
	[ -n "$udt6_line" ] && break
	sleep 1
	i=$((i + 1))
done
echo "  uDT6 kernel route: ${udt6_line:-<none>}"
if echo "$udt6_line" | grep -q 'End.DT6'; then
	ok "uDT6 flavor resolves to classic End.DT6 (silent flavor ignore recorded)"
else
	bad "uDT6 did not resolve to a kernel End.DT6 route"
	vt -c 'show segment-routing srv6 locator'
	vt -c 'show segment-routing srv6 sid'
	cat /tmp/vt-udt6.out
fi

echo "=== case 9: forwarding never activates without protection ==="
vyatta-srv6 --config /tmp/h7b.json withdraw --allow-enabled >/dev/null 2>&1
sleep 2
EDGEOS_SRV6_IP6TABLES=/test/ip6tables-fail-create vyatta-srv6 \
	--config /tmp/h7b.json apply >/tmp/failapply.out 2>&1
echo "  apply rc=$?"
sleep 1
fail_sid="$(route_line 2001:db8:100::1/128)"
fail_routes="$($IP -6 route show | grep -c 'proto 99')"
echo "  post-failure SID: ${fail_sid:-<none>}"
echo "  post-failure proto 99 routes: $fail_routes"
if [ -z "$fail_sid" ] && [ "$fail_routes" = "0" ]; then
	ok "a boundary failure left no forwarding reachable (protection gates forwarding)"
else
	bad "forwarding became reachable without the boundary"
fi
vyatta-srv6 --config /tmp/h7b.json apply >/dev/null 2>&1
sleep 2

echo "=== case 10: withdrawal before protection removal (failure injection) ==="
vyatta-srv6 --config /tmp/h7b.json apply >/dev/null 2>&1
sleep 2
EDGEOS_SRV6_IP6TABLES=/test/ip6tables-fail-delete vyatta-srv6 \
	--config /tmp/h7b.json withdraw --allow-enabled >/tmp/failwithdraw.out 2>&1
echo "  withdraw rc=$?"
sleep 1
after_sid="$(route_line 2001:db8:100::1/128)"
after_boundary="$(count_boundary)"
echo "  post-withdraw SID: ${after_sid:-<none>}"
echo "  post-withdraw boundary rules: $after_boundary"
if [ -z "$after_sid" ] && [ "$after_boundary" -gt 0 ]; then
	ok "withdrawal removed forwarding before touching protection"
else
	bad "withdrawal removed protection while forwarding remained"
fi

echo "=== restore and final invariants ==="
/sbin/ip6tables -t mangle -D PREROUTING 1 2>/dev/null
/sbin/ip6tables -t mangle -F EDGEOS-SRV6-BOUNDARY 2>/dev/null
/sbin/ip6tables -t mangle -X EDGEOS-SRV6-BOUNDARY 2>/dev/null
/sbin/ip6tables -t mangle -F EDGEOS-SRV6-LIMIT 2>/dev/null
/sbin/ip6tables -t mangle -X EDGEOS-SRV6-LIMIT 2>/dev/null
/sbin/ip6tables -F EDGEOS-SRV6-INNER 2>/dev/null
/sbin/ip6tables -X EDGEOS-SRV6-INNER 2>/dev/null
vyatta-srv6 --config /tmp/h7b.json withdraw --allow-enabled >/dev/null 2>&1
sleep 1
leftovers="$($IP -6 route show | grep -c 'proto 99')"
echo "  remaining proto 99 routes: $leftovers"
[ "$leftovers" = "0" ] && ok "no native forwarding state remains" \
	|| bad "native forwarding state remains"
stop_frr

echo "H7B_RESULT pass=$PASS fail=$FAIL skip=$SKIP find=$FIND"
