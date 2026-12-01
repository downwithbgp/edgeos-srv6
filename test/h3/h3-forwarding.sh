#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H3 isolated SRv6 forwarding qualification harness.
#
# Runs on the target EdgeOS router, or in the Malta 4.14.54 reference guest.
# Four disposable namespaces are connected only by dedicated veth pairs:
#
#   h3src (source + SRv6 ingress) -- h3mid (End/End.X) -- h3term (End.DT6) -- h3dst
#
# The harness never touches production interfaces, routes, RPDB, firewall, FRR
# or sysctls outside the four experimental namespaces. It never loads a module.
# It does not remove the candidate module; the runbook performs the single
# normal removal after this harness reports refcount 0.
#
# Environment:
#   H3_IP                  ip binary (default /sbin/ip)
#   H3_TOOLS               directory with udp6, tcp6 and srv6sniff (default /tmp/h3/bin)
#   H3_LOG_DIR             evidence directory (default /tmp/h3/logs)
#   H3_MODULE              candidate module name (default srv6_core)
#   H3_DRILL_FAIL          checkpoint tag (A-E) to inject a deliberate abort
#   H3_DRILL_PRESERVE      checkpoint tag (A-E) to force preserve mode
#   H3_CHECKPOINT_HOOK     optional command run after each checkpoint
#   H3_MAX_SECONDS         overall harness deadline (default 900)
#   H3_CMD_TIMEOUT         per-command timeout (default 10)
#   H3_CAPTURE_TIMEOUT     capture window (default 6)
#   H3_RECV_TIMEOUT        positive receive window (default 8)
#   H3_NEG_RECV_TIMEOUT    negative receive window (default 4)
#   H3_DRAIN_SECONDS       module reference drain wait (default 30)
#   H3_SETTLE_SECONDS      capture/receiver startup settle (default 2)
#   H3_REQUIRE_STORAGE     "1" to fail when storage statistics are unavailable
#   H3_MIN_MEM_KB          MemAvailable floor (default 98304 = 96 MB)
#   H3_MIN_ROOTFS_KB       rootfs free floor (default 102400 = 100 MB)
#   H3_MIN_TMP_KB          /tmp free floor (default 65536 = 64 MB)
#   H3_MAX_LOAD            one-minute load ceiling (default 6)
#
# shellcheck disable=SC2317  # functions used from traps and indirect paths
set -u

IP=${H3_IP:-/sbin/ip}
TOOLS=${H3_TOOLS:-/tmp/h3/bin}
LOGDIR=${H3_LOG_DIR:-/tmp/h3/logs}
MODULE=${H3_MODULE:-srv6_core}
DRILL_FAIL=${H3_DRILL_FAIL:-}
DRILL_PRESERVE=${H3_DRILL_PRESERVE:-}
HOOK=${H3_CHECKPOINT_HOOK:-}
MAX_SECONDS=${H3_MAX_SECONDS:-900}
CMD_TIMEOUT=${H3_CMD_TIMEOUT:-10}
CAP_TIMEOUT=${H3_CAPTURE_TIMEOUT:-6}
RECV_TIMEOUT=${H3_RECV_TIMEOUT:-8}
NEG_RECV_TIMEOUT=${H3_NEG_RECV_TIMEOUT:-4}
DRAIN_SECONDS=${H3_DRAIN_SECONDS:-30}
SETTLE=${H3_SETTLE_SECONDS:-2}
MIN_MEM_KB=${H3_MIN_MEM_KB:-98304}
MIN_ROOTFS_KB=${H3_MIN_ROOTFS_KB:-102400}
MIN_TMP_KB=${H3_MIN_TMP_KB:-65536}
MAX_LOAD=${H3_MAX_LOAD:-6}
REQUIRE_STORAGE=${H3_REQUIRE_STORAGE:-0}

SID_END=2001:db8:ffff::1
SID_ENDX=2001:db8:ffff::2
SID_DT6=2001:db8:ffff::10
SID_400=2001:db8:ffff::40
SID_401=2001:db8:ffff::41
SID_402=2001:db8:ffff::42
SERVICE=2001:db8:100::1
SRC_ADDR=2001:db8:10::1
MID_ADDR=2001:db8:10::2
MID_UP=2001:db8:11::1
TERM_ADDR=2001:db8:11::2
TERM_UP=2001:db8:13::1
DST_ADDR=2001:db8:13::2
ALT_SRC=2001:db8:10::3
MARKER_BASE="h3-$$"

PASS=0
FAIL=0
SKIP=0
CP_PASS=0
CP_FAIL=0
CP_TAG=""
CURRENT_CP=""
ABORT=0
ABORT_CP=""
PRESERVE=0
CLEANED=0
ROOT_PRE_CAPTURED=0
ROOT_NETNS=""
TIMEOUT_MODE=""
VETH_GRAMMAR=""
START_EPOCH=0
DMESG_BASE=0

ok() {
	echo "PASS: $*"
	PASS=$((PASS + 1))
	CP_PASS=$((CP_PASS + 1))
}

bad() {
	echo "FAIL: $*"
	FAIL=$((FAIL + 1))
	CP_FAIL=$((CP_FAIL + 1))
}

skip() {
	echo "SKIP: $*"
	SKIP=$((SKIP + 1))
}

note() {
	echo "H3: $*"
}

# ---------------------------------------------------------------------------
# Command execution and fail-closed namespace guards
# ---------------------------------------------------------------------------

if command -v timeout >/dev/null 2>&1; then
	if timeout -t 1 sh -c 'exit 0' >/dev/null 2>&1; then
		TIMEOUT_MODE=busybox_t
	elif timeout 1 sh -c 'exit 0' >/dev/null 2>&1; then
		TIMEOUT_MODE=coreutils
	fi
fi
if [ -z "$TIMEOUT_MODE" ] && busybox timeout -t 1 sh -c 'exit 0' >/dev/null 2>&1; then
	TIMEOUT_MODE=busybox_t
fi
CMP_MODE=""
if command -v cmp >/dev/null 2>&1; then
	CMP_MODE="cmp"
elif busybox cmp /dev/null /dev/null >/dev/null 2>&1; then
	CMP_MODE=busybox
fi

timeout_run() {
	if [ "$TIMEOUT_MODE" = coreutils ]; then
		timeout "$CMD_TIMEOUT" "$@"
	elif [ "$TIMEOUT_MODE" = busybox_t ]; then
		timeout -t "$CMD_TIMEOUT" "$@"
	else
		"$@"
	fi
}

fatal_isolation() {
	bad "ISOLATION: $*"
	ABORT=1
	ABORT_CP=${CURRENT_CP:-setup}
	PRESERVE=1
	exit 1
}

fatal_setup() {
	bad "SETUP: $*"
	ABORT=1
	ABORT_CP=${CURRENT_CP:-setup}
	PRESERVE=0
	exit 1
}

root_guard() {
	if [ -z "$ROOT_NETNS" ]; then
		ROOT_NETNS=$(readlink /proc/self/ns/net 2>/dev/null || true)
	fi
	now=$(readlink /proc/self/ns/net 2>/dev/null || true)
	if [ -z "$ROOT_NETNS" ] || [ "$now" != "$ROOT_NETNS" ]; then
		fatal_isolation "initial namespace changed: expected $ROOT_NETNS, got $now"
	fi
}

guard_iface() {
	case "$1" in
	h3src) echo h3s0 ;;
	h3mid) echo h3m0 ;;
	h3term) echo h3t0 ;;
	h3dst) echo h3d0 ;;
	*) return 1 ;;
	esac
}

ns_guard() {
	guard_ns=$1
	guard_dev=$(guard_iface "$guard_ns") ||
		fatal_isolation "unknown namespace $guard_ns"
	timeout_run "$IP" -n "$guard_ns" link show "$guard_dev" >/dev/null 2>&1 ||
		fatal_isolation "namespace guard failed: $guard_ns has no $guard_dev"
}

ipx() {
	root_guard
	timeout_run "$IP" "$@"
}

ipn() {
	ns=$1
	shift
	ns_guard "$ns"
	timeout_run "$IP" -n "$ns" "$@"
}

nsx() {
	ns=$1
	shift
	ns_guard "$ns"
	timeout_run "$IP" netns exec "$ns" "$@"
}

module_refs() {
	awk -v m="$MODULE" '$1 == m { print $3; exit }' /proc/modules 2>/dev/null
}

module_loaded() {
	awk -v m="$MODULE" '$1 == m { found = 1 } END { exit !found }' /proc/modules 2>/dev/null
}

check_deadline() {
	now=$(date +%s)
	elapsed=$((now - START_EPOCH))
	if [ "$elapsed" -gt "$MAX_SECONDS" ]; then
		bad "harness deadline exceeded (${elapsed}s > ${MAX_SECONDS}s)"
		ABORT=1
		ABORT_CP=${CURRENT_CP:-setup}
		return 1
	fi
	return 0
}

storage_free_kb() {
	path=$1
	val=$(df -k "$path" 2>/dev/null | awk 'NR == 2 { print $4; exit }')
	if [ -n "$val" ]; then
		echo "$val"
		return 0
	fi
	stat_out=$(stat -f -c '%f %S' "$path" 2>/dev/null)
	# shellcheck disable=SC2086  # split the two stat fields
	set -- $stat_out
	if [ "$#" -eq 2 ] && [ "$1" -gt 0 ] 2>/dev/null && [ "$2" -gt 0 ] 2>/dev/null; then
		echo $(( $1 * $2 / 1024 ))
		return 0
	fi
	return 1
}

check_resources() {
	mem=$(awk '/^MemAvailable:/ { print $2 }' /proc/meminfo)
	root=$(storage_free_kb / 2>/dev/null || true)
	tmp=$(storage_free_kb /tmp 2>/dev/null || true)
	# When /tmp is not a separate mount, its free space is the rootfs free
	# space; this is the Malta reference layout.
	[ -n "$tmp" ] || tmp=$root
	load=$(cut -d' ' -f1 /proc/loadavg)
	refs=$(module_refs)
	echo "H3_RESOURCE mem_kb=${mem:-?} tmp_kb=${tmp:-?} root_kb=${root:-?} load=${load:-?} refs=${refs:-absent}"
	if ! awk -v m="${mem:-0}" -v t="$MIN_MEM_KB" 'BEGIN { exit !(m >= t) }'; then
		bad "MemAvailable below ${MIN_MEM_KB} kB"
	fi
	if [ -z "$root" ]; then
		if [ "$REQUIRE_STORAGE" = "1" ]; then
			bad "storage statistics unavailable"
		else
			skip "storage statistics unavailable in this reference guest"
		fi
	else
		if ! awk -v m="$tmp" -v t="$MIN_TMP_KB" 'BEGIN { exit !(m >= t) }'; then
			bad "/tmp free below ${MIN_TMP_KB} kB"
		fi
		if ! awk -v m="$root" -v t="$MIN_ROOTFS_KB" 'BEGIN { exit !(m >= t) }'; then
			bad "rootfs free below ${MIN_ROOTFS_KB} kB"
		fi
	fi
	if ! awk -v l="${load:-99}" -v m="$MAX_LOAD" 'BEGIN { exit !(l < m) }'; then
		bad "load average ${load:-?} not below ${MAX_LOAD}"
	fi
}

check_kernel_log() {
	new=$(dmesg 2>/dev/null | tail -n "+$((DMESG_BASE + 1))")
	issues=$(printf '%s\n' "$new" | grep -E 'BUG:|Oops|WARNING:|general protection|refcount_t|possible circular locking|list_del corruption|use-after-free|KASAN' | grep -v 'RCU callback double-' || true)
	if [ -n "$issues" ]; then
		bad "unexpected kernel diagnostics"
		printf '%s\n' "$issues" | tail -20
		ABORT=1
		ABORT_CP=${CURRENT_CP:-setup}
		PRESERVE=1
	fi
}

check_module_state() {
	if ! module_loaded; then
		bad "candidate module $MODULE is not loaded"
		ABORT=1
		ABORT_CP=${CURRENT_CP:-setup}
		return 1
	fi
	refs=$(module_refs)
	echo "H3_MODULE_REFS module=$MODULE refs=${refs:-?}"
	return 0
}

run_hook() {
	[ -n "$HOOK" ] || return 0
	echo "H3_HOOK checkpoint=${CURRENT_CP:-none}"
	if H3_CHECKPOINT="$CURRENT_CP" sh -c "$HOOK" >>"$LOGDIR/hook-${CURRENT_CP:-none}.log" 2>&1; then
		ok "checkpoint hook"
	else
		bad "checkpoint hook failed at ${CURRENT_CP:-unknown}"
	fi
}

begin_cp() {
	CP_TAG=$1
	CURRENT_CP="H3-$1"
	CP_PASS=0
	CP_FAIL=0
	echo "=== $CURRENT_CP: $2 ==="
	check_deadline || return 1
	check_resources
	check_kernel_log
	check_module_state
	[ "$CP_FAIL" -eq 0 ] || return 1
	return 0
}

end_cp() {
	if [ "$DRILL_PRESERVE" = "$CP_TAG" ]; then
		bad "drill: forced preserve mode at $CURRENT_CP"
		echo "H3_DRILL_PRESERVE_TRIGGERED checkpoint=$CURRENT_CP"
		PRESERVE=1
		ABORT=1
		ABORT_CP=$CURRENT_CP
	elif [ "$DRILL_FAIL" = "$CP_TAG" ]; then
		bad "drill: injected failure at $CURRENT_CP"
	fi
	if [ "$CP_FAIL" -eq 0 ]; then
		run_hook
		if [ "$CP_FAIL" -eq 0 ]; then
			echo "H3_${CP_TAG}_RESULT PASS pass=$CP_PASS fail=0"
			return 0
		fi
	fi
	echo "H3_${CP_TAG}_RESULT FAIL pass=$CP_PASS fail=$CP_FAIL"
	ABORT=1
	ABORT_CP=$CURRENT_CP
	return 1
}

# ---------------------------------------------------------------------------
# Capture and traffic helpers
# ---------------------------------------------------------------------------

timeout_prefix() {
	if [ "$TIMEOUT_MODE" = coreutils ]; then
		echo "timeout $CMD_TIMEOUT"
	elif [ "$TIMEOUT_MODE" = busybox_t ]; then
		echo "timeout -t $CMD_TIMEOUT"
	fi
}

start_cap() {
	name=$1
	ns=$2
	iface=$3
	marker=$4
	t=${5:-$CAP_TIMEOUT}
	count=${6:-1}
	check_deadline || exit 1
	ns_guard "$ns" || return 1
	# Build the complete command in the parent.  Every value is a controlled
	# namespace, interface, documentation address, marker or path; the child
	# shell receives a fixed string and cannot observe later variable changes.
	prefix=$(timeout_prefix)
	sh -c "exec $prefix '$IP' netns exec '$ns' '$TOOLS/srv6sniff' \
		-i '$iface' -m '$marker' -t '$t' -c '$count' >'$LOGDIR/$name.cap' 2>&1" &
	echo $! >"$LOGDIR/$name.pid"
}

wait_cap() {
	name=$1
	[ -f "$LOGDIR/$name.pid" ] || return 0
	pid=$(cat "$LOGDIR/$name.pid")
	wait "$pid" 2>/dev/null || true
	rm -f "$LOGDIR/$name.pid"
}

cap_has() {
	grep -q "$2" "$LOGDIR/$1.cap" 2>/dev/null
}

expect_cap() {
	name=$1
	pattern=$2
	desc=$3
	if cap_has "$name" "$pattern"; then
		ok "$desc"
	else
		bad "$desc (capture $name lacks: $pattern)"
		echo "--- $name ---"
		tail -20 "$LOGDIR/$name.cap" 2>/dev/null
	fi
}

expect_no_cap() {
	name=$1
	pattern=$2
	desc=$3
	if cap_has "$name" "$pattern"; then
		bad "$desc (capture $name unexpectedly has: $pattern)"
		echo "--- $name ---"
		tail -20 "$LOGDIR/$name.cap" 2>/dev/null
	else
		ok "$desc"
	fi
}

start_udp_recv() {
	name=$1
	port=$2
	timeout=$3
	check_deadline || exit 1
	ns_guard h3dst || return 1
	prefix=$(timeout_prefix)
	sh -c "exec $prefix '$IP' netns exec h3dst '$TOOLS/udp6' recv '$port' '$timeout' \
		>'$LOGDIR/$name.recv' 2>&1" &
	echo $! >"$LOGDIR/$name.recv.pid"
}

start_tcp_server() {
	name=$1
	port=$2
	timeout=$3
	check_deadline || exit 1
	ns_guard h3dst || return 1
	prefix=$(timeout_prefix)
	sh -c "exec $prefix '$IP' netns exec h3dst '$TOOLS/tcp6' server '$port' '$timeout' \
		>'$name' 2>&1" &
	echo $! >"$name.pid"
}

wait_tcp_server() {
	name=$1
	[ -f "$name.pid" ] || return 0
	pid=$(cat "$name.pid")
	wait "$pid" 2>/dev/null || true
	rm -f "$name.pid"
}

wait_udp_recv() {
	name=$1
	[ -f "$LOGDIR/$name.recv.pid" ] || return 0
	pid=$(cat "$LOGDIR/$name.recv.pid")
	wait "$pid" 2>/dev/null || true
	rm -f "$LOGDIR/$name.recv.pid"
}

send_udp_plain() {
	name=$1
	port=$2
	marker=$3
	nsx h3src "$TOOLS/udp6" send "$SERVICE" "$port" "$marker" >"$LOGDIR/$name.send" 2>&1
}

send_udp_size() {
	name=$1
	port=$2
	marker=$3
	bytes=$4
	nsx h3src "$TOOLS/udp6" send "$SERVICE" "$port" "$marker" "$bytes" >"$LOGDIR/$name.send" 2>&1
}

send_udp_src() {
	name=$1
	port=$2
	marker=$3
	source=$4
	nsx h3src sh -c "UDP6_SRC='$source' exec '$TOOLS/udp6' send '$SERVICE' '$port' '$marker'" >"$LOGDIR/$name.send" 2>&1
}

send_udp_pmtud() {
	name=$1
	port=$2
	marker=$3
	bytes=$4
	nsx h3src sh -c "UDP6_MTU=1400 UDP6_DF=1 exec '$TOOLS/udp6' send '$SERVICE' '$port' '$marker' '$bytes'" >"$LOGDIR/$name.send" 2>&1
}

expect_delivery() {
	name=$1
	want=$2
	if [ "$want" = yes ]; then
		if grep -q '^RECEIVED' "$LOGDIR/$name.recv" 2>/dev/null; then
			ok "$name: delivery yes as expected"
		else
			bad "$name: delivery no, expected yes"
			echo "--- $name recv ---"
			cat "$LOGDIR/$name.recv" 2>/dev/null
			echo "--- $name send ---"
			cat "$LOGDIR/$name.send" 2>/dev/null
		fi
	else
		if grep -q '^TIMEOUT' "$LOGDIR/$name.recv" 2>/dev/null; then
			ok "$name: delivery no as expected"
		else
			bad "$name: receiver did not report TIMEOUT (wrong negative result)"
			echo "--- $name recv ---"
			cat "$LOGDIR/$name.recv" 2>/dev/null
		fi
	fi
}

expect_sender_ok() {
	name=$1
	if grep -q '^SENT ' "$LOGDIR/$name.send" 2>/dev/null; then
		ok "$name: sender transmitted"
	else
		bad "$name: sender failed"
		cat "$LOGDIR/$name.send" 2>/dev/null
	fi
}

# ---------------------------------------------------------------------------
# Topology, routes and SID helpers
# ---------------------------------------------------------------------------

veth_try() {
	grammar=$1
	a=$2
	b=$3
	case "$grammar" in
	primary)
		ipx link add "$a" type veth peer name "$b"
		rc=$?
		if [ "$rc" -ne 0 ]; then
			ipx link del "$a" 2>/dev/null || true
		fi
		return "$rc"
		;;
	named)
		ipx link add name "$a" type veth peer name "$b"
		rc=$?
		if [ "$rc" -ne 0 ]; then
			ipx link del "$a" 2>/dev/null || true
		fi
		return "$rc"
		;;
	peeronly)
		ipx link add "$a" type veth peer "$b"
		rc=$?
		if [ "$rc" -ne 0 ]; then
			ipx link del "$a" 2>/dev/null || true
		fi
		return "$rc"
		;;
	auto)
		# Only the kernel-auto-named veth0/veth1 pair is removed here;
		# a pre-existing production veth0/veth1 must never be deleted.
		ipx link add type veth || return 1
		if ! ipx link set veth0 name "$a"; then
			ipx link del veth0 2>/dev/null || true
			ipx link del veth1 2>/dev/null || true
			return 1
		fi
		if ! ipx link set veth1 name "$b"; then
			ipx link del "$a" 2>/dev/null || true
			ipx link del veth1 2>/dev/null || true
			return 1
		fi
		return 0
		;;
	*) return 1 ;;
	esac
}

make_veth_pair() {
	a=$1
	b=$2
	if [ -n "$VETH_GRAMMAR" ]; then
		veth_try "$VETH_GRAMMAR" "$a" "$b"
		return $?
	fi
	for grammar in primary named peeronly auto; do
		if veth_try "$grammar" "$a" "$b"; then
			VETH_GRAMMAR=$grammar
			echo "H3_VETH_GRAMMAR=$grammar"
			return 0
		fi
	done
	return 1
}

enable_forwarding() {
	ns=$1
	nsx "$ns" sh -c 'echo 1 > /proc/sys/net/ipv6/conf/all/forwarding; echo 1 > /proc/sys/net/ipv6/conf/default/forwarding' ||
		return 1
}

enable_seg6() {
	ns=$1
	# shellcheck disable=SC2016  # the loop is intentionally evaluated in the namespace
	nsx "$ns" sh -c 'for f in /proc/sys/net/ipv6/conf/*/seg6_enabled; do [ -e "$f" ] && echo 1 > "$f" 2>/dev/null; done' ||
		return 1
}

setup_topology() {
	for ns in h3src h3mid h3term h3dst; do
		ipx netns add "$ns" || return 1
	done

	make_veth_pair h3s0 h3m0 || return 1
	ipx link set h3s0 netns h3src || return 1
	ipx link set h3m0 netns h3mid || return 1
	make_veth_pair h3m1 h3t0 || return 1
	ipx link set h3m1 netns h3mid || return 1
	ipx link set h3t0 netns h3term || return 1
	make_veth_pair h3t1 h3d0 || return 1
	ipx link set h3t1 netns h3term || return 1
	ipx link set h3d0 netns h3dst || return 1
	ipn h3term link add h3a0 type veth peer name h3a1 || return 1
	ipn h3term link set h3a0 up || return 1
	ipn h3term link set h3a1 up || return 1

	ipn h3src -6 addr add "$SRC_ADDR/64" dev h3s0 || return 1
	ipn h3mid -6 addr add "$MID_ADDR/64" dev h3m0 || return 1
	ipn h3mid -6 addr add "$MID_UP/64" dev h3m1 || return 1
	ipn h3term -6 addr add "$TERM_ADDR/64" dev h3t0 || return 1
	ipn h3term -6 addr add "$TERM_UP/64" dev h3t1 || return 1
	ipn h3dst -6 addr add "$DST_ADDR/64" dev h3d0 || return 1
	ipn h3dst -6 addr add "$SERVICE/64" dev h3d0 || return 1

	for spec in "h3src h3s0" "h3mid h3m0" "h3mid h3m1" "h3term h3t0" "h3term h3t1" "h3dst h3d0"; do
		# shellcheck disable=SC2086  # split the two-field spec
		set -- $spec
		ipn "$1" link set "$2" up || return 1
	done
	for ns in h3src h3mid h3term h3dst; do
		ipn "$ns" link set lo up || return 1
	done
	enable_forwarding h3mid || return 1
	enable_forwarding h3term || return 1
	enable_seg6 h3src || return 1
	enable_seg6 h3mid || return 1
	enable_seg6 h3term || return 1
	ipn h3src sr tunsrc set "$SRC_ADDR" || return 1
	sleep 2
	return 0
}

setup_common_routes() {
	# Return path for TCP and ICMPv6 errors.
	ipn h3dst -6 route add 2001:db8:10::/64 via "$TERM_UP" || return 1
	ipn h3term -6 route add 2001:db8:10::/64 via "$MID_UP" || return 1
	ipn h3mid -6 route add 2001:db8:10::/64 via "$SRC_ADDR" || return 1

	# Ordinary service path used by H3-A and as the main-table decoy.
	ipn h3src -6 route add 2001:db8:100::/64 via "$MID_ADDR" || return 1
	ipn h3mid -6 route add 2001:db8:100::/64 via "$TERM_ADDR" || return 1
	ipn h3term -6 route add 2001:db8:100::/64 via "$DST_ADDR" || return 1

	# First-hop routes to every SID.
	for sid in "$SID_END" "$SID_ENDX" "$SID_DT6" "$SID_400" "$SID_401" "$SID_402"; do
		ipn h3src -6 route add "$sid/128" via "$MID_ADDR" || return 1
	done
	for sid in "$SID_DT6" "$SID_400" "$SID_401" "$SID_402"; do
		ipn h3mid -6 route add "$sid/128" via "$TERM_ADDR" || return 1
	done
	return 0
}

set_encap() {
	segs=$1
	ipn h3src -6 route replace "$SERVICE/128" encap seg6 mode encap segs "$segs" dev h3s0
}

verify_selected() {
	name=$1
	first=$2
	last=$3
	line=$(ipn h3src -6 route show "$SERVICE/128" 2>&1 | tr '\n' ' ')
	echo "  route: $line"
	case "$line" in
	*"$first"*) ok "$name: first SID selected" ;;
	*) bad "$name: first SID $first not selected" ;;
	esac
	case "$line" in
	*"$last"*) ok "$name: terminal SID selected" ;;
	*) bad "$name: terminal SID $last not selected" ;;
	esac
}

install_term_sid() {
	sid=$1
	table=$2
	ipn h3term -6 route add "$sid/128" encap seg6local action End.DT6 table "$table" dev h3a0
}

expect_sid_route() {
	sid=$1
	table=$2
	line=$(ipn h3term -6 route show "$sid/128" 2>&1)
	echo "  sid route: $line"
	case "$line" in
	unreachable*)
		bad "SID $sid was promoted to unreachable"
		;;
	"")
		bad "SID $sid route is absent"
		;;
	*)
		case "$line" in
		*"End.DT6 table $table"*) ok "SID $sid route is unicast End.DT6 table $table" ;;
		*) bad "SID $sid route has unexpected form" ;;
		esac
		;;
	esac
}

install_mid_end() {
	ipn h3mid -6 route add "$SID_END/128" encap seg6local action End dev h3m1 &&
		ipn h3mid -6 route add "$SID_ENDX/128" encap seg6local action End.X nh6 "$TERM_ADDR" dev h3m1
}

remove_mid_sid_dt6() {
	ipn h3mid -6 route del "$SID_DT6/128"
}

restore_mid_sid_dt6() {
	ipn h3mid -6 route add "$SID_DT6/128" via "$TERM_ADDR"
}

expect_mid_sid_dt6_present() {
	if ipn h3mid -6 route show "$SID_DT6/128" 2>/dev/null | grep -q "$SID_DT6"; then
		ok "h3mid exact route to $SID_DT6 present"
	else
		bad "h3mid exact route to $SID_DT6 missing"
	fi
}

expect_mid_sid_dt6_absent() {
	if ipn h3mid -6 route show "$SID_DT6/128" 2>/dev/null | grep -q "$SID_DT6"; then
		bad "h3mid exact route to $SID_DT6 still present"
	else
		ok "h3mid exact route to $SID_DT6 absent"
	fi
	lookup=$(ipn h3mid -6 route get "$SID_DT6" 2>&1 || true)
	echo "  lookup: $lookup"
	if printf '%s\n' "$lookup" | grep -qE 'unreachable|No route|Network is unreachable'; then
		ok "h3mid has no covering route to $SID_DT6"
	else
		bad "h3mid has a covering route to $SID_DT6"
	fi
}

# ---------------------------------------------------------------------------
# Checkpoints
# ---------------------------------------------------------------------------

checkpoint_A() {
	begin_cp A "baseline namespace forwarding" || { end_cp; return 1; }
	if ! setup_topology; then
		bad "topology setup"
		end_cp
		return 1
	fi
	if ! setup_common_routes; then
		bad "ordinary route setup"
		end_cp
		return 1
	fi

	# Ordinary forwarding and neighbor discovery.
	if nsx h3src ping6 -c 2 -W 2 "$MID_ADDR" >"$LOGDIR/a-ping-mid.log" 2>&1; then
		ok "src to mid IPv6 reachability"
	else
		bad "src to mid IPv6 reachability"
	fi
	if nsx h3mid ping6 -c 2 -W 2 "$TERM_ADDR" >"$LOGDIR/a-ping-term.log" 2>&1; then
		ok "mid to term IPv6 reachability"
	else
		bad "mid to term IPv6 reachability"
	fi
	if nsx h3term ping6 -c 2 -W 2 "$DST_ADDR" >"$LOGDIR/a-ping-dst.log" 2>&1; then
		ok "term to dst IPv6 reachability"
	else
		bad "term to dst IPv6 reachability"
	fi
	if nsx h3src ping6 -c 2 -W 3 "$SERVICE" >"$LOGDIR/a-ping-service.log" 2>&1; then
		ok "ordinary source-to-service forwarding"
	else
		bad "ordinary source-to-service forwarding"
		cat "$LOGDIR/a-ping-service.log" 2>/dev/null
	fi
	if ipn h3src -6 neigh show 2>/dev/null | grep -q "$MID_ADDR"; then
		ok "src neighbor discovery entry present"
	else
		bad "src neighbor discovery entry absent"
	fi

	# Initial-namespace isolation.
	if ipx link show 2>/dev/null | grep -qE 'h3(s0|m0|m1|t0|t1|d0|a0|a1)'; then
		bad "experimental interface leaked into the initial namespace"
	else
		ok "no experimental interface in the initial namespace"
	fi
	if ipx -6 route show table all 2>/dev/null | grep -qE '2001:db8:(10|11|13|100|ffff)'; then
		bad "experimental prefix leaked into the initial namespace"
	else
		ok "no experimental prefix in the initial namespace"
	fi
	if ipn h3src sr tunsrc show 2>/dev/null | grep -q "$SRC_ADDR"; then
		ok "tunnel source set inside h3src"
	else
		bad "tunnel source not set inside h3src"
	fi

	end_cp
}

checkpoint_B() {
	begin_cp B "single-segment forwarding" || { end_cp; return 1; }
	if ! install_term_sid "$SID_DT6" 100; then
		bad "End.DT6 SID install"
		end_cp
		return 1
	fi
	expect_sid_route "$SID_DT6" 100
	if ipn h3term -6 route add "$SERVICE/128" dev h3t1 table 100; then
		ok "table 100 service route installed"
	else
		bad "table 100 service route install"
	fi
	if ! set_encap "$SID_DT6"; then
		bad "single-segment encap route"
		end_cp
		return 1
	fi
	verify_selected B "$SID_DT6" "$SID_DT6"

	marker="$MARKER_BASE-b-udp"
	start_cap b-src h3src h3s0 "$marker"
	start_cap b-mid h3mid h3m0 "$marker"
	start_cap b-term0 h3term h3t0 "$marker"
	start_cap b-term1 h3term h3t1 "$marker"
	start_cap b-dst h3dst h3d0 "$marker"
	start_udp_recv b 5301 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain b 5301 "$marker"
	wait_udp_recv b
	for cap in b-src b-mid b-term0 b-term1 b-dst; do wait_cap "$cap"; done

	expect_sender_ok b
	expect_delivery b yes
	expect_cap b-src "SRH" "ingress packet has an SRH"
	expect_cap b-src "dst=$SID_DT6" "ingress outer DA is the terminal SID"
	expect_cap b-src "sl=0" "ingress single-segment SL is 0"
	expect_cap b-src "INNER_IPV6 src=$SRC_ADDR dst=$SERVICE" "ingress SRH preserves the inner addresses"
	expect_cap b-src "INNER_UDP .*dport=5301" "ingress SRH carries the service UDP flow"
	expect_cap b-mid "SRH" "ingress packet has an SRH"
	expect_cap b-mid "dst=$SID_DT6" "outer DA is the terminal SID"
	expect_cap b-mid "sl=0" "single-segment SL is 0"
	expect_cap b-mid "INNER_IPV6 src=$SRC_ADDR dst=$SERVICE" "inner source and destination preserved"
	expect_cap b-term0 "SRH" "terminal packet has an SRH"
	expect_cap b-term0 "dst=$SID_DT6" "terminal outer DA is the SID"
	expect_cap b-term1 "OUTER_IPV6 src=$SRC_ADDR dst=$SERVICE" "decapsulated inner DA restored"
	expect_no_cap b-term1 "SRH" "decapsulated packet has no SRH"
	expect_cap b-term1 "INNER_UDP .*dport=5301" "decapsulated packet is UDP to the service port"
	expect_cap b-dst "OUTER_IPV6 src=$SRC_ADDR dst=$SERVICE" "delivered packet keeps the inner addresses"
	expect_cap b-dst "INNER_UDP .*dport=5301" "delivered packet is the service UDP flow"
	end_cp
}

checkpoint_C() {
	begin_cp C "multi-segment forwarding" || { end_cp; return 1; }
	if ! install_mid_end; then
		bad "End/End.X SID install"
		end_cp
		return 1
	fi
	if ! set_encap "$SID_END,$SID_DT6"; then
		bad "End multi-segment encap route"
		end_cp
		return 1
	fi
	verify_selected C-end "$SID_END" "$SID_DT6"

	marker="$MARKER_BASE-c-end"
	start_cap c-end-src h3src h3s0 "$marker"
	start_cap c-end-mid0 h3mid h3m0 "$marker"
	start_cap c-end-mid1 h3mid h3m1 "$marker"
	start_cap c-end-term0 h3term h3t0 "$marker"
	start_cap c-end-term1 h3term h3t1 "$marker"
	start_cap c-end-dst h3dst h3d0 "$marker"
	start_udp_recv c-end 5302 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain c-end 5302 "$marker"
	wait_udp_recv c-end
	for cap in c-end-src c-end-mid0 c-end-mid1 c-end-term0 c-end-term1 c-end-dst; do
		wait_cap "$cap"
	done

	expect_sender_ok c-end
	expect_delivery c-end yes
	expect_cap c-end-mid0 "SRH" "End: ingress packet has an SRH"
	expect_cap c-end-mid0 "dst=$SID_END" "End: outer DA is the first SID"
	expect_cap c-end-mid0 "sl=1" "End: ingress SL is 1"
	expect_cap c-end-mid0 "seg=$SID_END" "End: SRH contains the first SID"
	expect_cap c-end-mid0 "seg=$SID_DT6" "End: SRH contains the terminal SID"
	expect_cap c-end-mid0 "INNER_IPV6 src=$SRC_ADDR dst=$SERVICE" "End: inner addresses preserved"
	expect_cap c-end-mid1 "dst=$SID_DT6" "End: DA advances to the terminal SID"
	expect_cap c-end-mid1 "sl=0" "End: transit SL is 0"
	expect_cap c-end-term0 "dst=$SID_DT6" "End: terminal receives the terminal SID"
	expect_cap c-end-term0 "sl=0" "End: terminal SL is 0"
	expect_cap c-end-term1 "OUTER_IPV6 src=$SRC_ADDR dst=$SERVICE" "End: decapsulated inner DA restored"
	expect_no_cap c-end-term1 "SRH" "End: decapsulated packet has no SRH"
	expect_cap c-end-dst "INNER_UDP .*dport=5302" "End: UDP delivered to the service"

	# End.X must be distinguishable: remove the exact route and prove no
	# covering route exists before using the explicit nh6 path.
	if ! remove_mid_sid_dt6; then
		bad "End.X: remove exact h3mid route"
	else
		ok "End.X: exact h3mid route removed"
	fi
	expect_mid_sid_dt6_absent
	if ! set_encap "$SID_ENDX,$SID_DT6"; then
		bad "End.X multi-segment encap route"
		end_cp
		return 1
	fi
	verify_selected C-endx "$SID_ENDX" "$SID_DT6"

	marker="$MARKER_BASE-c-endx"
	start_cap c-endx-mid0 h3mid h3m0 "$marker"
	start_cap c-endx-mid1 h3mid h3m1 "$marker"
	start_cap c-endx-term1 h3term h3t1 "$marker"
	start_cap c-endx-dst h3dst h3d0 "$marker"
	start_udp_recv c-endx 5303 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain c-endx 5303 "$marker"
	wait_udp_recv c-endx
	for cap in c-endx-mid0 c-endx-mid1 c-endx-term1 c-endx-dst; do wait_cap "$cap"; done

	expect_sender_ok c-endx
	expect_delivery c-endx yes
	expect_cap c-endx-mid0 "dst=$SID_ENDX" "End.X: outer DA is the End.X SID"
	expect_cap c-endx-mid0 "sl=1" "End.X: ingress SL is 1"
	expect_cap c-endx-mid1 "dst=$SID_DT6" "End.X: DA advances to the terminal SID"
	expect_cap c-endx-mid1 "sl=0" "End.X: transit SL is 0"
	expect_cap c-endx-term1 "OUTER_IPV6 src=$SRC_ADDR dst=$SERVICE" "End.X: decapsulated inner DA restored"
	expect_no_cap c-endx-term1 "SRH" "End.X: decapsulated packet has no SRH"
	expect_cap c-endx-dst "INNER_UDP .*dport=5303" "End.X: UDP delivered to the service"

	if restore_mid_sid_dt6; then
		ok "End.X: exact h3mid route restored"
	else
		bad "End.X: exact h3mid route restore"
	fi
	expect_mid_sid_dt6_present

	# TCP through the multi-segment End path proves bidirectional delivery.
	if ! set_encap "$SID_END,$SID_DT6"; then
		bad "TCP multi-segment encap route"
		end_cp
		return 1
	fi
	marker="$MARKER_BASE-c-tcp"
	start_cap c-tcp-mid0 h3mid h3m0 "$marker"
	start_cap c-tcp-term1 h3term h3t1 "$marker"
	start_tcp_server "$LOGDIR/c-tcp.server" 5304 6
	sleep "$SETTLE"
	nsx h3src "$TOOLS/tcp6" client "$SERVICE" 5304 "$marker" >"$LOGDIR/c-tcp.client" 2>&1
	tcp_rc=$?
	wait_tcp_server "$LOGDIR/c-tcp.server"
	wait_cap c-tcp-mid0
	wait_cap c-tcp-term1
	if [ "$tcp_rc" -eq 0 ] && grep -q 'TCP_REPLY OK' "$LOGDIR/c-tcp.client" 2>/dev/null &&
		grep -q '^RECEIVED' "$LOGDIR/c-tcp.server" 2>/dev/null; then
		ok "multi-segment TCP bidirectional delivery"
	else
		bad "multi-segment TCP bidirectional delivery"
		cat "$LOGDIR/c-tcp.client" "$LOGDIR/c-tcp.server" 2>/dev/null
	fi
	expect_cap c-tcp-mid0 "dst=$SID_END" "TCP: outer DA is the first SID"
	expect_cap c-tcp-mid0 "sl=1" "TCP: ingress SL is 1"
	expect_cap c-tcp-term1 "INNER_TCP .*dport=5304" "TCP: decapsulated TCP flow"
	end_cp
}

checkpoint_D() {
	begin_cp D "service isolation and recovery" || { end_cp; return 1; }
	if ! install_term_sid "$SID_400" 400; then
		bad "SID 400 install"
		end_cp
		return 1
	fi
	if ! install_term_sid "$SID_401" 401; then
		bad "SID 401 install"
		end_cp
		return 1
	fi
	if ! install_term_sid "$SID_402" 402; then
		bad "SID 402 install"
		end_cp
		return 1
	fi
	ipn h3term -6 route add "$SERVICE/128" dev h3t1 table 401 || bad "table 401 service route"
	ipn h3term -6 route add unreachable 2001:db8:100::/64 table 401 || bad "table 401 covering unreachable"
	ipn h3term -6 route add unreachable "$SERVICE/128" table 402 || bad "table 402 unreachable route"
	ipn h3term -6 route add unreachable 2001:db8:100::/64 table 402 || bad "table 402 covering unreachable"

	if ipn h3term -6 route show table 400 2>/dev/null | grep -q "$SERVICE"; then
		bad "table 400 is not empty"
	else
		ok "table 400 is empty"
	fi
	if ipn h3term -6 route show 2001:db8:100::/64 2>/dev/null | grep -q "via $DST_ADDR"; then
		ok "main-table service decoy present"
	else
		bad "main-table service decoy absent"
	fi

	# Empty table: the packet must reach SID 400 and stop. The main-table
	# decoy would deliver if End.DT6 fell back to the main table.
	if ! set_encap "$SID_END,$SID_400"; then
		bad "empty-table encap route"
		end_cp
		return 1
	fi
	verify_selected D-empty "$SID_END" "$SID_400"
	marker="$MARKER_BASE-d-empty"
	start_cap d-empty-mid0 h3mid h3m0 "$marker"
	start_cap d-empty-mid1 h3mid h3m1 "$marker"
	start_cap d-empty-term1 h3term h3t1 "$marker"
	start_udp_recv d-empty 5305 "$NEG_RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain d-empty 5305 "$marker"
	wait_udp_recv d-empty
	for cap in d-empty-mid0 d-empty-mid1 d-empty-term1; do wait_cap "$cap"; done
	expect_sender_ok d-empty
	expect_delivery d-empty no
	expect_cap d-empty-mid0 "dst=$SID_END" "empty table: first SID reached"
	expect_cap d-empty-mid1 "dst=$SID_400" "empty table: terminal SID reached"
	expect_cap d-empty-mid1 "sl=0" "empty table: terminal SL is 0"
	if grep -q 'INNER_UDP .*dport=5305' "$LOGDIR/d-empty-term1.cap" 2>/dev/null; then
		bad "empty table: service UDP packet appeared on the egress"
		tail -20 "$LOGDIR/d-empty-term1.cap"
	elif grep -qE 'SNIFF_RESULT|Terminated' "$LOGDIR/d-empty-term1.cap" 2>/dev/null; then
		ok "empty table: no service UDP packet on the egress"
		if grep -q 'ICMPV6 type=1' "$LOGDIR/d-empty-term1.cap" 2>/dev/null; then
			note "empty table: expected ICMPv6 unreachable observed on the egress capture"
		fi
	else
		bad "empty table: service egress capture did not complete"
		tail -20 "$LOGDIR/d-empty-term1.cap" 2>/dev/null
	fi

	# Positive table 401.
	if ! set_encap "$SID_END,$SID_401"; then
		bad "table 401 encap route"
		end_cp
		return 1
	fi
	verify_selected D-401 "$SID_END" "$SID_401"
	marker="$MARKER_BASE-d-401"
	start_cap d-401-mid1 h3mid h3m1 "$marker"
	start_cap d-401-term1 h3term h3t1 "$marker"
	start_udp_recv d-401 5306 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain d-401 5306 "$marker"
	wait_udp_recv d-401
	for cap in d-401-mid1 d-401-term1; do wait_cap "$cap"; done
	expect_sender_ok d-401
	expect_delivery d-401 yes
	expect_cap d-401-mid1 "dst=$SID_401" "table 401: terminal SID selected"
	expect_cap d-401-term1 "OUTER_IPV6 src=$SRC_ADDR dst=$SERVICE" "table 401: decapsulated service packet"
	expect_no_cap d-401-term1 "SRH" "table 401: decapsulated packet has no SRH"

	# Negative table 402.
	if ! set_encap "$SID_END,$SID_402"; then
		bad "table 402 encap route"
		end_cp
		return 1
	fi
	verify_selected D-402 "$SID_END" "$SID_402"
	marker="$MARKER_BASE-d-402"
	start_cap d-402-mid1 h3mid h3m1 "$marker"
	start_udp_recv d-402 5307 "$NEG_RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain d-402 5307 "$marker"
	wait_udp_recv d-402
	wait_cap d-402-mid1
	expect_sender_ok d-402
	expect_delivery d-402 no
	expect_cap d-402-mid1 "dst=$SID_402" "table 402: terminal SID selected"

	# Route withdrawal and recovery. Reset the outer route first; this is the
	# corrected SR-III-C G6 ordering.
	if ! set_encap "$SID_END,$SID_401"; then
		bad "withdrawal encap route"
		end_cp
		return 1
	fi
	verify_selected D-withdraw "$SID_END" "$SID_401"
	if ipn h3term -6 route del "$SERVICE/128" table 401; then
		ok "table 401 service route withdrawn"
	else
		bad "table 401 service route withdrawal"
	fi
	if ipn h3term -6 route show table 401 2>/dev/null | grep -q "$SERVICE"; then
		bad "table 401 still has the service route after withdrawal"
	else
		ok "table 401 service route is absent after withdrawal"
	fi
	start_udp_recv d-withdraw 5308 "$NEG_RECV_TIMEOUT"
	sleep "$SETTLE"
	marker="$MARKER_BASE-d-withdraw"
	send_udp_plain d-withdraw 5308 "$marker"
	wait_udp_recv d-withdraw
	expect_sender_ok d-withdraw
	expect_delivery d-withdraw no
	if ipn h3term -6 route add "$SERVICE/128" dev h3t1 table 401; then
		ok "table 401 service route reinstalled"
	else
		bad "table 401 service route reinstall"
	fi
	start_udp_recv d-readd 5309 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	marker="$MARKER_BASE-d-readd"
	send_udp_plain d-readd 5309 "$marker"
	wait_udp_recv d-readd
	expect_sender_ok d-readd
	expect_delivery d-readd yes

	# Source-dependent routing inside table 401. Pin both sources.
	if ipn h3src -6 addr add "$ALT_SRC/64" dev h3s0 nodad 2>/dev/null; then
		ok "alternate source address added"
	else
		if ipn h3src -6 addr add "$ALT_SRC/64" dev h3s0; then
			ok "alternate source address added"
		else
			bad "alternate source address add"
		fi
	fi
	ipn h3term -6 route replace unreachable "$SERVICE/128" table 401 || bad "table 401 unreachable replace"
	ipn h3term -6 route add "$SERVICE/128" from "$ALT_SRC" dev h3t1 table 401 || bad "table 401 source route"
	sleep 1
	if ! set_encap "$SID_END,$SID_401"; then
		bad "source-dependent encap route"
		end_cp
		return 1
	fi
	verify_selected D-src3 "$SID_END" "$SID_401"

	marker="$MARKER_BASE-d-src3"
	start_cap d-src3-src h3src h3s0 "$marker"
	start_cap d-src3-mid h3mid h3m0 "$marker"
	start_udp_recv d-src3 5310 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_src d-src3 5310 "$marker" "$ALT_SRC"
	wait_udp_recv d-src3
	wait_cap d-src3-src
	wait_cap d-src3-mid
	expect_sender_ok d-src3
	expect_delivery d-src3 yes
	expect_cap d-src3-src "INNER_IPV6 src=$ALT_SRC" "source-dependent: ::3 preserved in the ingress SRH"
	expect_cap d-src3-mid "INNER_IPV6 src=$ALT_SRC" "source-dependent: ::3 preserved through encap"

	marker="$MARKER_BASE-d-src1"
	start_cap d-src1-src h3src h3s0 "$marker"
	start_cap d-src1-mid h3mid h3m0 "$marker"
	start_udp_recv d-src1 5311 "$NEG_RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_src d-src1 5311 "$marker" "$SRC_ADDR"
	wait_udp_recv d-src1
	wait_cap d-src1-src
	wait_cap d-src1-mid
	expect_sender_ok d-src1
	expect_delivery d-src1 no
	expect_cap d-src1-src "INNER_IPV6 src=$SRC_ADDR" "source-dependent: ::1 preserved in the ingress SRH"
	expect_cap d-src1-mid "INNER_IPV6 src=$SRC_ADDR" "source-dependent: ::1 preserved through encap"

	ipn h3term -6 route del "$SERVICE/128" from "$ALT_SRC" table 401 2>/dev/null || true
	ipn h3term -6 route replace "$SERVICE/128" dev h3t1 table 401 || bad "table 401 restore"
	ipn h3src -6 addr del "$ALT_SRC/64" dev h3s0 2>/dev/null || true
	end_cp
}

checkpoint_E() {
	begin_cp E "MTU and error handling" || { end_cp; return 1; }
	expect_mid_sid_dt6_present
	if ! set_encap "$SID_DT6"; then
		bad "overhead encap route"
		end_cp
		return 1
	fi
	verify_selected E-overhead "$SID_DT6" "$SID_DT6"

	# Encapsulation overhead: 1300-byte payload, one-segment SRH (24 bytes),
	# inner IPv6 payload 1308 bytes; outer payload_len = 24 + 40 + 1308 = 1372.
	marker="$MARKER_BASE-e-overhead"
	start_cap e-overhead-mid h3mid h3m0 "$marker"
	start_udp_recv e-overhead 5312 "$RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_size e-overhead 5312 "$marker" 1300
	wait_udp_recv e-overhead
	wait_cap e-overhead-mid
	expect_sender_ok e-overhead
	expect_delivery e-overhead yes
	expect_cap e-overhead-mid "SRH" "overhead: SRH present"
	expect_cap e-overhead-mid "plen=1372" "overhead: one-segment outer payload length is 1372"

	# IPv6 Packet Too Big: the inner 1348-byte packet exceeds a 1280-byte
	# service link and must produce an ICMPv6 PTB, not delivery.
	if ipn h3term link set h3t1 mtu 1280; then
		ok "service link MTU set to 1280"
	else
		bad "service link MTU set to 1280"
	fi
	marker="$MARKER_BASE-e-ptb"
	start_cap e-ptb-src h3src h3s0 "$marker" "$CAP_TIMEOUT" 2
	start_udp_recv e-ptb 5313 "$NEG_RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_pmtud e-ptb 5313 "$marker" 1300
	wait_udp_recv e-ptb
	wait_cap e-ptb-src
	expect_sender_ok e-ptb
	expect_delivery e-ptb no
	expect_cap e-ptb-src "ICMPV6 type=2" "PMTUD: ICMPv6 Packet Too Big captured"
	ipn h3term link set h3t1 mtu 1500 || bad "service link MTU restore"
	if ipn h3term link show h3t1 2>/dev/null | grep -q 'mtu 1500'; then
		ok "service link MTU restored to 1500"
	else
		bad "service link MTU not restored to 1500"
	fi

	# Unreachable destination: table 402 is the explicit negative path.
	if ! set_encap "$SID_END,$SID_402"; then
		bad "unreachable encap route"
		end_cp
		return 1
	fi
	verify_selected E-unreach "$SID_END" "$SID_402"
	marker="$MARKER_BASE-e-unreach"
	start_cap e-unreach-src h3src h3s0 "$marker" "$CAP_TIMEOUT" 2
	start_cap e-unreach-mid h3mid h3m1 "$marker"
	start_udp_recv e-unreach 5314 "$NEG_RECV_TIMEOUT"
	sleep "$SETTLE"
	send_udp_plain e-unreach 5314 "$marker"
	wait_udp_recv e-unreach
	wait_cap e-unreach-src
	wait_cap e-unreach-mid
	expect_sender_ok e-unreach
	expect_delivery e-unreach no
	expect_cap e-unreach-mid "dst=$SID_402" "unreachable: terminal SID reached"
	expect_cap e-unreach-src "ICMPV6 type=1" "unreachable: ICMPv6 destination unreachable captured"
	end_cp
}

# ---------------------------------------------------------------------------
# Initial-namespace invariant capture and teardown
# ---------------------------------------------------------------------------

normalize_ip_output() {
	sed -e 's/ expires [0-9]*sec//g' \
		-e 's/ preferred [0-9]*sec//g' \
		-e 's/ valid_lft [0-9]*sec//g' \
		-e 's/ preferred_lft [0-9]*sec//g'
}

capture_root() {
	dir=$1
	mkdir -p "$dir" || return 1
	timeout_run "$IP" -6 route show table all 2>/dev/null | normalize_ip_output >"$dir/ipv6_routes"
	timeout_run "$IP" -4 route show table all 2>/dev/null | normalize_ip_output >"$dir/ipv4_routes"
	timeout_run "$IP" -6 rule 2>/dev/null >"$dir/ipv6_rules"
	timeout_run "$IP" -4 rule 2>/dev/null >"$dir/ipv4_rules"
	timeout_run "$IP" link show 2>/dev/null >"$dir/links"
	timeout_run "$IP" -6 addr show 2>/dev/null | normalize_ip_output >"$dir/ipv6_addrs"
	timeout_run "$IP" -4 addr show 2>/dev/null | normalize_ip_output >"$dir/ipv4_addrs"
	timeout_run "$IP" netns list 2>/dev/null | awk '{print $1}' | sort >"$dir/netns"
	timeout_run "$IP" sr tunsrc show 2>/dev/null >"$dir/tunsrc"
	awk '{print $1}' /proc/modules 2>/dev/null | grep -v "^$MODULE$" | sort >"$dir/modules"
	cat /proc/sys/net/ipv6/conf/all/forwarding 2>/dev/null >"$dir/forwarding"
	cat /proc/sys/net/ipv6/conf/all/seg6_enabled 2>/dev/null >"$dir/seg6_enabled"
	return 0
}

files_equal() {
	if [ "$CMP_MODE" = cmp ]; then
		cmp -s "$1" "$2"
	elif [ "$CMP_MODE" = busybox ]; then
		busybox cmp -s "$1" "$2"
	else
		[ "$(cksum "$1" 2>/dev/null)" = "$(cksum "$2" 2>/dev/null)" ]
	fi
}

compare_root() {
	pre=$1
	post=$2
	cmp_rc=0
	for f in ipv6_routes ipv4_routes ipv6_rules ipv4_rules links ipv6_addrs ipv4_addrs netns tunsrc modules forwarding seg6_enabled; do
		if ! files_equal "$pre/$f" "$post/$f"; then
			bad "initial-namespace invariant changed: $f"
			if command -v diff >/dev/null 2>&1; then
				diff -u "$pre/$f" "$post/$f" 2>/dev/null | tail -20
			else
				cat "$pre/$f" "$post/$f" 2>/dev/null | tail -20
			fi
			cmp_rc=1
		else
			ok "initial-namespace invariant unchanged: $f"
		fi
	done
	return "$cmp_rc"
}

wait_refs_zero() {
	i=0
	while [ "$i" -lt "$DRAIN_SECONDS" ]; do
		refs=$(module_refs)
		if [ -z "$refs" ] || [ "$refs" = "0" ]; then
			return 0
		fi
		sleep 1
		i=$((i + 1))
	done
	return 1
}

cleanup() {
	rc=$?
	trap - EXIT INT TERM
	[ "$CLEANED" -eq 0 ] || exit "$rc"
	CLEANED=1
	if [ "$PRESERVE" -eq 1 ]; then
		echo "H3_ABORT_MODE preserve"
		echo "H3_ABORTED checkpoint=${ABORT_CP:-unknown}"
		echo "H3_OVERALL_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
		exit 1
	fi

	echo "H3_CLEANUP_BEGIN"
	for ns in h3dst h3term h3mid h3src; do
		timeout_run "$IP" netns del "$ns" 2>/dev/null || true
	done
	for link in h3s0 h3m0 h3m1 h3t0 h3t1 h3d0 h3a0 h3a1; do
		timeout_run "$IP" link del "$link" 2>/dev/null || true
	done

	if wait_refs_zero; then
		ok "module references drained to zero"
	else
		bad "module references did not drain: ${refs:-unknown}"
		PRESERVE=1
	fi
	refs=$(module_refs)
	echo "H3_REFS_AT_TEARDOWN=${refs:-absent}"
	if [ "${refs:-absent}" = "0" ]; then
		echo "H3_TEARDOWN_READY_FOR_RMMOD refs=0"
	fi

	for ns in h3src h3mid h3term h3dst; do
		if timeout_run "$IP" netns list 2>/dev/null | awk '{print $1}' | grep -qx "$ns"; then
			bad "experimental namespace survived teardown: $ns"
		else
			ok "experimental namespace absent: $ns"
		fi
	done
	if timeout_run "$IP" link show 2>/dev/null | grep -qE 'h3(s0|m0|m1|t0|t1|d0|a0|a1)'; then
		bad "experimental interface survived teardown"
	else
		ok "no experimental interface in the initial namespace"
	fi
	netns_leak=0
	for f in /var/run/netns/h3*; do
		[ -e "$f" ] && netns_leak=1
	done
	if [ "$netns_leak" -eq 1 ]; then
		bad "/var/run/netns has an experimental entry"
	else
		ok "/var/run/netns has no experimental entry"
	fi

	if [ "$ROOT_PRE_CAPTURED" -eq 1 ]; then
		post="$LOGDIR/root-post"
		capture_root "$post"
		if compare_root "$LOGDIR/root-pre" "$post"; then
			echo "H3_TEARDOWN_RESULT PASS"
		else
			echo "H3_TEARDOWN_RESULT FAIL"
			bad "initial-namespace invariant comparison failed"
		fi
	else
		echo "H3_TEARDOWN_RESULT SKIP (no pre-capture)"
	fi
	if [ "$ABORT" -ne 0 ]; then
		echo "H3_ABORTED checkpoint=${ABORT_CP:-unknown}"
	else
		echo "H3_COMPLETE"
	fi
	echo "H3_OVERALL_RESULT pass=$PASS fail=$FAIL skip=$SKIP"
	if [ "$FAIL" -ne 0 ] || [ "$ABORT" -ne 0 ]; then
		exit 1
	fi
	exit "$rc"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
	START_EPOCH=$(date +%s)
	ROOT_NETNS=$(readlink /proc/self/ns/net 2>/dev/null || true)
	mkdir -p "$LOGDIR" || { echo "FAIL: cannot create log directory"; exit 1; }
	trap cleanup EXIT INT TERM

	note "H3 harness start module=$MODULE ip=$IP tools=$TOOLS"
	[ -n "$ROOT_NETNS" ] || fatal_setup "cannot read /proc/self/ns/net"
	[ "$(id -u)" = "0" ] || fatal_setup "harness must run as root"
	[ -x "$IP" ] || fatal_setup "ip binary not executable: $IP"
	[ -x "$TOOLS/udp6" ] || fatal_setup "udp6 not executable: $TOOLS/udp6"
	[ -x "$TOOLS/tcp6" ] || fatal_setup "tcp6 not executable: $TOOLS/tcp6"
	[ -x "$TOOLS/srv6sniff" ] || fatal_setup "srv6sniff not executable: $TOOLS/srv6sniff"
	[ -n "$TIMEOUT_MODE" ] || fatal_setup "timeout command unavailable; per-command bounds cannot be enforced"
	if ! (grep -q '^veth ' /proc/modules 2>/dev/null ||
		[ -d /sys/module/veth ] ||
		grep -q ' veth_' /proc/kallsyms 2>/dev/null); then
		fatal_setup "veth is not loaded; H3 is BLOCKED (do not autoload)"
	fi
	[ -d /sys/module/ipv6 ] || fatal_setup "ipv6 is not loaded"
	[ -d /var/run ] || fatal_setup "/var/run is missing; ip netns cannot create state"
	if [ -n "$DRILL_FAIL" ]; then
		note "drill mode: injected failure at checkpoint $DRILL_FAIL"
	fi

	# The initial namespace must be the root context, not an existing netns.
	nsname=$(timeout_run "$IP" netns identify $$ 2>/dev/null || true)
	if [ -n "$nsname" ]; then
		fatal_setup "harness started inside namespace $nsname"
	fi

	for ns in h3src h3mid h3term h3dst; do
		if timeout_run "$IP" netns list 2>/dev/null | awk '{print $1}' | grep -qx "$ns"; then
			fatal_setup "namespace $ns already exists"
		fi
	done
	if timeout_run "$IP" link show 2>/dev/null | grep -qE 'h3(s0|m0|m1|t0|t1|d0|a0|a1)'; then
		fatal_setup "an h3 interface already exists in the initial namespace"
	fi
	if timeout_run "$IP" -6 route show table all 2>/dev/null | grep -q 'encap seg6'; then
		fatal_setup "an SRv6 route already exists; stop and inspect"
	fi
	if timeout_run "$IP" -6 route show table all 2>/dev/null | grep -qE '2001:db8:(10|11|13|100|ffff)'; then
		fatal_setup "an H3 documentation prefix already exists in the initial namespace"
	fi

	DMESG_BASE=$(dmesg 2>/dev/null | wc -l)
	check_resources
	check_module_state
	[ "$ABORT" -eq 0 ] || exit 1
	capture_root "$LOGDIR/root-pre" || fatal_setup "initial-namespace baseline capture failed"
	ROOT_PRE_CAPTURED=1

	checkpoint_A
	if [ "$ABORT" -eq 0 ]; then checkpoint_B; fi
	if [ "$ABORT" -eq 0 ]; then checkpoint_C; fi
	if [ "$ABORT" -eq 0 ]; then checkpoint_D; fi
	if [ "$ABORT" -eq 0 ]; then checkpoint_E; fi

	if [ "$ABORT" -ne 0 ]; then
		exit 1
	fi
	exit 0
}

main "$@"
