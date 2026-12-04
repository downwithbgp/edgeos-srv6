#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H7 resource-aware FRR startup guard.
#
# Starts a private FRR daemon set sequentially, gates on host resources,
# measures each daemon, requires an explicit readiness check, verifies the
# management listeners, and rolls back every process it started on failure.
# The caller may also install the matching local watchdog, which continues
# to run independently of the SSH/controller session.
#
# This script is deliberately configuration-driven so the same sequence can
# be exercised off-device with stub daemons.
set -u

: "${H7_BIN:=/usr/lib/edgeos-frr/current/bin}"
: "${H7_RUN:=/run/edgeos-frr/h7}"
: "${H7_CONF:=$H7_RUN/conf}"
: "${H7_LOG:=$H7_RUN/log}"
: "${H7_DAEMONS:=mgmtd zebra staticd bgpd}"
: "${H7_MEM_MIN_KB:=100000}"
: "${H7_LOAD_MAX:=2.0}"
: "${H7_TMP_MIN_KB:=20000}"
: "${H7_START_TIMEOUT:=20}"
: "${H7_READY_TIMEOUT:=15}"
: "${H7_BGPD_PORT:=1179}"
: "${H7_NETNS:=}"
: "${H7_MGMT_PORTS:=22 443}"
: "${H7_MGMT_CHECK_CMD:=}"
: "${H7_READY_FILE_DIR:=}"
: "${H7_METRICS:=$H7_LOG/metrics.log}"
: "${H7_HEARTBEAT:=$H7_RUN/heartbeat}"
: "${H7_STATE:=$H7_RUN/state}"
: "${H7_WATCHDOG_SCRIPT:=}"
: "${H7_WATCHDOG_TIMEOUT:=30}"
: "${H7_WATCHDOG_LOG:=$H7_LOG/watchdog.log}"
: "${H7_WATCHDOG_CLEANUP:=}"
: "${H7_WATCHDOG_SKIP_IDENTITY:=0}"
: "${H7_GUARD_SKIP_IDENTITY:=0}"
: "${H7_STOP_AFTER:=0}"
: "${H7_SUPERVISE:=1}"

PASS=0
FAIL=0
STARTED=""
WATCHDOG_PID=""

mkdir -p "$H7_RUN" "$H7_CONF" "$H7_LOG"
: > "$H7_METRICS"
: > "$H7_LOG/guard.log"

log() {
	now=$(date -u +%s 2>/dev/null || echo 0)
	echo "$now $*" >> "$H7_LOG/guard.log"
	echo "$*"
}
ok() { PASS=$((PASS + 1)); log "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); log "FAIL: $*"; }
beat() {
	now=$(date -u +%s 2>/dev/null || echo 0)
	echo "$now" > "$H7_HEARTBEAT"
}

mem_available_kb() {
	awk '/^MemAvailable:/ {print $2; exit}' /proc/meminfo 2>/dev/null
}

load1() {
	cut -d' ' -f1 /proc/loadavg 2>/dev/null
}

tmp_avail_kb() {
	df -Pk "$H7_RUN" 2>/dev/null | awk 'NR==2 {print $4; exit}'
}

management_ok() {
	if [ -n "$H7_MGMT_CHECK_CMD" ]; then
		sh -c "$H7_MGMT_CHECK_CMD" >/dev/null 2>&1
		return $?
	fi
	for port in $H7_MGMT_PORTS; do
		if command -v ss >/dev/null 2>&1; then
			ss -ltn 2>/dev/null | awk '{print $4}' | \
				grep -q ":$port$" || return 1
		elif command -v nc >/dev/null 2>&1; then
			nc -z 127.0.0.1 "$port" >/dev/null 2>&1 || return 1
		fi
	done
	return 0
}

resource_gate() {
	mem=$(mem_available_kb)
	load=$(load1)
	tmp=$(tmp_avail_kb)
	[ -n "$mem" ] || mem=0
	[ -n "$load" ] || load=0
	[ -n "$tmp" ] || tmp=0
	log "resource gate: mem_available_kb=$mem load1=$load tmp_avail_kb=$tmp"
	awk -v m="$mem" -v lo="$load" -v t="$tmp" \
		-v mm="$H7_MEM_MIN_KB" -v lm="$H7_LOAD_MAX" -v tm="$H7_TMP_MIN_KB" \
		'BEGIN { exit !(m >= mm && lo <= lm && t >= tm) }'
}

probe_resources() {
	tag=$1
	mem=$(mem_available_kb)
	load=$(load1)
	tmp=$(tmp_avail_kb)
	echo "$tag resources mem_available_kb=${mem:-0} load1=${load:-0} tmp_avail_kb=${tmp:-0}" \
		>> "$H7_METRICS"
}

measure() {
	name=$1
	pid=$2
	tag=$3
	status="/proc/$pid/status"
	if [ -r "$status" ]; then
		rss=$(awk '/^VmRSS:/ {print $2}' "$status" 2>/dev/null)
		vsz=$(awk '/^VmSize:/ {print $2}' "$status" 2>/dev/null)
		threads=$(awk '/^Threads:/ {print $2}' "$status" 2>/dev/null)
		echo "$tag $name pid=$pid rss_kb=${rss:-0} vsize_kb=${vsz:-0} threads=${threads:-0}" \
			>> "$H7_METRICS"
	else
		echo "$tag $name pid=$pid status=missing" >> "$H7_METRICS"
	fi
}

ready_check() {
	name=$1
	if [ -n "$H7_READY_FILE_DIR" ]; then
		[ -f "$H7_READY_FILE_DIR/$name.ready" ]
		return $?
	fi
	[ -x "$H7_BIN/vtysh" ] || return 1
	"$H7_BIN/vtysh" -N h7 -c 'show daemons' 2>/dev/null | \
		grep -q "$name"
}

pid_of() {
	name=$1
	[ -r "$H7_RUN/$name.pid" ] && cat "$H7_RUN/$name.pid" 2>/dev/null
}

start_one() {
	name=$1
	pidfile="$H7_RUN/$name.pid"
	rm -f "$pidfile"
	args="-N h7 -d -i $pidfile -u root -g root --log file:$H7_LOG/$name.log --log-level info"
	case "$name" in
	zebra|bgpd)
		args="$args -z $H7_RUN/zserv.api -f $H7_CONF/$name.conf"
		;;
	staticd)
		# This staticd build rejects -f (the config-file option is not
		# compiled in); it registers with mgmtd/zebra and needs no file
		# for the lifecycle daemon set.  Option A started it the same way.
		args="$args -z $H7_RUN/zserv.api"
		;;
	esac
	if [ "$name" = bgpd ]; then
		args="$args -p $H7_BGPD_PORT"
	fi
	cmd="$H7_BIN/$name $args"
	if [ -n "$H7_NETNS" ]; then
		cmd="ip netns exec $H7_NETNS $cmd"
	fi
	log "starting $name: $cmd"
	if command -v timeout >/dev/null 2>&1; then
		timeout "$H7_START_TIMEOUT" sh -c "$cmd </dev/null >>$H7_LOG/$name.out 2>&1"
		rc=$?
	else
		# EdgeOS may not ship timeout(1); bound the start with a wait loop.
		sh -c "$cmd </dev/null >>$H7_LOG/$name.out 2>&1" &
		child=$!
		i=0
		while kill -0 "$child" 2>/dev/null && [ "$i" -lt "$H7_START_TIMEOUT" ]; do
			sleep 1
			i=$((i + 1))
		done
		if kill -0 "$child" 2>/dev/null; then
			kill "$child" 2>/dev/null || true
			rc=124
		else
			wait "$child"
			rc=$?
		fi
	fi
	if [ "$rc" -ne 0 ]; then
		bad "$name start command rc=$rc"
		for f in "$H7_LOG/$name.out" "$H7_LOG/$name.log"; do
			if [ -f "$f" ]; then
				echo "--- $f ---" >> "$H7_LOG/guard.log"
				tail -20 "$f" >> "$H7_LOG/guard.log"
			fi
		done
		return 1
	fi
	pid=$(pid_of "$name")
	i=0
	while { [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; } && \
		[ "$i" -lt 5 ]; do
		sleep 1
		pid=$(pid_of "$name")
		i=$((i + 1))
	done
	if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
		bad "$name did not leave a live process"
		return 1
	fi
	STARTED="$STARTED $name"
	measure "$name" "$pid" start
	beat
	i=0
	while [ "$i" -lt "$H7_READY_TIMEOUT" ]; do
		if ready_check "$name"; then
			measure "$name" "$pid" ready
			probe_resources "post-ready-$name"
			ok "$name ready (pid=$pid)"
			return 0
		fi
		kill -0 "$pid" 2>/dev/null || break
		sleep 1
		i=$((i + 1))
	done
	bad "$name readiness timeout"
	return 1
}

rollback() {
	[ -n "$STARTED" ] || return 0
	log "rolling back:$STARTED"
	for name in $(echo "$STARTED" | tr ' ' '\n' | sed '1!G;h;$!d'); do
		pid=$(pid_of "$name")
		if [ -n "$pid" ] && [ "$H7_GUARD_SKIP_IDENTITY" != 1 ] && \
			[ -r "/proc/$pid/comm" ]; then
			comm=$(cat "/proc/$pid/comm" 2>/dev/null)
			case "$comm" in
			"$name"|"$name"*) ;;
			*)
				log "rollback skips pid=$pid comm=${comm:-unknown} expected=$name"
				rm -f "$H7_RUN/$name.pid" "$H7_RUN/$name.vty" 2>/dev/null || true
				continue
				;;
			esac
		fi
		if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
			kill "$pid" 2>/dev/null || true
			i=0
			while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 5 ]; do
				sleep 1
				i=$((i + 1))
			done
			kill -9 "$pid" 2>/dev/null || true
		fi
		rm -f "$H7_RUN/$name.pid" "$H7_RUN/$name.vty" \
			"$H7_RUN/$name.ready" 2>/dev/null || true
		log "stopped $name"
	done
	rm -f "$H7_RUN/zserv.api" 2>/dev/null || true
	STARTED=""
}

stop_watchdog() {
	if [ -n "$WATCHDOG_PID" ] && kill -0 "$WATCHDOG_PID" 2>/dev/null; then
		kill "$WATCHDOG_PID" 2>/dev/null || true
	fi
	WATCHDOG_PID=""
}

start_watchdog() {
	[ -n "$H7_WATCHDOG_SCRIPT" ] || return 0
	H7_WD_RUN="$H7_RUN" H7_WD_LOG="$H7_LOG" \
	H7_WD_HEARTBEAT="$H7_HEARTBEAT" H7_WD_TIMEOUT="$H7_WATCHDOG_TIMEOUT" \
	H7_WD_CLEANUP="$H7_WATCHDOG_CLEANUP" \
	H7_WD_MGMT_CHECK_CMD="$H7_MGMT_CHECK_CMD" \
	H7_WD_SKIP_IDENTITY="$H7_WATCHDOG_SKIP_IDENTITY" \
		nohup sh "$H7_WATCHDOG_SCRIPT" \
		>>"$H7_WATCHDOG_LOG" 2>&1 &
	WATCHDOG_PID=$!
	echo "$WATCHDOG_PID" > "$H7_RUN/watchdog.pid"
	ok "local watchdog started (pid=$WATCHDOG_PID)"
}

trap 'log "signal received"; rollback; stop_watchdog; exit 1' INT TERM HUP

log "H7 FRR startup guard begin"
echo "starting" > "$H7_STATE"
start_watchdog
beat

if ! resource_gate; then
	bad "resource gate refused startup"
	echo "refused" > "$H7_STATE"
	stop_watchdog
	log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
	exit 1
fi
ok "resource gate accepted"

if ! management_ok; then
	bad "management listeners unavailable before startup"
	echo "refused" > "$H7_STATE"
	stop_watchdog
	log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
	exit 1
fi
ok "management listeners reachable before startup"

for name in $H7_DAEMONS; do
	beat
	probe_resources "pre-start-$name"
	if ! start_one "$name"; then
		rollback
		echo "failed" > "$H7_STATE"
		stop_watchdog
		log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
		exit 1
	fi
	if ! management_ok; then
		bad "management listeners unavailable after $name"
		rollback
		echo "failed" > "$H7_STATE"
		stop_watchdog
		log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
		exit 1
	fi
	ok "management listeners remain reachable after $name"
done

echo "running" > "$H7_STATE"
probe_resources "all-ready"
ok "all daemons ready"
measure_all() {
	for name in $H7_DAEMONS; do
		pid=$(pid_of "$name")
		[ -n "$pid" ] && measure "$name" "$pid" final
	done
}
measure_all
beat

if [ "$H7_STOP_AFTER" != 1 ] && [ "$H7_SUPERVISE" != 1 ]; then
	bad "unsupported lifecycle combination: no stop and no supervise"
	rollback
	stop_watchdog
	echo "failed" > "$H7_STATE"
	log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
	exit 1
fi
if [ "$H7_STOP_AFTER" = 1 ]; then
	rollback
	stop_watchdog
	echo "stopped" > "$H7_STATE"
	ok "guard stopped the daemon set after verification"
	log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
	exit 0
fi
if [ "$H7_SUPERVISE" = 1 ]; then
	log "supervising; heartbeat every 2s"
	while :; do
		beat
		sleep 2
	done
fi
log "H7_GUARD_RESULT pass=$PASS fail=$FAIL"
exit 0
