#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H5 physical benchmark harness (ER-X side).
#
# Adds only the H5 baseline receiver/route and a separate H5_BOUNDARY chain on
# top of the H4-qualified topology.  It never edits or flushes H4_BOUNDARY and
# never removes the H4 harness state.  Traffic is generated with the target's
# own iperf3; no runtime archive is staged.
#
# Environment:
#   H5_IP              ip binary (default /sbin/ip)
#   H5_IP6TABLES       ip6tables binary (default /sbin/ip6tables)
#   H5_BASELINE_ADDR   documented H5 baseline receiver (default 2001:db8:5000::11)
#   H5_BASELINE_NS     ER-X receiver namespace (default h4e1)
#   H5_BASELINE_DEV    receiver interface inside that namespace (default h4e1s)
#   H5_BASELINE_IFACE  ER-X main-namespace veth (default h4e1i)
#   H5_UNDERLAY        underlay interface (default vxlan900)
#   H5_PEER            Jayne macvlan source address (required for setup)
#   H5_LOG_DIR         private H5 log directory (default /tmp/h4/h5)
set -u

IP=${H5_IP:-/sbin/ip}
IPT=${H5_IP6TABLES:-/sbin/ip6tables}
BASELINE_ADDR=${H5_BASELINE_ADDR:-2001:db8:5000::11}
BASELINE_NS=${H5_BASELINE_NS:-h4e1}
BASELINE_DEV=${H5_BASELINE_DEV:-h4e1s}
BASELINE_IFACE=${H5_BASELINE_IFACE:-h4e1i}
UNDERLAY=${H5_UNDERLAY:-vxlan900}
PEER=${H5_PEER:-}
LOGDIR=${H5_LOG_DIR:-/tmp/h4/h5}

fail() {
	echo "H5_FAIL: $*" >&2
	return 1
}

chain_exists() {
	$IPT -t mangle -S H5_BOUNDARY >/dev/null 2>&1
}

setup() {
	[ -n "$PEER" ] || fail "H5_PEER is required"
	if chain_exists; then
		fail "H5_BOUNDARY already exists; refusing to overwrite retained state"
		return 1
	fi
	if $IP -6 route show "$BASELINE_ADDR/128" 2>/dev/null | grep -q .; then
		fail "H5 baseline route already present; refusing to overwrite"
		return 1
	fi
	mkdir -p "$LOGDIR" || { fail "mkdir $LOGDIR"; return 1; }
	$IP -n "$BASELINE_NS" -6 addr replace "$BASELINE_ADDR/128" \
		dev "$BASELINE_DEV" nodad || { fail "baseline address"; return 1; }
	$IP -6 route replace "$BASELINE_ADDR/128" dev "$BASELINE_IFACE" || {
		fail "baseline route"; return 1;
	}
	$IPT -t mangle -N H5_BOUNDARY || { fail "H5_BOUNDARY create"; return 1; }
	$IPT -t mangle -A H5_BOUNDARY -i "$UNDERLAY" -s "$PEER" \
		-d "$BASELINE_ADDR/128" -m comment \
		--comment h5-baseline-allow -j ACCEPT || {
		fail "H5 baseline allow"; return 1;
	}
	$IPT -t mangle -A H5_BOUNDARY -m comment \
		--comment h5-baseline-return -j RETURN || {
		fail "H5 baseline return"; return 1;
	}
	$IPT -t mangle -I PREROUTING 1 -j H5_BOUNDARY || {
		fail "H5 boundary jump"; return 1;
	}
	echo "H5_SETUP PASS"
}

cleanup() {
	rc=0
	# Stop any experiment-owned iperf3 process (server or ER-X-local client).
	ps 2>/dev/null | grep -E 'iperf3' | grep -v grep | \
		awk '{print $1}' | while read -r pid; do
		[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
	done
	if $IPT -t mangle -S PREROUTING 2>/dev/null | grep -q -- '-j H5_BOUNDARY'; then
		$IPT -t mangle -D PREROUTING -j H5_BOUNDARY || rc=1
	fi
	if chain_exists; then
		$IPT -t mangle -F H5_BOUNDARY || rc=1
		$IPT -t mangle -X H5_BOUNDARY || rc=1
	fi
	$IP -6 route del "$BASELINE_ADDR/128" 2>/dev/null || true
	$IP -n "$BASELINE_NS" -6 addr del "$BASELINE_ADDR/128" \
		dev "$BASELINE_DEV" 2>/dev/null || true
	if chain_exists; then
		fail "H5_BOUNDARY remains"
		rc=1
	fi
	if $IP -6 route show "$BASELINE_ADDR/128" 2>/dev/null | grep -q .; then
		fail "H5 baseline route remains"
		rc=1
	fi
	if [ "$rc" -eq 0 ]; then
		echo "H5_CLEANUP PASS"
	else
		echo "H5_CLEANUP FAIL"
	fi
	return "$rc"
}

check() {
	rc=0
	chain_exists || { fail "H5_BOUNDARY missing"; rc=1; }
	$IP -6 route show "$BASELINE_ADDR/128" 2>/dev/null | grep -q . || {
		fail "H5 baseline route missing"; rc=1;
	}
	$IP -n "$BASELINE_NS" -6 addr show dev "$BASELINE_DEV" 2>/dev/null | \
		grep -q "$BASELINE_ADDR" || {
		fail "H5 baseline address missing"; rc=1;
	}
	[ "$rc" -eq 0 ] && echo "H5_CHECK PASS"
	return "$rc"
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
	rm -f "$out" "$err" "$pidfile" "$ready" "$wd"
	$IP netns exec "$ns" /usr/bin/iperf3 -s -1 -J -p "$port" \
		-B "$addr" >"$out" 2>"$err" &
	child=$!
	echo "$child" >"$pidfile"
	(
		sleep $((tmo + 15))
		echo "LIFETIME_EXCEEDED port=$port" >"$ready.limit"
		kill "$child" 2>/dev/null
	) &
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
		if [ -f "$base.$part" ]; then
			cat "$base.$part"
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
	echo "usage: $0 {setup|cleanup|check|server-bg|server-state|server-clean|stats}" >&2
	exit 2
}

case "${1:-}" in
	setup) shift; setup "$@" ;;
	cleanup) shift; cleanup "$@" ;;
	check) shift; check "$@" ;;
	server-bg) shift; server_bg "$@" ;;
	server-state) shift; server_state "$@" ;;
	server-clean) shift; server_clean "$@" ;;
	stats) shift; stats "$@" ;;
	*) usage ;;
esac
