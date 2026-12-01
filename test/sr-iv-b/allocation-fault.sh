#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Task-targeted allocation-failure qualification for SR-IV-B.
. /test/lib.sh

FS=/sys/kernel/debug/failslab
FN=/proc/self/fail-nth
TABLE=4242
BASE_PFX=2001:db8:ffff::/64
VETH0=veth0
VETH1=veth1

fail_reset() {
	echo 0 > "$FS/probability" 2>/dev/null || true
	echo 0 > "$FS/times" 2>/dev/null || true
	echo 1 > "$FS/interval" 2>/dev/null || true
	echo 0 > "$FS/space" 2>/dev/null || true
	echo N > "$FS/task-filter" 2>/dev/null || true
	echo N > "$FS/ignore-gfp-wait" 2>/dev/null || true
	echo N > "$FS/cache-filter" 2>/dev/null || true
	echo 2 > "$FS/verbose" 2>/dev/null || true
	echo 0 > "$FN" 2>/dev/null || true
}

rmmod srv6_core 2>/dev/null || true
$IP -6 route flush table "$TABLE" 2>/dev/null || true

if [ ! -e "$FN" ]; then
	skip "fail-nth not available"
	result fault
	exit $?
fi
if [ ! -d "$FS" ]; then
	skip "failslab debugfs not available"
	result fault
	exit $?
fi

echo "FAILNTH_PRESENT"
echo "FAILSLAB_PRESENT"
fail_reset
for f in probability interval times space verbose task-filter ignore-gfp-wait cache-filter; do
	[ -f "$FS/$f" ] && echo "FAILSLAB_$f=$(cat "$FS/$f")"
done

echo "=== positive control: socketpair ==="
if /test/failnth --socket; then
	ok "fail-nth positive control (socketpair)"
else
	bad "fail-nth positive control"
fi

echo "=== module-load allocation failures ==="
n=1
while [ "$n" -le 64 ]; do
	rmmod srv6_core 2>/dev/null || true
	out=$(/test/failnth --finit-module /lib/modules/srv6_core.ko "$n" 2>&1)
	rc=$?
	echo "$out"
	case "$out" in
		*injected=N*) echo "MODULE_NOINJECT n=$n"; break ;;
	esac
	if [ "$rc" -eq 2 ]; then
		bad "helper error during module injection n=$n"
		break
	fi
	if [ "$rc" -eq 0 ]; then
		echo "MODULE_FAULT n=$n"
		if grep -q '^srv6_core ' /proc/modules; then
			bad "module present after failed load n=$n"
			rmmod srv6_core 2>/dev/null || true
		else
			ok "no module after failed load n=$n"
		fi
		if insmod /lib/modules/srv6_core.ko; then
			ok "normal reload after failure n=$n"
			rmmod srv6_core 2>/dev/null || true
		else
			bad "normal reload after failure n=$n"
		fi
	else
		if grep -q '^srv6_core ' /proc/modules; then
			echo "MODULE_LOAD_OK n=$n"
			rmmod srv6_core 2>/dev/null || true
		fi
	fi
	n=$((n + 1))
done
rmmod srv6_core 2>/dev/null || true

echo "=== route-state allocation failures ==="
if insmod /lib/modules/srv6_core.ko; then
	$IP link add "$VETH0" type veth peer name "$VETH1" 2>/dev/null || true
	$IP link set "$VETH0" up 2>/dev/null || true
	$IP link set "$VETH1" up 2>/dev/null || true
	if $IP -6 route add blackhole "$BASE_PFX" table "$TABLE" 2>/tmp/fault-base.err; then
		ok "route table baseline (blackhole)"
		n=1
		while [ "$n" -le 64 ]; do
			PFX_ADDR="2001:db8:ad00::$(printf '%x' "$n")"
			PFX="$PFX_ADDR/128"
			$IP -6 route del "$PFX" table "$TABLE" 2>/dev/null || true
			out=$(/test/failnth --route "$n" "$PFX_ADDR" "$VETH0" 2>&1)
			rc=$?
			echo "$out"
			case "$out" in
				*injected=N*) echo "ROUTE_NOINJECT n=$n"; break ;;
			esac
			if [ "$rc" -eq 2 ]; then
				bad "helper error during route injection n=$n"
				break
			fi
			if $IP -6 route show table "$TABLE" "$PFX" 2>/dev/null | grep -q .; then
				if [ "$rc" -eq 0 ]; then
					echo "ROUTE_POST_INSTALL n=$n"
					ok "post-install ACK/notification failure; route present n=$n"
				else
					echo "ROUTE_INSTALL_OK n=$n"
					ok "route installed with non-fatal injection n=$n"
				fi
				if $IP -6 route del "$PFX" table "$TABLE" 2>/dev/null; then
					ok "route removed after failure n=$n"
				else
					bad "route could not be removed n=$n"
				fi
			else
				if [ "$rc" -eq 0 ]; then
					echo "ROUTE_CONSTRUCTION_FAULT n=$n"
					ok "construction failure left no route n=$n"
					sleep 1
					out=$(/test/failnth --route 0 "$PFX_ADDR" "$VETH0" 2>&1)
					echo "$out"
					case "$out" in
						*ack=0*) retry_ok=1 ;;
						*) retry_ok=0 ;;
					esac
					if [ "$retry_ok" -eq 1 ] && $IP -6 route show table "$TABLE" "$PFX" 2>/dev/null | grep -q .; then
						ok "normal route retry n=$n"
						$IP -6 route del "$PFX" table "$TABLE" 2>/dev/null || true
					else
						bad "normal route retry n=$n: $out"
						$IP -6 route del "$PFX" table "$TABLE" 2>/dev/null || true
					fi
				else
					echo "ROUTE_NONFATAL n=$n"
				fi
			fi
			n=$((n + 1))
		done
	else
		skip "route table baseline failed: $(cat /tmp/fault-base.err 2>/dev/null)"
	fi
	$IP -6 route del "$BASE_PFX" table "$TABLE" 2>/dev/null || true
	$IP -6 route flush table "$TABLE" 2>/dev/null || true
	$IP link del "$VETH0" 2>/dev/null || true
	sleep 1
	if rmmod srv6_core; then
		ok "module unload after route tests"
	else
		bad "module unload after route tests"
		echo "MODULE_REFCOUNT $(grep '^srv6_core ' /proc/modules 2>/dev/null)"
		$IP -6 route show table "$TABLE" 2>/dev/null || true
		rmmod srv6_core 2>/dev/null || true
	fi
else
	bad "module reload for route tests"
fi

fail_reset
rmmod srv6_core 2>/dev/null || true
if grep -q '^srv6_core ' /proc/modules; then
	bad "module remains loaded after teardown"
else
	ok "module absent after teardown"
fi

echo "=== dmesg fault-injection excerpt ==="
dmesg | grep -iE 'fault-injection|FAULT_INJECTION|failslab|load_module|srv6|seg6' | tail -160 || true

result fault
