#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H7 local FRR watchdog.
#
# Runs independently of the controller/SSH session.  It kills only the
# experiment PIDs recorded in $H7_WD_RUN/*.pid and then runs the caller's
# bounded cleanup command.  It triggers when the guard heartbeat is stale or
# when the management listener check fails repeatedly.
set -u

: "${H7_WD_RUN:=/run/edgeos-frr/h7}"
: "${H7_WD_LOG:=/tmp/h7/log}"
: "${H7_WD_HEARTBEAT:=$H7_WD_RUN/heartbeat}"
: "${H7_WD_TIMEOUT:=30}"
: "${H7_WD_CLEANUP:=}"
: "${H7_WD_MGMT_CHECK_CMD:=}"
: "${H7_WD_MGMT_FAILURES:=3}"
: "${H7_WD_INTERVAL:=2}"
: "${H7_WD_SKIP_IDENTITY:=0}"

LOG="$H7_WD_LOG/watchdog.log"
mkdir -p "$H7_WD_LOG" "$H7_WD_RUN"
now() { date -u +%s 2>/dev/null || echo 0; }
log() { echo "$(now) $*" >> "$LOG"; }

mgmt_fail=0
while :; do
	sleep "$H7_WD_INTERVAL"
	now_s=$(now)
	beat=0
	if [ -r "$H7_WD_HEARTBEAT" ]; then
		read -r beat < "$H7_WD_HEARTBEAT" 2>/dev/null || beat=0
	fi
	[ -n "$beat" ] || beat=0
	case "$beat" in
	*[!0-9]*) beat=0 ;;
	esac
	if [ "$now_s" -gt 0 ] && [ $((now_s - beat)) -gt "$H7_WD_TIMEOUT" ]; then
		log "WATCHDOG_TRIGGERED reason=stale-heartbeat age=$((now_s - beat))s"
		trigger=1
	else
		trigger=0
	fi
	if [ -n "$H7_WD_MGMT_CHECK_CMD" ] && [ "$trigger" -eq 0 ]; then
		if sh -c "$H7_WD_MGMT_CHECK_CMD" >/dev/null 2>&1; then
			mgmt_fail=0
		else
			mgmt_fail=$((mgmt_fail + 1))
			log "management check failed ($mgmt_fail/$H7_WD_MGMT_FAILURES)"
			if [ "$mgmt_fail" -ge "$H7_WD_MGMT_FAILURES" ]; then
				log "WATCHDOG_TRIGGERED reason=management-unreachable"
				trigger=1
			fi
		fi
	fi
	if [ "$trigger" -eq 1 ]; then
		skipped=0
		for pidfile in "$H7_WD_RUN"/*.pid; do
			[ -f "$pidfile" ] || continue
			case "$pidfile" in
			*/watchdog.pid|*/guard.pid|*/mgmt.pid) continue ;;
			esac
			pid=$(cat "$pidfile" 2>/dev/null || echo "")
			[ -n "$pid" ] || continue
			stem=$(basename "$pidfile" .pid)
			if [ "$H7_WD_SKIP_IDENTITY" != 1 ] && [ -r "/proc/$pid/comm" ]; then
				comm=$(cat "/proc/$pid/comm" 2>/dev/null)
				case "$comm" in
				"$stem"|"$stem"*) ;;
				*)
					log "stale pidfile $pidfile pid=$pid comm=${comm:-unknown} expected=$stem"
					skipped=$((skipped + 1))
					rm -f "$pidfile" "$H7_WD_RUN/$stem.vty" 2>/dev/null || true
					continue
					;;
				esac
			fi
			if kill -0 "$pid" 2>/dev/null; then
				log "stopping pid=$pid from $pidfile"
				kill "$pid" 2>/dev/null || true
				i=0
				while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 2 ]; do
					sleep 1
					i=$((i + 1))
				done
				kill -9 "$pid" 2>/dev/null || true
			fi
			rm -f "$pidfile" "$H7_WD_RUN/$(basename "$pidfile" .pid).vty" 2>/dev/null || true
		done
		if [ -n "$H7_WD_CLEANUP" ]; then
			log "running cleanup: $H7_WD_CLEANUP"
			sh -c "$H7_WD_CLEANUP" >> "$LOG" 2>&1 || true
		fi
		if [ "$skipped" -gt 0 ]; then
			log "WATCHDOG_INCOMPLETE skipped=$skipped"
			exit 1
		fi
		log "WATCHDOG_EXIT"
		exit 0
	fi
done
