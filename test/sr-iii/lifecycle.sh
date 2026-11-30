#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III module lifecycle, registration-conflict and unload-refusal tests.
# The module must be unloaded at entry and is unloaded at exit.
set -u
. /test/lib.sh
NAME=lifecycle

cleanup() {
	$IP netns del life 2>/dev/null || true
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
	if rmmod srv6_core 2>/tmp/sr3-rmmod-busy.out; then
		bad "module unloaded while active SID route existed"
	else
		ok "module unload refused while active SID route existed"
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

dmesg_issues
result "$NAME"
