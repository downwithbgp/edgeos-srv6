#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Off-device exercise of the H7 FRR startup guard and local watchdog.
# Runs inside a disposable container; stub daemons stand in for FRR.
set -u
BASE=/tmp/h7life
BIN=$BASE/bin
RUN=$BASE/run
CONF=$BASE/conf
LOG=$BASE/log
READY=$BASE/ready
PASS=0
FAIL=0
ok() { PASS=$((PASS + 1)); echo "PASS: $*"; }
bad() { FAIL=$((FAIL + 1)); echo "FAIL: $*"; }

fake_daemon() {
	name=$1
	mode=$2
	cat > "$BIN/$name" <<EOF
#!/bin/sh
pidfile=
while [ \$# -gt 0 ]; do
	case "\$1" in
	-i) pidfile=\$2; shift 2 ;;
	*) shift ;;
	esac
done
[ -n "\$pidfile" ] || pidfile=$RUN/$name.pid
case "$mode" in
crash) exit 1 ;;
hang)
	nohup sh -c 'trap "exit 0" TERM; while :; do sleep 1; done' >/dev/null 2>&1 &
	echo \$! > "\$pidfile"
	exit 0
	;;
*)
	nohup sh -c 'trap "exit 0" TERM; while :; do sleep 1; done' >/dev/null 2>&1 &
	echo \$! > "\$pidfile"
	[ -n "\${H7_FAKE_READY_DIR:-}" ] && touch "\$H7_FAKE_READY_DIR/$name.ready"
	exit 0
	;;
esac
EOF
	chmod +x "$BIN/$name"
}

reset_fakes() {
	# Stop only the lab's own processes.
	for f in "$RUN"/*.pid; do
		[ -f "$f" ] || continue
		pid=$(cat "$f" 2>/dev/null || echo "")
		[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
	done
	pkill -f 'frr_guard.sh' 2>/dev/null || true
	pkill -f 'frr_watchdog.sh' 2>/dev/null || true
	pkill -f 'h7life/mgmt.py' 2>/dev/null || true
	rm -rf "$RUN" "$LOG" "$READY" "$CONF"
	mkdir -p "$RUN" "$LOG" "$READY" "$CONF" "$BIN"
	fake_daemon mgmtd ok
	fake_daemon zebra ok
	fake_daemon staticd ok
	fake_daemon bgpd ok
	nohup python3 "$BASE/mgmt.py" >/dev/null 2>&1 &
	echo $! > "$RUN/mgmt.pid"
	sleep 1
}

no_pids() {
	for f in "$RUN"/*.pid; do
		[ -f "$f" ] || continue
		case "$f" in
		*/mgmt.pid|*/watchdog.pid|*/guard.pid) continue ;;
		esac
		pid=$(cat "$f" 2>/dev/null || echo "")
		if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
			return 1
		fi
	done
	return 0
}

guard_env() {
	env H7_BIN=$BIN H7_RUN=$RUN H7_CONF=$CONF H7_LOG=$LOG \
	H7_READY_FILE_DIR=$READY H7_FAKE_READY_DIR=$READY \
	H7_MGMT_CHECK_CMD="python3 $BASE/mgmt_check.py" \
	H7_MEM_MIN_KB=1 H7_LOAD_MAX=100 H7_TMP_MIN_KB=1 \
	H7_START_TIMEOUT=5 H7_READY_TIMEOUT=3 \
	H7_WATCHDOG_SCRIPT="$BASE/frr_watchdog.sh" \
	H7_WATCHDOG_TIMEOUT=4 H7_WATCHDOG_LOG="$LOG/watchdog.log" \
	H7_WATCHDOG_SKIP_IDENTITY=1 H7_GUARD_SKIP_IDENTITY=1 \
	"$@"
}

case_healthy() {
	reset_fakes
	out=$(guard_env H7_STOP_AFTER=1 H7_SUPERVISE=0 \
		sh "$BASE/frr_guard.sh" 2>&1)
	echo "$out"
	echo "$out" | grep -q 'H7_GUARD_RESULT pass=.* fail=0' && \
		ok "healthy startup passes" || bad "healthy startup"
	grep -q '^start mgmtd' "$LOG/metrics.log" && \
		ok "per-daemon start measurement recorded" || \
		bad "start measurement missing"
	grep -q '^final bgpd' "$LOG/metrics.log" && \
		ok "final per-daemon measurement recorded" || \
		bad "final measurement missing"
	no_pids && ok "healthy guard leaves no daemon processes" || \
		bad "healthy guard left daemon processes"
}

case_hang() {
	reset_fakes
	fake_daemon zebra hang
	out=$(guard_env H7_STOP_AFTER=1 H7_SUPERVISE=0 \
		sh "$BASE/frr_guard.sh" 2>&1)
	echo "$out"
	echo "$out" | grep -q 'FAIL: zebra readiness timeout' && \
		ok "readiness timeout is detected" || bad "readiness timeout"
	echo "$out" | grep -q 'H7_GUARD_RESULT pass=.* fail=[1-9]' && \
		ok "hung daemon fails the guard" || bad "hung daemon did not fail"
	no_pids && ok "rollback stops the already-started daemons" || \
		bad "rollback left daemon processes"
}

case_crash() {
	reset_fakes
	fake_daemon staticd crash
	out=$(guard_env H7_STOP_AFTER=1 H7_SUPERVISE=0 \
		sh "$BASE/frr_guard.sh" 2>&1)
	echo "$out"
	echo "$out" | grep -q 'FAIL: staticd start command' && \
		ok "daemon startup failure is detected" || bad "startup failure"
	echo "$out" | grep -q 'H7_GUARD_RESULT pass=.* fail=[1-9]' && \
		ok "crashed daemon fails the guard" || bad "crashed daemon did not fail"
	no_pids && ok "rollback after a crash leaves no daemons" || \
		bad "rollback after crash left daemons"
}

case_gate() {
	reset_fakes
	out=$(guard_env H7_MEM_MIN_KB=999999999 H7_STOP_AFTER=1 \
		H7_SUPERVISE=0 sh "$BASE/frr_guard.sh" 2>&1)
	echo "$out"
	echo "$out" | grep -q 'FAIL: resource gate refused startup' && \
		ok "resource gate refuses low memory" || bad "resource gate"
	echo "$out" | grep -q 'H7_GUARD_RESULT pass=.* fail=[1-9]' && \
		ok "resource refusal fails the guard" || bad "resource refusal"
	no_pids && ok "resource refusal starts no daemons" || \
		bad "resource refusal started daemons"
}

case_watchdog() {
	reset_fakes
	guard_env H7_STOP_AFTER=0 H7_SUPERVISE=1 \
		sh "$BASE/frr_guard.sh" >"$LOG/guard-supervise.out" 2>&1 &
	gpid=$!
	echo "$gpid" > "$RUN/guard.pid"
	i=0
	while [ "$i" -lt 20 ]; do
		grep -q '^running$' "$RUN/state" 2>/dev/null && break
		sleep 1
		i=$((i + 1))
	done
	if [ "$(cat "$RUN/state" 2>/dev/null)" = running ]; then
		ok "guard reaches running state"
	else
		bad "guard did not reach running state"
	fi
	# Remove the management listener; the watchdog must kill the set.
	kill "$(cat "$RUN/mgmt.pid" 2>/dev/null)" 2>/dev/null || true
	i=0
	while [ "$i" -lt 20 ]; do
		grep -q 'WATCHDOG_TRIGGERED' "$LOG/watchdog.log" 2>/dev/null && break
		sleep 1
		i=$((i + 1))
	done
	if grep -q 'WATCHDOG_TRIGGERED reason=management-unreachable' \
		"$LOG/watchdog.log" 2>/dev/null; then
		ok "watchdog triggers on management loss"
	else
		bad "watchdog did not trigger on management loss"
	fi
	i=0
	while [ "$i" -lt 40 ]; do
		grep -q 'WATCHDOG_EXIT' "$LOG/watchdog.log" 2>/dev/null && break
		sleep 1
		i=$((i + 1))
	done
	if grep -q 'WATCHDOG_EXIT' "$LOG/watchdog.log" 2>/dev/null; then
		ok "watchdog completes containment"
	else
		bad "watchdog did not complete containment"
	fi
	no_pids && ok "watchdog removes the daemon set" || \
		bad "watchdog left daemon processes"
	if kill -0 "$gpid" 2>/dev/null; then
		ok "watchdog does not kill the guard"
	else
		bad "watchdog killed the guard"
	fi
	kill "$gpid" 2>/dev/null || true
	wait "$gpid" 2>/dev/null || true
}

case_watchdog_identity() {
	idrun=$BASE/identity
	idlog=$idrun/watchdog.log
	rm -rf "$idrun"; mkdir -p "$idrun"
	echo 0 > "$idrun/heartbeat"
	sh -c 'sleep 60' & stranger=$!
	sleep 60 & sleeper=$!
	echo "$stranger" > "$idrun/stranger.pid"
	echo "$sleeper" > "$idrun/sleep.pid"
	H7_WD_RUN=$idrun H7_WD_LOG=$idrun H7_WD_HEARTBEAT=$idrun/heartbeat 	H7_WD_TIMEOUT=1 H7_WD_INTERVAL=1 H7_WD_SKIP_IDENTITY=0 	H7_WD_MGMT_CHECK_CMD= sh "$BASE/frr_watchdog.sh" >/dev/null 2>&1 &
	wd=$!
	i=0
	while [ "$i" -lt 15 ]; do
		grep -qE 'WATCHDOG_EXIT|WATCHDOG_INCOMPLETE' "$idlog" 2>/dev/null && break
		sleep 1
		i=$((i + 1))
	done
	wait "$wd" 2>/dev/null || true
	grep -q 'stale pidfile' "$idlog" && 		ok "identity mismatch skips a stranger pid" || 		bad "identity mismatch not detected"
	grep -q 'WATCHDOG_INCOMPLETE skipped=1' "$idlog" && 		ok "incomplete containment is reported" || 		bad "incomplete containment not reported"
	kill -0 "$stranger" 2>/dev/null && 		ok "stranger process survives the watchdog" || 		bad "stranger process was killed"
	kill -0 "$sleeper" 2>/dev/null && 		bad "matching process was not killed" || 		ok "matching comm process is killed"
	[ ! -e "$idrun/stranger.pid" ] && [ ! -e "$idrun/sleep.pid" ] && 		ok "stale pidfiles are removed" || bad "pidfiles remain"
	kill -9 "$stranger" "$sleeper" 2>/dev/null || true
	rm -rf "$idrun"
}

reset_fakes
case_healthy
case_hang
case_crash
case_gate
case_watchdog
case_watchdog_identity
echo "H7LIFECYCLE_RESULT pass=$PASS fail=$FAIL"
[ "$FAIL" -eq 0 ]
