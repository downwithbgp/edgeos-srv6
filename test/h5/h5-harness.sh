#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H5 physical benchmark harness (ER-X side).
#
# The native baseline is an independent experiment:
#   ER-X receiver namespace h5e1  2001:db8:5000::11/128
#   Jayne client namespace  h5j1  2001:db8:5001::21/128
# It adds only the receiver veth/namespace, the exact H5 routes and the
# H5_BOUNDARY (mangle PREROUTING) / H5_INNER (filter FORWARD) chains.  The
# H4_BOUNDARY, H4_INNER, H4 service prefix and H4 routes are never edited.
#
# Environment:
#   H5_IP              ip binary (default /sbin/ip)
#   H5_IP6TABLES       ip6tables binary (default /sbin/ip6tables)
#   H5_BASELINE_NS     ER-X receiver namespace (default h5e1)
#   H5_BASELINE_DEV    receiver interface inside that namespace (default h5e1s)
#   H5_BASELINE_IFACE  ER-X main-namespace veth (default h5e1i)
#   H5_BASELINE_ADDR   receiver /128 (default 2001:db8:5000::11)
#   H5_BASELINE_LINK   link prefix on the receiver veth (default 2001:db8:5e01)
#   H5_CLIENT_ADDR     Jayne client /128 (default 2001:db8:5001::21)
#   H5_CLIENT_PREFIX   Jayne client return prefix (default 2001:db8:5001)
#   H5_UNDERLAY        ER-X underlay interface (default vxlan900)
#   H5_RETURN_VIA      Jayne underlay address, required for setup
#   H5_LOG_DIR         private H5 log directory (default /tmp/h4/h5)
set -u

IP=${H5_IP:-/sbin/ip}
IPT=${H5_IP6TABLES:-/sbin/ip6tables}
BASELINE_NS=${H5_BASELINE_NS:-h5e1}
BASELINE_DEV=${H5_BASELINE_DEV:-h5e1s}
BASELINE_IFACE=${H5_BASELINE_IFACE:-h5e1i}
BASELINE_ADDR=${H5_BASELINE_ADDR:-2001:db8:5000::11}
BASELINE_LINK=${H5_BASELINE_LINK:-2001:db8:5e01}
CLIENT_ADDR=${H5_CLIENT_ADDR:-2001:db8:5001::21}
CLIENT_PREFIX=${H5_CLIENT_PREFIX:-2001:db8:5001}
UNDERLAY=${H5_UNDERLAY:-vxlan900}
RETURN_VIA=${H5_RETURN_VIA:-}
PEER_MAC=${H5_PEER_MAC:-}
LOGDIR=${H5_LOG_DIR:-/tmp/h4/h5}
ROUTE_PROTO=${H5_ROUTE_PROTO:-98}

fail() {
	echo "H5_FAIL: $*" >&2
	return 1
}

chain_exists() {
	$IPT -t mangle -S H5_BOUNDARY >/dev/null 2>&1
}

inner_exists() {
	$IPT -S H5_INNER >/dev/null 2>&1
}

ns_exists() {
	$IP netns list 2>/dev/null | grep -qw "$BASELINE_NS"
}

stop_servers() {
	for pidfile in "$LOGDIR"/server-*.pid; do
		[ -f "$pidfile" ] || continue
		pid=$(cat "$pidfile")
		[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
	done
	for wdfile in "$LOGDIR"/server-*.watchdog; do
		[ -f "$wdfile" ] || continue
		pid=$(cat "$wdfile")
		[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
	done
	if ns_exists; then
		for pid in $($IP netns pids "$BASELINE_NS" 2>/dev/null); do
			[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
		done
	fi
	sleep 1
}

baseline_setup() {
	[ -n "$RETURN_VIA" ] || {
		fail "H5_RETURN_VIA is required"
		return 1
	}
	[ -n "$PEER_MAC" ] || {
		fail "H5_PEER_MAC is required"
		return 1
	}
	if chain_exists; then
		fail "H5_BOUNDARY already exists; refusing to overwrite retained state"
		return 1
	fi
	if inner_exists; then
		fail "H5_INNER already exists; refusing to overwrite retained state"
		return 1
	fi
	if ns_exists; then
		fail "namespace $BASELINE_NS already exists; refusing to overwrite"
		return 1
	fi
	if $IP link show "$BASELINE_IFACE" >/dev/null 2>&1; then
		fail "interface $BASELINE_IFACE already exists; refusing to overwrite"
		return 1
	fi
	if $IP -6 route show "$BASELINE_ADDR/128" 2>/dev/null | grep -q .; then
		fail "H5 baseline route already present; refusing to overwrite"
		return 1
	fi
	if $IP -6 route show "$CLIENT_ADDR/128" 2>/dev/null | grep -q .; then
		fail "H5 native reverse route already present; refusing to overwrite"
		return 1
	fi
	mkdir -p "$LOGDIR" || { fail "mkdir $LOGDIR"; return 1; }

	$IP netns add "$BASELINE_NS" || { fail "namespace add"; return 1; }
	$IP -n "$BASELINE_NS" link set lo up || { fail "receiver lo"; return 1; }
	$IP link add "$BASELINE_IFACE" type veth peer name "$BASELINE_DEV" || {
		fail "veth add"; return 1;
	}
	$IP link set "$BASELINE_DEV" netns "$BASELINE_NS" || {
		fail "veth move"; return 1;
	}
	echo 0 > "/proc/sys/net/ipv6/conf/$BASELINE_IFACE/dad_transmits" || {
		fail "main DAD disable"; return 1;
	}
	$IP netns exec "$BASELINE_NS" sh -c \
		"echo 0 > /proc/sys/net/ipv6/conf/$BASELINE_DEV/dad_transmits" || {
		fail "receiver DAD disable"; return 1;
	}
	$IP link set "$BASELINE_IFACE" up || { fail "main veth up"; return 1; }
	$IP -n "$BASELINE_NS" link set "$BASELINE_DEV" up || {
		fail "receiver veth up"; return 1;
	}
	$IP -6 addr add "${BASELINE_LINK}::1/64" dev "$BASELINE_IFACE" nodad || {
		fail "main link address"; return 1;
	}
	$IP -n "$BASELINE_NS" -6 addr add "${BASELINE_LINK}::2/64" \
		dev "$BASELINE_DEV" nodad || {
		fail "receiver link address"; return 1;
	}
	$IP -n "$BASELINE_NS" -6 addr add "$BASELINE_ADDR/128" \
		dev "$BASELINE_DEV" nodad || {
		fail "receiver baseline address"; return 1;
	}
	$IP -n "$BASELINE_NS" -6 route add "${CLIENT_PREFIX}::/64" \
		via "${BASELINE_LINK}::1" proto "$ROUTE_PROTO" || {
		fail "receiver return route"; return 1;
	}
	$IP -6 route add "$BASELINE_ADDR/128" dev "$BASELINE_IFACE" \
		proto "$ROUTE_PROTO" || {
		fail "main baseline route"; return 1;
	}
	$IP -6 route add "$CLIENT_ADDR/128" via "$RETURN_VIA" dev "$UNDERLAY" \
		proto "$ROUTE_PROTO" || {
		fail "native reverse route"; return 1;
	}
	$IP -6 neigh replace "$RETURN_VIA" lladdr "$PEER_MAC" \
		dev "$UNDERLAY" || {
		fail "underlay peer neighbor"; return 1;
	}

	$IPT -t mangle -N H5_BOUNDARY || { fail "H5_BOUNDARY create"; return 1; }
	$IPT -t mangle -A H5_BOUNDARY -i "$BASELINE_IFACE" \
		-p ipv6-icmp --icmpv6-type 135 -j ACCEPT || {
		fail "H5 receiver NS allow"; return 1;
	}
	$IPT -t mangle -A H5_BOUNDARY -i "$BASELINE_IFACE" \
		-p ipv6-icmp --icmpv6-type 136 -j ACCEPT || {
		fail "H5 receiver NA allow"; return 1;
	}
	$IPT -t mangle -A H5_BOUNDARY -i "$UNDERLAY" \
		-s "$RETURN_VIA/128" -p ipv6-icmp --icmpv6-type 136 \
		-m comment --comment h5-underlay-na -j ACCEPT || {
		fail "H5 underlay NA allow"; return 1;
	}
	$IPT -t mangle -A H5_BOUNDARY -i "$UNDERLAY" \
		-s "$CLIENT_ADDR/128" -d "$BASELINE_ADDR/128" \
		-m comment --comment h5-baseline-request -j ACCEPT || {
		fail "H5 request allow"; return 1;
	}
	$IPT -t mangle -A H5_BOUNDARY -i "$BASELINE_IFACE" \
		-s "$BASELINE_ADDR/128" -d "$CLIENT_ADDR/128" \
		-m comment --comment h5-baseline-reply -j ACCEPT || {
		fail "H5 reply allow"; return 1;
	}
	$IPT -t mangle -A H5_BOUNDARY -j RETURN || {
		fail "H5 boundary return"; return 1;
	}
	$IPT -t mangle -I PREROUTING 1 -j H5_BOUNDARY || {
		fail "H5 boundary jump"; return 1;
	}

	$IPT -N H5_INNER || { fail "H5_INNER create"; return 1; }
	$IPT -A H5_INNER -i "$UNDERLAY" -s "$CLIENT_ADDR/128" \
		-d "$BASELINE_ADDR/128" -o "$BASELINE_IFACE" \
		-m comment --comment h5-inner-request -j ACCEPT || {
		fail "H5 inner request allow"; return 1;
	}
	$IPT -A H5_INNER -i "$BASELINE_IFACE" -s "$BASELINE_ADDR/128" \
		-d "$CLIENT_ADDR/128" -o "$UNDERLAY" \
		-m comment --comment h5-inner-reply -j ACCEPT || {
		fail "H5 inner reply allow"; return 1;
	}
	$IPT -A H5_INNER -j RETURN || { fail "H5 inner return"; return 1; }
	$IPT -I FORWARD 1 -j H5_INNER || { fail "H5 inner jump"; return 1; }

	echo "H5_BASELINE_SETUP PASS"
}

baseline_check() {
	rc=0
	ns_exists || { fail "namespace $BASELINE_NS missing"; rc=1; }
	$IP -n "$BASELINE_NS" -6 addr show dev "$BASELINE_DEV" 2>/dev/null | \
		grep -q "$BASELINE_ADDR" || {
		fail "baseline address missing"; rc=1;
	}
	if $IP -n "$BASELINE_NS" -6 addr show dev "$BASELINE_DEV" 2>/dev/null | \
		grep -Eq 'tentative|dadfailed'; then
		echo "H5_NOTE: address still converging; dad-ready is authoritative"
	fi
	$IP -6 route show "$BASELINE_ADDR/128" 2>/dev/null | grep -q . || {
		fail "baseline route missing"; rc=1;
	}
	$IP -n "$BASELINE_NS" -6 route show "${CLIENT_PREFIX}::/64" 2>/dev/null | \
		grep -q . || {
		fail "receiver return route missing"; rc=1;
	}
	$IP -6 route show "$CLIENT_ADDR/128" 2>/dev/null | grep -q . || {
		fail "native reverse route missing"; rc=1;
	}
	chain_exists || { fail "H5_BOUNDARY missing"; rc=1; }
	inner_exists || { fail "H5_INNER missing"; rc=1; }
	$IPT -t mangle -S H5_BOUNDARY 2>/dev/null | \
		grep -q -- 'h5-underlay-na' || {
		fail "H5 underlay NA rule missing"; rc=1;
	}
	$IPT -t mangle -S H5_BOUNDARY 2>/dev/null | \
		grep -q -- '--icmpv6-type 136' || {
		fail "H5 ICMPv6 type 136 rule missing"; rc=1;
	}
	$IP -6 neigh show "$RETURN_VIA" dev "$UNDERLAY" 2>/dev/null | \
		grep -q "$PEER_MAC" || {
		fail "underlay peer neighbor missing"; rc=1;
	}
	$IPT -t mangle -S PREROUTING 2>/dev/null | \
		grep -q -- '-j H5_BOUNDARY' || {
		fail "H5 boundary jump missing"; rc=1;
	}
	$IPT -S FORWARD 2>/dev/null | grep -q -- '-j H5_INNER' || {
		fail "H5 inner jump missing"; rc=1;
	}
	[ "$rc" -eq 0 ] && echo "H5_BASELINE_CHECK PASS"
	return "$rc"
}

baseline_cleanup() {
	rc=0
	stop_servers
	if $IPT -t mangle -S PREROUTING 2>/dev/null | grep -q -- '-j H5_BOUNDARY'; then
		$IPT -t mangle -D PREROUTING -j H5_BOUNDARY || rc=1
	fi
	if chain_exists; then
		$IPT -t mangle -F H5_BOUNDARY || rc=1
		$IPT -t mangle -X H5_BOUNDARY || rc=1
	fi
	if $IPT -S FORWARD 2>/dev/null | grep -q -- '-j H5_INNER'; then
		$IPT -D FORWARD -j H5_INNER || rc=1
	fi
	if inner_exists; then
		$IPT -F H5_INNER || rc=1
		$IPT -X H5_INNER || rc=1
	fi
	$IP -6 route del "$BASELINE_ADDR/128" proto "$ROUTE_PROTO" \
		2>/dev/null || true
	$IP -6 route del "$CLIENT_ADDR/128" proto "$ROUTE_PROTO" \
		2>/dev/null || true
	$IP netns del "$BASELINE_NS" 2>/dev/null || true
	$IP link del "$BASELINE_IFACE" 2>/dev/null || true

	ns_exists && { fail "namespace $BASELINE_NS remains"; rc=1; }
	$IP link show "$BASELINE_IFACE" >/dev/null 2>&1 && {
		fail "interface $BASELINE_IFACE remains"; rc=1;
	}
	$IP -6 route show "$BASELINE_ADDR/128" 2>/dev/null | grep -q . && {
		fail "baseline route remains"; rc=1;
	}
	$IP -6 route show "$CLIENT_ADDR/128" 2>/dev/null | grep -q . && {
		fail "native reverse route remains"; rc=1;
	}
	chain_exists && { fail "H5_BOUNDARY remains"; rc=1; }
	inner_exists && { fail "H5_INNER remains"; rc=1; }
	if [ "$rc" -eq 0 ]; then
		echo "H5_BASELINE_CLEANUP PASS"
	else
		echo "H5_BASELINE_CLEANUP FAIL"
	fi
	return "$rc"
}

dad_ready() {
	i=0
	while [ "$i" -lt 10 ]; do
		if ns_exists; then
			if ! $IP -n "$BASELINE_NS" -6 addr show dev "$BASELINE_DEV" \
				2>/dev/null | grep -Eq 'tentative|dadfailed'; then
				echo "H5_DAD_READY"
				return 0
			fi
		fi
		sleep 1
		i=$((i + 1))
	done
	echo "H5_DAD_TIMEOUT"
	return 1
}

route_get() {
	# route_get NS DST SRC
	ns=$1
	dst=$2
	src=$3
	$IP -n "$ns" -6 route get "$dst" from "$src"
}

counters() {
	echo "H5COUNTER_BEGIN"
	echo "H5COUNTER_SECTION mangle_prerouting"
	$IPT -t mangle -L PREROUTING -vn 2>/dev/null || true
	echo "H5COUNTER_SECTION h5_boundary"
	$IPT -t mangle -L H5_BOUNDARY -vn 2>/dev/null || true
	echo "H5COUNTER_SECTION h4_boundary"
	$IPT -t mangle -L H4_BOUNDARY -vn 2>/dev/null || true
	echo "H5COUNTER_SECTION filter_forward"
	$IPT -L FORWARD -vn 2>/dev/null || true
	echo "H5COUNTER_SECTION h5_inner"
	$IPT -L H5_INNER -vn 2>/dev/null || true
	echo "H5COUNTER_SECTION h4_inner"
	$IPT -L H4_INNER -vn 2>/dev/null || true
	echo "H5COUNTER_END"
}

server_bg() {
	# server_bg ID NS ADDR PORT TIMEOUT
	id=$1
	ns=$2
	addr=$3
	port=$4
	tmo=$5
	mkdir -p "$LOGDIR" || { fail "mkdir $LOGDIR"; return 1; }
	out=$LOGDIR/server-$id.json
	err=$LOGDIR/server-$id.err
	pidfile=$LOGDIR/server-$id.pid
	ready=$LOGDIR/server-$id.ready
	wd=$LOGDIR/server-$id.watchdog
	rm -f "$out" "$err" "$pidfile" "$ready" "$wd" "$ready.limit"
	if command -v nohup >/dev/null 2>&1; then
		nohup $IP netns exec "$ns" /usr/bin/iperf3 -s -1 -J -p "$port" \
			-B "$addr" >"$out" 2>"$err" </dev/null &
	else
		$IP netns exec "$ns" /usr/bin/iperf3 -s -1 -J -p "$port" \
			-B "$addr" >"$out" 2>"$err" </dev/null &
	fi
	child=$!
	echo "$child" >"$pidfile"
	if command -v nohup >/dev/null 2>&1; then
		nohup sh -c "sleep $((tmo + 15)); \
			echo LIFETIME_EXCEEDED port=$port >'$ready.limit'; \
			kill $child 2>/dev/null" </dev/null >/dev/null 2>&1 &
	else
		sh -c "sleep $((tmo + 15)); \
			echo LIFETIME_EXCEEDED port=$port >'$ready.limit'; \
			kill $child 2>/dev/null" </dev/null >/dev/null 2>&1 &
	fi
	watchdog=$!
	echo "$watchdog" >"$wd"
	hex=$(printf '%04X' "$port")
	i=0
	while [ "$i" -lt 12 ]; do
		if $IP netns exec "$ns" /bin/grep -qi ":$hex " \
			/proc/net/tcp6 2>/dev/null; then
			echo "READY port=$port" >"$ready"
			break
		fi
		sleep 1
		i=$((i + 1))
	done
	if [ ! -f "$ready" ]; then
		echo "STARTUP_TIMEOUT port=$port" >"$ready"
	fi
	if grep -q '^READY' "$ready" 2>/dev/null; then
		echo "H5_SERVER_READY $id"
		return 0
	fi
	echo "H5_SERVER_FAIL $id"
	return 1
}

server_state() {
	id=$1
	base=$LOGDIR/server-$id
	echo "H5SERVER_BEGIN $id"
	for part in ready out err pid watchdog; do
		echo "H5SERVER_SECTION $part"
		file="$base.$part"
		[ "$part" = "out" ] && file="$base.json"
		if [ -f "$file" ]; then
			cat "$file"
		else
			echo "__ABSENT__"
		fi
	done
	if [ -f "$base.pid" ]; then
		pid=$(cat "$base.pid")
		if kill -0 "$pid" 2>/dev/null; then
			echo "H5SERVER_RUNNING"
		else
			echo "H5SERVER_DONE"
		fi
	else
		echo "H5SERVER_DONE"
	fi
	echo "H5SERVER_END $id"
}

server_clean() {
	id=$1
	base=$LOGDIR/server-$id
	if [ -f "$base.pid" ]; then
		pid=$(cat "$base.pid")
		kill "$pid" 2>/dev/null || true
	fi
	if [ -f "$base.watchdog" ]; then
		wd=$(cat "$base.watchdog")
		kill "$wd" 2>/dev/null || true
	fi
	sleep 1
	echo "H5_SERVER_CLEAN $id"
}

stats() {
	echo "H5STAT_BEGIN"
	echo "H5STAT_SECTION proc_stat"
	cat /proc/stat
	echo "H5STAT_SECTION softirqs"
	cat /proc/softirqs
	echo "H5STAT_SECTION interrupts"
	cat /proc/interrupts
	echo "H5STAT_SECTION netdev"
	cat /proc/net/dev
	echo "H5STAT_SECTION meminfo"
	grep -E '^(MemAvailable|Shmem|Slab|SUnreclaim):' /proc/meminfo
	echo "H5STAT_SECTION vmstat"
	grep -E '^(oom_kill|allocstall|pgscan_direct|pgsteal_direct)' /proc/vmstat
	echo "H5STAT_SECTION modules"
	grep '^srv6_core ' /proc/modules 2>/dev/null || echo "__ABSENT__"
	echo "H5STAT_SECTION vxlan"
	for f in rx_packets tx_packets rx_bytes tx_bytes rx_dropped tx_dropped \
		rx_errors tx_errors; do
		printf '%s ' "$f"
		cat "/sys/class/net/$UNDERLAY/statistics/$f" 2>/dev/null || \
			echo unavailable
	done
	echo "H5STAT_SECTION thermal"
	for z in /sys/class/thermal/thermal_zone*; do
		[ -e "$z/temp" ] && echo "$z $(cat "$z/temp")"
	done
	echo "H5STAT_SECTION dmesg_fail"
	echo "H5_DMESG_FAIL $(dmesg 2>/dev/null | grep -Eci \
		'out of memory|oom-kill|page allocation failure|allocation failure')"
	echo "H5STAT_END"
}

usage() {
	echo "usage: $0 {baseline-setup|baseline-check|baseline-cleanup|" \
		"dad-ready|route-get|counters|server-bg|server-state|" \
		"server-clean|stats}" >&2
	exit 2
}

case "${1:-}" in
	baseline-setup) shift; baseline_setup "$@" ;;
	baseline-check) shift; baseline_check "$@" ;;
	baseline-cleanup) shift; baseline_cleanup "$@" ;;
	dad-ready) shift; dad_ready "$@" ;;
	route-get) shift; route_get "$@" ;;
	counters) shift; counters "$@" ;;
	server-bg) shift; server_bg "$@" ;;
	server-state) shift; server_state "$@" ;;
	server-clean) shift; server_clean "$@" ;;
	stats) shift; stats "$@" ;;
	setup) shift; baseline_setup "$@" ;;
	check) shift; baseline_check "$@" ;;
	cleanup) shift; baseline_cleanup "$@" ;;
	*) usage ;;
esac
