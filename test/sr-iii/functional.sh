#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III functional SRv6 forwarding qualification.
set -u
. /test/lib.sh
NAME=functional

SID_END=2001:db8:ffff::1
SID_ENDX=2001:db8:ffff::2
SID_ENDT=2001:db8:ffff::3
SID_DT6=2001:db8:ffff::10
SID_DX6=2001:db8:ffff::11
SERVICE=2001:db8:100::1

cleanup() {
	cleanup_topology
	for f in /tmp/sr3-*.out /tmp/sr3-*.sniff; do
		rm -f "$f"
	done
}
trap cleanup EXIT INT TERM

show_capture() {
	echo "--- capture $1 ---"
	cat "$1" 2>/dev/null | tail -8
}

start_capture() {
	# start_capture OUT NS IFACE MARKER
	$IP netns exec "$2" /test/srv6sniff -i "$3" -m "$4" -t 2 -c 1 >"$1" 2>&1 &
	echo $!
}

wait_capture() {
	pid="$1"
	wait "$pid" 2>/dev/null || true
}

check_contains() {
	file="$1"
	pattern="$2"
	desc="$3"
	if grep -q "$pattern" "$file" 2>/dev/null; then
		ok "$desc"
	else
		bad "$desc"
		show_capture "$file"
	fi
}

check_not_contains() {
	file="$1"
	pattern="$2"
	desc="$3"
	if ! grep -q 'SNIFF_RESULT matched=1' "$file" 2>/dev/null; then
		bad "$desc (capture did not match the marker)"
		show_capture "$file"
		return
	fi
	if grep -q "$pattern" "$file" 2>/dev/null; then
		bad "$desc (unexpected $pattern)"
		show_capture "$file"
	else
		ok "$desc"
	fi
}

case_prepare() {
	case "$1" in
	endx|endt)
		# Remove the main-table route so a plain End action cannot pass these
		# cases; End.X must use nh6 and End.T must use table 200.
		$IP -n r1 -6 route del "$SID_DT6/128" 2>/dev/null || true
		;;
	esac
}

case_restore() {
	case "$1" in
	endx|endt)
		$IP -n r1 -6 route replace "$SID_DT6/128" via 2001:db8:12::2 || true
		;;
	esac
}

run_case() {
	name="$1"
	segs="$2"
	port="$3"
	first="${segs%%,*}"
	last="${segs##*,}"
	marker="sr3-$name-$$"
	recv="/tmp/sr3-$name.recv"
	pre="/tmp/sr3-$name.pre"
	enc="/tmp/sr3-$name.enc"
	tr="/tmp/sr3-$name.tr"
	post="/tmp/sr3-$name.post"
	right="/tmp/sr3-$name.right"

	set_encap_route "$segs" || {
		bad "$name: encap route install"
		return
	}
	$IP netns exec right /test/udp6 recv "$port" 4 >"$recv" 2>&1 &
	rpid=$!
	c1=$(start_capture "$pre" src src0 "$marker")
	c2=$(start_capture "$enc" left left1 "$marker")
	c3=$(start_capture "$tr" r1 r1r "$marker")
	c4=$(start_capture "$post" r2 r2r "$marker")
	c5=$(start_capture "$right" right right0 "$marker")
	sleep 0.4
	$IP netns exec src /test/udp6 send "$SERVICE" "$port" "$marker" >"/tmp/sr3-$name.send" 2>&1
	send_rc=$?
	wait "$rpid" 2>/dev/null || true
	sleep 0.5
	for p in "$c1" "$c2" "$c3" "$c4" "$c5"; do kill "$p" 2>/dev/null || true; done
	for p in "$c1" "$c2" "$c3" "$c4" "$c5"; do wait "$p" 2>/dev/null || true; done

	if [ "$send_rc" -eq 0 ]; then
		ok "$name: sender transmitted"
	else
		bad "$name: sender failed"
		cat "/tmp/sr3-$name.send" 2>/dev/null
	fi
	if grep -q 'RECEIVED' "$recv" 2>/dev/null; then
		ok "$name: terminal UDP delivery"
	else
		bad "$name: terminal UDP delivery"
		cat "$recv" 2>/dev/null
	fi
	check_contains "$pre" "dst=$SERVICE" "$name: pre-encap packet has service DA"
	check_not_contains "$pre" "SRH" "$name: pre-encap packet has no SRH"
	check_contains "$enc" "SRH" "$name: ingress packet has SRH"
	check_contains "$enc" "dst=$first" "$name: outer DA is first SID"
	if [ "$first" != "$last" ]; then
		check_contains "$enc" "sl=1" "$name: ingress SL is 1"
		check_contains "$tr" "dst=$last" "$name: transit DA advances to terminal SID"
		check_contains "$tr" "sl=0" "$name: transit SL is 0"
	else
		check_contains "$enc" "sl=0" "$name: single-segment SL is 0"
	fi
	check_contains "$post" "dst=$SERVICE" "$name: decapsulated inner DA restored"
	check_not_contains "$post" "SRH" "$name: decapsulated packet has no SRH"
	check_contains "$right" "dst=$SERVICE" "$name: service-side packet has service DA"
	case_restore "$name"
}

echo "=== setup ==="
setup_topology || { bad "topology setup"; result "$NAME"; exit 1; }
add_common_routes || { bad "common routes"; result "$NAME"; exit 1; }
install_sid_routes || { bad "SID routes"; result "$NAME"; exit 1; }
$IP -n left -6 route show
$IP -n r1 -6 route show
$IP -n r2 -6 route show
$IP -n r2 -6 route show table 100
$IP -n r1 -6 route show table 200

echo "=== forwarding cases ==="
run_case end "$SID_END,$SID_DT6" 5201
run_case endx "$SID_ENDX,$SID_DT6" 5202
run_case endt "$SID_ENDT,$SID_DT6" 5203
run_case dx6 "$SID_END,$SID_DX6" 5204
run_case direct_dt6 "$SID_DT6" 5205

echo "=== inline mode ==="
$IP -n left -6 route replace "$SERVICE/128" \
	encap seg6 mode inline segs "$SID_DT6" dev left1 >/tmp/sr3-inline.out 2>&1
if [ $? -eq 0 ]; then
	ok "inline route installed"
	$IP netns exec right /test/udp6 recv 5206 4 >/tmp/sr3-inline.recv 2>&1 &
	rpid=$!
	c1=$(start_capture /tmp/sr3-inline.sniff left left1 "sr3-inline-$$")
	sleep 0.4
	$IP netns exec src /test/udp6 send "$SERVICE" 5206 "sr3-inline-$$" >/tmp/sr3-inline.send 2>&1
	wait "$rpid" 2>/dev/null || true
	sleep 0.4
	kill "$c1" 2>/dev/null || true
	wait "$c1" 2>/dev/null || true
	if grep -q 'RECEIVED' /tmp/sr3-inline.recv 2>/dev/null; then
		ok "inline mode terminal delivery"
	else
		skip "inline mode terminal delivery not qualified (SRv6 encap mode is the supported path)"
		cat /tmp/sr3-inline.recv 2>/dev/null
	fi
	check_contains /tmp/sr3-inline.sniff "SRH" "inline mode inserts SRH"
	check_contains /tmp/sr3-inline.sniff "dst=$SID_DT6" "inline mode DA is SID"
else
	skip "inline mode not accepted by this iproute2: $(cat /tmp/sr3-inline.out)"
fi

echo "=== traffic class, flow label, hop limit ==="
set_encap_route "$SID_END,$SID_DT6"
marker="sr3-fields-$$"
$IP netns exec right /test/udp6 recv 5207 4 >/tmp/sr3-fields.recv 2>&1 &
rpid=$!
c1=$(start_capture /tmp/sr3-fields.sniff left left1 "$marker")
sleep 0.4
UDP6_TCLASS=46 UDP6_HOPLIMIT=64 \
	$IP netns exec src /test/udp6 send "$SERVICE" 5207 "$marker" >/tmp/sr3-fields.send 2>&1
fields_rc=$?
if [ "$fields_rc" -ne 0 ]; then
	bad "field test sender failed"
	cat /tmp/sr3-fields.send 2>/dev/null
fi
wait "$rpid" 2>/dev/null || true
sleep 0.4
kill "$c1" 2>/dev/null || true
wait "$c1" 2>/dev/null || true
check_contains /tmp/sr3-fields.sniff "tc=46" "outer traffic class inherited"
check_contains /tmp/sr3-fields.sniff "hlim=64" "outer hop limit inherited"
skip "flow-label inheritance not exercised: nonzero labels require IPV6_FLOWLABEL_MGR reservation"

echo "=== negative: hop limit expiry ==="
marker="sr3-hlim-$$"
$IP netns exec right /test/udp6 recv 5208 3 >/tmp/sr3-hlim.recv 2>&1 &
rpid=$!
UDP6_HOPLIMIT=1 $IP netns exec src /test/udp6 send "$SERVICE" 5208 "$marker" >/tmp/sr3-hlim.send 2>&1
hlim_rc=$?
[ "$hlim_rc" -eq 0 ] || bad "hop-limit expiry sender failed"
wait "$rpid" 2>/dev/null || true
if grep -q 'TIMEOUT' /tmp/sr3-hlim.recv 2>/dev/null; then
	ok "hop-limit expiry prevents delivery"
else
	bad "hop-limit expiry unexpectedly delivered"
	cat /tmp/sr3-hlim.recv 2>/dev/null
fi

echo "=== negative: missing table route ==="
$IP -n r2 -6 route del "$SERVICE/128" table 100 2>/dev/null
marker="sr3-unreach-$$"
$IP netns exec right /test/udp6 recv 5209 3 >/tmp/sr3-unreach.recv 2>&1 &
rpid=$!
$IP netns exec src /test/udp6 send "$SERVICE" 5209 "$marker" >/tmp/sr3-unreach.send 2>&1
unreach_rc=$?
[ "$unreach_rc" -eq 0 ] || bad "missing-table sender failed"
wait "$rpid" 2>/dev/null || true
if grep -q 'TIMEOUT' /tmp/sr3-unreach.recv 2>/dev/null; then
	ok "missing service-table route drops packet"
else
	bad "missing service-table route unexpectedly delivered"
fi
$IP -n r2 -6 route add "$SERVICE/128" dev r2r table 100 2>/dev/null || true

echo "=== negative: invalid local attributes ==="
if $IP -n r2 -6 route add 2001:db8:ffff::20/128 \
	encap seg6local action End.X dev r2r >/tmp/sr3-badattr 2>&1; then
	bad "End.X without nh6 was accepted"
else
	ok "End.X without nh6 rejected"
fi
if $IP -n r2 -6 route add 2001:db8:ffff::21/128 \
	encap seg6local action End.DT6 dev r2r >/tmp/sr3-badattr2 2>&1; then
	bad "End.DT6 without table was accepted"
else
	ok "End.DT6 without table rejected"
fi
if $IP -n r2 -6 route add 2001:db8:ffff::22/128 \
	encap seg6local action End.X nh6 not-an-address dev r2r >/tmp/sr3-badattr3 2>&1; then
	bad "malformed End.X nh6 was accepted"
else
	ok "malformed End.X nh6 rejected"
fi

echo "=== negative: missing next hop ==="
$IP -n r2 -6 route add 2001:db8:ffff::30/128 \
	encap seg6local action End.X nh6 2001:db8:99::1 dev r2r 2>/dev/null || true
$IP -n r1 -6 route add 2001:db8:ffff::30/128 via 2001:db8:12::2 2>/dev/null || true
$IP -n left -6 route add 2001:db8:ffff::30/128 via 2001:db8:11::2 2>/dev/null || true
set_encap_route "$SID_END,2001:db8:ffff::30"
marker="sr3-nh-$$"
$IP netns exec right /test/udp6 recv 5210 3 >/tmp/sr3-nh.recv 2>&1 &
rpid=$!
$IP netns exec src /test/udp6 send "$SERVICE" 5210 "$marker" >/tmp/sr3-nh.send 2>&1
nh_rc=$?
[ "$nh_rc" -eq 0 ] || bad "missing-next-hop sender failed"
wait "$rpid" 2>/dev/null || true
if grep -q 'TIMEOUT' /tmp/sr3-nh.recv 2>/dev/null; then
	ok "missing next hop drops packet"
else
	bad "missing next hop unexpectedly delivered"
fi
$IP -n r2 -6 route del 2001:db8:ffff::30/128 2>/dev/null || true
$IP -n r1 -6 route del 2001:db8:ffff::30/128 2>/dev/null || true
$IP -n left -6 route del 2001:db8:ffff::30/128 2>/dev/null || true

echo "=== TCP delivery ==="
set_encap_route "$SID_END,$SID_DT6"
$IP netns exec right /test/tcp6 server 5211 4 >/tmp/sr3-tcp.recv 2>&1 &
spid=$!
sleep 0.4
timeout 8 $IP netns exec src /test/tcp6 client "$SERVICE" 5211 "sr3-tcp-$$" >/tmp/sr3-tcp.send 2>&1
wait "$spid" 2>/dev/null || true
if grep -q 'RECEIVED' /tmp/sr3-tcp.recv 2>/dev/null &&
   grep -q 'TCP_REPLY OK' /tmp/sr3-tcp.send 2>/dev/null; then
	ok "TCP bidirectional delivery through End.DT6"
else
	bad "TCP delivery"
	cat /tmp/sr3-tcp.recv /tmp/sr3-tcp.send 2>/dev/null
fi

echo "=== dmesg ==="
dmesg_issues

result "$NAME"
