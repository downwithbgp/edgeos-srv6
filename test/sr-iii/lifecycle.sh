#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III module lifecycle, registration-conflict and unload-refusal tests.
# The module must be unloaded at entry and is unloaded at exit.
set -u
. /test/lib.sh
NAME=lifecycle

cleanup() {
	for n in life lc-src lc-rtr lc-dst lc-dev; do
		$IP netns del "$n" 2>/dev/null || true
	done
	rmmod srv6_core 2>/dev/null || true
	rmmod seg6_conflict 2>/dev/null || true
}
trap cleanup EXIT INT TERM

insmod_or_fail() {
	insmod "$@" >/tmp/sr3-insmod.out 2>&1
}

echo "=== registration conflicts ==="
insmod /lib/modules/seg6_conflict.ko type=5 || {
	bad "conflict helper SEG6 load"
	cat /tmp/sr3-insmod.out 2>/dev/null
}
if insmod_or_fail /lib/modules/srv6_core.ko; then
	bad "srv6_core loaded despite SEG6 conflict"
	rmmod srv6_core 2>/dev/null || true
else
	ok "srv6_core rejects an existing SEG6 registration"
fi
rmmod seg6_conflict 2>/dev/null || true

insmod /lib/modules/seg6_conflict.ko type=7 || bad "conflict helper SEG6LOCAL load"
if insmod_or_fail /lib/modules/srv6_core.ko; then
	bad "srv6_core loaded despite SEG6LOCAL conflict"
	rmmod srv6_core 2>/dev/null || true
else
	ok "srv6_core rejects an existing SEG6LOCAL registration"
fi
# The failed load must have rolled back the successful SEG6 registration.
$IP netns add life 2>/dev/null || true
$IP -n life link set lo up
if $IP -n life -6 route add 2001:db8:ffff::99/128 \
	encap seg6 mode encap segs 2001:db8:ffff::10 dev lo >/tmp/sr3-rollback.out 2>&1; then
	bad "failed init left SEG6 registration behind"
	$IP -n life -6 route del 2001:db8:ffff::99/128 2>/dev/null || true
else
	ok "failed init rolled back the SEG6 registration"
fi
rmmod seg6_conflict 2>/dev/null || true

echo "=== normal load and duplicate registration ==="
if insmod_or_fail /lib/modules/srv6_core.ko; then
	ok "normal module load after conflict rollback"
else
	bad "normal module load"
	cat /tmp/sr3-insmod.out 2>/dev/null
	$IP netns del life 2>/dev/null || true
	result "$NAME"
	exit 1
fi
if insmod_or_fail /lib/modules/srv6_core.ko; then
	bad "duplicate module-file load accepted"
	rmmod srv6_core 2>/dev/null || true
else
	ok "duplicate module-file load rejected"
fi

echo "=== active route pins module ==="
if $IP -n life -6 route add 2001:db8:ffff::98/128 \
	encap seg6local action End dev lo >/tmp/sr3-active.out 2>&1; then
	ok "active SID route installed in test namespace"
	rmmod srv6_core 2>/tmp/sr3-rmmod-busy.out || true
	if grep -q '^srv6_core ' /proc/modules; then
		ok "module unload refused while active SID route existed"
	else
		bad "module unloaded while active SID route existed"
	fi
	$IP -n life -6 route del 2001:db8:ffff::98/128 2>/dev/null || true
else
	skip "active SID route could not be installed: $(cat /tmp/sr3-active.out)"
fi

echo "=== unload and repeated load/unload ==="
if rmmod srv6_core 2>/tmp/sr3-rmmod.out; then
	ok "module unload after route cleanup"
else
	bad "module unload after route cleanup: $(cat /tmp/sr3-rmmod.out)"
fi

i=0
while [ "$i" -lt 20 ]; do
	if ! insmod /lib/modules/srv6_core.ko >/tmp/sr3-repeat.out 2>&1; then
		bad "repeated insmod at iteration $i"
		break
	fi
	if ! rmmod srv6_core >/tmp/sr3-repeat.out 2>&1; then
		bad "repeated rmmod at iteration $i"
		break
	fi
	i=$((i + 1))
done
if [ "$i" -eq 20 ]; then
	ok "20 repeated load/unload cycles"
fi

echo "=== error path ownership ==="
if insmod /lib/modules/srv6_core.ko >/tmp/sr3-final-insmod.out 2>&1; then
	# Invalid route attributes must fail without leaving a state behind.
	if $IP -n life -6 route add 2001:db8:ffff::97/128 \
		encap seg6local action End.DT6 dev lo >/tmp/sr3-badroute.out 2>&1; then
		bad "invalid End.DT6 route accepted"
	else
		ok "invalid End.DT6 route rejected"
	fi
	rmmod srv6_core 2>/dev/null || true
else
	bad "final module load"
fi

echo "=== insertion side effects ==="
before_routes="$($IP -6 route show)"
before_sysctl="$(cat /proc/sys/net/ipv6/conf/all/forwarding /proc/sys/net/ipv6/conf/default/forwarding 2>/dev/null)"
before_rules="$($IP -6 rule show)"
before_links="$($IP -br link)"
before_etc="$(ls -l /etc 2>/dev/null)"
if insmod /lib/modules/srv6_core.ko >/tmp/sr3-lc-load.out 2>&1; then
	after_routes="$($IP -6 route show)"
	after_sysctl="$(cat /proc/sys/net/ipv6/conf/all/forwarding /proc/sys/net/ipv6/conf/default/forwarding 2>/dev/null)"
	after_rules="$($IP -6 rule show)"
	after_links="$($IP -br link)"
	after_etc="$(ls -l /etc 2>/dev/null)"
	if [ "$before_routes" = "$after_routes" ]; then
		ok "module insertion created no routes"
	else
		bad "module insertion changed the route table"
	fi
	if [ "$before_sysctl" = "$after_sysctl" ]; then
		ok "module insertion changed no forwarding sysctls"
	else
		bad "module insertion changed forwarding sysctls"
	fi
	if [ "$before_rules" = "$after_rules" ]; then
		ok "module insertion created no RPDB rules"
	else
		bad "module insertion changed the RPDB"
	fi
	if [ "$before_links" = "$after_links" ]; then
		ok "module insertion created no interfaces"
	else
		bad "module insertion changed interfaces"
	fi
	if [ "$before_etc" = "$after_etc" ]; then
		ok "module insertion changed no /etc files"
	else
		bad "module insertion changed /etc"
	fi
else
	bad "module load for lifecycle expansion: $(cat /tmp/sr3-lc-load.out)"
fi

echo "=== route replacement and namespace teardown under traffic ==="
lc_cleanup() {
	for n in lc-src lc-rtr lc-dst lc-dev; do
		$IP netns del "$n" 2>/dev/null || true
	done
}
lc_cleanup
for n in lc-src lc-rtr lc-dst; do
	$IP netns add "$n" || bad "lc namespace $n"
	$IP -n "$n" link set lo up
done
$IP link add lc-src0 type veth peer name lc-r0
$IP link set lc-src0 netns lc-src
$IP link set lc-r0 netns lc-rtr
$IP link add lc-r1 type veth peer name lc-d0
$IP link set lc-r1 netns lc-rtr
$IP link set lc-d0 netns lc-dst
$IP -n lc-src -6 addr add 2001:db8:71::1/64 dev lc-src0
$IP -n lc-rtr -6 addr add 2001:db8:71::2/64 dev lc-r0
$IP -n lc-rtr -6 addr add 2001:db8:72::1/64 dev lc-r1
$IP -n lc-dst -6 addr add 2001:db8:72::2/64 dev lc-d0
$IP -n lc-dst -6 addr add 2001:db8:100::1/64 dev lc-d0
for nd in "lc-src lc-src0" "lc-rtr lc-r0" "lc-rtr lc-r1" "lc-dst lc-d0"; do
	set -- $nd
	$IP -n "$1" link set "$2" up
done
$IP netns exec lc-rtr sh -c 'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding'
$IP -n lc-src -6 route add 2001:db8:ffff::90/128 via 2001:db8:71::2
$IP -n lc-src -6 route add 2001:db8:100::1/128 	encap seg6 mode encap segs 2001:db8:ffff::90 dev lc-src0
$IP -n lc-rtr -6 route add 2001:db8:ffff::90/128 	encap seg6local action End.DT6 table 100 dev lc-r0
$IP -n lc-rtr -6 route add 2001:db8:100::1/128 dev lc-r1 table 100
sleep 1
$IP netns exec lc-dst /test/udp6 recv 5801 15 >/tmp/sr3-lc-base.recv 2>&1 &
rpid=$!
sleep 0.3
$IP netns exec lc-src /test/udp6 send 2001:db8:100::1 5801 lc-base 	>/tmp/sr3-lc-base.send 2>&1
wait "$rpid" 2>/dev/null || true
if grep -q RECEIVED /tmp/sr3-lc-base.recv; then
	ok "lifecycle traffic path established"
else
	bad "lifecycle traffic path failed: $(cat /tmp/sr3-lc-base.recv)"
fi
# Replace the table-100 route while the sender is active.
$IP netns exec lc-dst /test/udp6 recv 5802 6 >/tmp/sr3-lc-rc.recv 2>&1 &
rpid=$!
i=0
while [ "$i" -lt 40 ]; do
	$IP netns exec lc-src /test/udp6 send 2001:db8:100::1 5802 "lc-rc-$i" 		>/dev/null 2>&1 || true
	i=$((i + 1))
done &
spid=$!
i=0
while [ "$i" -lt 20 ]; do
	$IP -n lc-rtr -6 route replace 2001:db8:100::1/128 dev lc-r1 table 100 		>/dev/null 2>&1 || true
	i=$((i + 1))
done
wait "$spid" 2>/dev/null || true
wait "$rpid" 2>/dev/null || true
mod_line="$(grep '^srv6_core ' /proc/modules 2>/dev/null | awk '{print $3}')"
[ -n "$mod_line" ] || mod_line=0
if [ "$mod_line" -ge 1 ]; then
	ok "module remained referenced after route replacement under traffic"
else
	bad "module reference unexpectedly dropped after route replacement"
fi
# Tear down the routing namespace while the sender is active.
$IP netns exec lc-src sh -c 'i=0; while [ $i -lt 30 ]; do /test/udp6 send 2001:db8:100::1 5803 "lc-td-$i" >/dev/null 2>&1 || true; i=$((i+1)); done' &
spid=$!
sleep 0.2
$IP netns del lc-rtr 2>/dev/null || true
wait "$spid" 2>/dev/null || true
lc_cleanup
sleep 1
if grep -q '^srv6_core ' /proc/modules 2>/dev/null; then
	ref="$(grep '^srv6_core ' /proc/modules | awk '{print $3}')"
else
	ref=0
fi
[ -n "$ref" ] || ref=0
if [ "$ref" -eq 0 ]; then
	ok "namespace teardown released all module references"
else
	bad "namespace teardown left module reference $ref"
fi

echo "=== device removal under an active SID route ==="
$IP netns add lc-dev || bad "lc-dev namespace"
$IP -n lc-dev link set lo up
$IP link add dv0 type veth peer name dv1
$IP link set dv0 netns lc-dev
$IP -n lc-dev link set dv0 up
$IP link set dv1 up
$IP -n lc-dev -6 route add 2001:db8:ffff::95/128 	encap seg6local action End dev dv0
$IP -n lc-dev link del dv0 2>/dev/null || true
if $IP -n lc-dev -6 route show | grep -q 2001:db8:ffff::95; then
	bad "SID route survived device removal"
else
	ok "device removal discarded the SID route"
fi
$IP netns del lc-dev 2>/dev/null || true

echo "=== deferred destruction and unload ==="
sleep 1
if grep -q '^srv6_core ' /proc/modules 2>/dev/null; then
	ref="$(grep '^srv6_core ' /proc/modules | awk '{print $3}')"
else
	ref=0
fi
[ -n "$ref" ] || ref=0
if [ "$ref" -eq 0 ]; then
	ok "no deferred module reference after teardown"
else
	bad "deferred module reference remains: $ref"
fi
rmmod srv6_core 2>/dev/null || true
if grep -q '^srv6_core ' /proc/modules 2>/dev/null; then
	bad "module still loaded after lifecycle expansion"
else
	ok "module unloaded after lifecycle expansion"
fi

dmesg_issues
result "$NAME"
