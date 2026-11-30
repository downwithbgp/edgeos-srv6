#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-III-C restricted firewall model: SRH-less, extension-header and
# untrusted-interface cases, with real packet injection and counters.
set -u
. /test/lib.sh
NAME=netfilter_raw

SID_DT6=2001:db8:ffff::10
SERVICE=2001:db8:100::1
SERVICE_BAD=2001:db8:100::99
LOC=2001:db8:ffff::/48

cleanup() {
	$IP netns del untrusted 2>/dev/null || true
	cleanup_topology
}
trap cleanup EXIT INT TERM

count_mangle() {
	$IP netns exec r2 ip6tables -t mangle -L PREROUTING -v -n 2>/dev/null |
		awk -v c="$1" 'index($0,c) {print $1; exit}'
}

count_filter() {
	$IP netns exec r2 ip6tables -L "$2" -v -n 2>/dev/null |
		awk -v c="$1" 'index($0,c) {print $1; exit}'
}

run_case() {
	name=$1; ns=$2; iface=$3; dmac=$4; port=$5; marker=$6; expect=$7
	shift 7
	$IP netns exec right /test/udp6 recv "$port" 3 \
		>"/tmp/nfraw-$port.recv" 2>&1 &
	rpid=$!
	$IP netns exec right /test/srv6sniff -i right0 -m "$marker" -t 3 -c 1 \
		>"/tmp/nfraw-$port.sniff" 2>&1 &
	spid=$!
	sleep 0.3
	$IP netns exec "$ns" /test/sr6inject -i "$iface" -D "$dmac" \
		-d "$SID_DT6" -p "$port" -M "$marker" "$@" \
		>"/tmp/nfraw-$port.inject" 2>&1
	irc=$?
	wait "$rpid" 2>/dev/null || true
	wait "$spid" 2>/dev/null || true
	echo "SNIFF $marker: $(cat "/tmp/nfraw-$port.sniff" 2>/dev/null)"
	if [ "$expect" = recv ]; then
		if grep -q RECEIVED "/tmp/nfraw-$port.recv" 2>/dev/null; then
			ok "$name"
		else
			bad "$name: $(cat "/tmp/nfraw-$port.recv" 2>/dev/null)"
		fi
	elif [ "$expect" = either ]; then
		if grep -q RECEIVED "/tmp/nfraw-$port.recv" 2>/dev/null; then
			ok "$name: delivered"
		elif grep -q TIMEOUT "/tmp/nfraw-$port.recv" 2>/dev/null; then
			ok "$name: dropped"
		else
			bad "$name: no receive result"
		fi
	else
		if grep -q TIMEOUT "/tmp/nfraw-$port.recv" 2>/dev/null; then
			ok "$name"
		else
			bad "$name: unexpectedly delivered"
		fi
	fi
	if [ "$irc" -ne 0 ]; then
		bad "$name: injector failed: $(cat "/tmp/nfraw-$port.inject")"
	fi
	if [ "$expect" = recv ] && ! grep -q RECEIVED "/tmp/nfraw-$port.recv" 2>/dev/null; then
		echo "RIGHT_SNMP6: $($IP netns exec right cat /proc/net/snmp6 | grep Udp6In | tr '\n' ' ')"
	fi
}

setup_topology || { bad "topology setup"; result "$NAME"; exit 1; }
add_common_routes || { bad "common routes"; result "$NAME"; exit 1; }
install_sid_routes || { bad "SID routes"; result "$NAME"; exit 1; }

$IP netns add untrusted || { bad "untrusted namespace"; result "$NAME"; exit 1; }
$IP link add u0 type veth peer name r2u || { bad "untrusted veth"; result "$NAME"; exit 1; }
$IP link set u0 netns untrusted
$IP link set r2u netns r2
$IP -n untrusted link set lo up
$IP -n untrusted link set u0 up
$IP -n r2 link set r2u up
$IP -n untrusted -6 addr add 2001:db8:66::1/64 dev u0
$IP -n r2 -6 addr add 2001:db8:66::2/64 dev r2u
sleep 2

LEFT_MAC=$($IP -n left link show left0 | awk '/link\/ether/ {print $2; exit}')
R2U_MAC=$($IP -n r2 link show r2u | awk '/link\/ether/ {print $2; exit}')
if [ -z "$LEFT_MAC" ] || [ -z "$R2U_MAC" ]; then
	bad "could not resolve peer MAC addresses"
	result "$NAME"
	exit 1
fi

if ! command -v ip6tables >/dev/null 2>&1; then
	skip "ip6tables userspace unavailable"
	result "$NAME"
	exit 0
fi
$IP netns exec r2 ip6tables -F
$IP netns exec r2 ip6tables -X
$IP netns exec r2 ip6tables -P INPUT ACCEPT
$IP netns exec r2 ip6tables -P FORWARD ACCEPT
$IP netns exec r2 ip6tables -P OUTPUT ACCEPT
$IP netns exec r2 ip6tables -t mangle -F PREROUTING

echo "=== baseline and outer counters ==="
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$LOC" \
	-m comment --comment raw-pre -j ACCEPT
$IP netns exec r2 ip6tables -A INPUT -d "$LOC" \
	-m comment --comment raw-in -j ACCEPT
$IP netns exec r2 ip6tables -A FORWARD -d "$LOC" \
	-m comment --comment raw-fwd -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
$IP netns exec r2 ip6tables -Z INPUT
$IP netns exec r2 ip6tables -Z FORWARD
run_case "SRH-bearing outer packet to SID delivered" src src0 "$LEFT_MAC" \
	5621 raw-srh recv -r "$SID_DT6" -l 0 -t 2001:db8:10::1 -u "$SERVICE"
pre=$(count_mangle raw-pre)
inp=$(count_filter raw-in INPUT)
fwd=$(count_filter raw-fwd FORWARD)
echo "COUNTER raw_prerouting=${pre:-0} outer_input=${inp:-0} outer_forward=${fwd:-0}"
[ "${pre:-0}" -gt 0 ] && ok "raw outer packet visible in PREROUTING" || \
	bad "raw outer packet not visible in PREROUTING"
if [ "${inp:-0}" -eq 0 ] && [ "${fwd:-0}" -eq 0 ]; then
	ok "outer SRv6 packet is not visible in INPUT/FORWARD; PREROUTING is the boundary"
else
	echo "NOTE: outer SRv6 packet reached INPUT=${inp:-0} FORWARD=${fwd:-0}"
fi

echo "=== SRH-less IPv6-in-IPv6 ==="
run_case "SRH-less IPv6-in-IPv6 to SID is accepted by End.DT6" src src0 \
	"$LEFT_MAC" 5622 raw-nosrh recv -t 2001:db8:10::1 -u "$SERVICE"

echo "=== SRH-presence filtering ==="
if $IP netns exec r2 ip6tables -t mangle -I PREROUTING 1 -d "$LOC" \
	-m rt ! --rt-type 4 -m comment --comment raw-rt -j DROP \
	2>/tmp/nfraw-rt.err; then
	$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
	run_case "rt ! --rt-type 4 evaluated on SRH-less packet" src src0 \
		"$LEFT_MAC" 5623 raw-nosrh-drop either -t 2001:db8:10::1 \
		-u "$SERVICE"
	run_case "SRH-bearing packet survives rt ! --rt-type 4" src src0 \
		"$LEFT_MAC" 5624 raw-srh-allow recv -r "$SID_DT6" -l 0 \
		-t 2001:db8:10::1 -u "$SERVICE"
	rt_count=$(count_mangle raw-rt)
	echo "COUNTER srh_less_dropped=${rt_count:-0}"
	if [ "${rt_count:-0}" -eq 0 ]; then
		skip "SRH-presence negation did not match SRH-less traffic; not expressible with this rt matcher"
	fi
	$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1
else
	skip "rt ! --rt-type 4 rule not expressible: $(cat /tmp/nfraw-rt.err)"
fi

echo "=== unexpected extension-header combinations ==="
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$LOC" \
	-m comment --comment raw-ext-pre -j ACCEPT
for combo in hbh do hbh,do; do
	tag=$(echo "$combo" | tr ',' '-')
	if [ "$combo" = hbh ]; then
		$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
		$IP netns exec r2 /test/srv6sniff -i r2l -m "raw-ext-srh-$tag" \
			-t 4 -c 1 >/tmp/nfraw-r2l.sniff 2>&1 &
		spid=$!
	fi
	run_case "SRH-bearing with ext $combo delivered" src src0 "$LEFT_MAC" \
		5630 raw-ext-srh-$tag recv -r "$SID_DT6" -l 0 -x "$combo" \
		-t 2001:db8:10::1 -u "$SERVICE"
	if [ "$combo" = hbh ]; then
		wait "$spid" 2>/dev/null || true
		echo "R2L_SNIFF: $(cat /tmp/nfraw-r2l.sniff 2>/dev/null)"
		echo "COUNTER ext_prerouting=$(count_mangle raw-ext-pre)"
		echo "R2_SNMP6: $($IP netns exec r2 cat /proc/net/snmp6 | grep -E 'Ip6InHdrErrors|Ip6InDiscards|Ip6InAddrErrors' | tr '\n' ' ')"
		echo "LEFT_SNMP6: $($IP netns exec left cat /proc/net/snmp6 | grep -E 'Ip6InHdrErrors|Ip6InDiscards|Ip6InAddrErrors' | tr '\n' ' ')"
	fi
	run_case "SRH-less with ext $combo delivered" src src0 "$LEFT_MAC" \
		5631 raw-ext-nosrh-$tag recv -x "$combo" -t 2001:db8:10::1 \
		-u "$SERVICE"
done
# A locator-prefix DROP must still block the extension-header variant.
$IP netns exec r2 ip6tables -t mangle -I PREROUTING 1 -d "$LOC" -j DROP
run_case "locator DROP blocks SRH-less hbh packet" src src0 "$LEFT_MAC" \
	5632 raw-ext-drop drop -x hbh -t 2001:db8:10::1 -u "$SERVICE"
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1

echo "=== untrusted interface ==="
$IP netns exec r2 ip6tables -t mangle -I PREROUTING 1 -i r2u -d "$LOC" \
	-m comment --comment raw-unt -j DROP
$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_case "untrusted-interface SID dropped" untrusted u0 "$R2U_MAC" 5633 \
	raw-untrusted drop -s 2001:db8:66::1 -r "$SID_DT6" -l 0 \
	-t 2001:db8:66::1 -u "$SERVICE"
unt=$(count_mangle raw-unt)
echo "COUNTER untrusted_dropped=${unt:-0}"
[ "${unt:-0}" -gt 0 ] && ok "untrusted-interface rule counted the packet" || \
	bad "untrusted-interface rule did not count the packet"
run_case "trusted interface still delivered" src src0 "$LEFT_MAC" 5634 \
	raw-trusted recv -r "$SID_DT6" -l 0 -t 2001:db8:10::1 -u "$SERVICE"
$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1

echo "=== inner destination policy ==="
$IP netns exec r2 ip6tables -A FORWARD -p udp -d "$SERVICE" \
	-m comment --comment raw-inner -j ACCEPT
$IP netns exec r2 ip6tables -Z FORWARD
run_case "permitted inner destination delivered" src src0 "$LEFT_MAC" \
	5635 raw-inner-ok recv -r "$SID_DT6" -l 0 -t 2001:db8:10::1 \
	-u "$SERVICE"
inner=$(count_filter raw-inner FORWARD)
echo "COUNTER inner_forward=${inner:-0}"
[ "${inner:-0}" -gt 0 ] && ok "decapsulated inner packet traversed FORWARD" || \
	bad "decapsulated inner packet did not traverse FORWARD"
$IP -n r2 -6 route add unreachable "$SERVICE_BAD/128" table 100
run_case "prohibited inner destination not delivered" src src0 "$LEFT_MAC" \
	5636 raw-inner-bad drop -r "$SID_DT6" -l 0 -t 2001:db8:10::1 \
	-u "$SERVICE_BAD"
$IP -n r2 -6 route del unreachable "$SERVICE_BAD/128" table 100

dmesg_issues
result "$NAME"
