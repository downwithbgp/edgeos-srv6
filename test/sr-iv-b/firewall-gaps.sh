#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# SR-IV-B B4: previously omitted active-forwarding firewall gaps.
#
# Executes, with real packet injection and counter-backed assertions:
#   - SRH-less locator-prefix DROP, with an authorized-SID positive control;
#   - first/non-first fragment handling of a real fragmented encapsulated
#     datagram, with a specific-SID allow and an unallowed-SID negative;
#   - unauthorized SID invocation from trusted and untrusted interfaces,
#     distinguishing policy drops from pre-hook drops.
# It also re-tests whether SRH-presence negation is expressible with the stock
# rt matcher.  This is the disposable legacy netfilter guest; no production
# configuration is touched.
set -u
. /test/lib.sh
NAME=firewall_gaps

AUTH_SID=2001:db8:ffff::10
ALT_SID=2001:db8:ffff::99
OUT_SID=2001:db8:eeee::1
LOC=2001:db8:ffff::/48
OUT_LOC=2001:db8:eeee::/48
SERVICE=2001:db8:100::1
INNER_SRC=2001:db8:10::1
UNTRUSTED_SRC=2001:db8:66::1

IF_R2L=r2l
IF_R2U=r2u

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

snmp6() {
	$IP netns exec r2 cat /proc/net/snmp6 2>/dev/null |
		grep -E 'Ip6InHdrErrors|Ip6InNoRoutes|Ip6InAddrErrors|Ip6ReasmFails|Ip6FragFails|Ip6InDiscards' |
		tr '\n' ' '
}

run_packet() {
	name=$1
	ns=$2
	iface=$3
	dmac=$4
	port=$5
	marker=$6
	expect=$7
	outer=$8
	shift 8
	$IP netns exec right /test/udp6 recv "$port" 4 \
		>"/tmp/fw-$port.recv" 2>&1 &
	rpid=$!
	case "$ns" in
	untrusted) snif=$IF_R2U ;;
	*) snif=$IF_R2L ;;
	esac
	$IP netns exec r2 /test/srv6sniff -i "$snif" -m "$marker" \
		-t 4 -c 1 >"/tmp/fw-$port.sniff" 2>&1 &
	spid=$!
	sleep 0.3
	$IP netns exec "$ns" /test/sr6inject -i "$iface" -D "$dmac" \
		-d "$outer" -p "$port" -M "$marker" "$@" \
		>"/tmp/fw-$port.inject" 2>&1
	irc=$?
	wait "$rpid" 2>/dev/null || true
	wait "$spid" 2>/dev/null || true
	echo "SNIFF $marker: $(cat "/tmp/fw-$port.sniff" 2>/dev/null)"
	case "$expect" in
	recv)
		if grep -q RECEIVED "/tmp/fw-$port.recv" 2>/dev/null; then
			ok "$name"
		else
			bad "$name: $(cat "/tmp/fw-$port.recv" 2>/dev/null)"
		fi
		;;
	drop)
		if grep -q TIMEOUT "/tmp/fw-$port.recv" 2>/dev/null; then
			ok "$name"
		else
			bad "$name: unexpectedly delivered"
		fi
		;;
	either)
		if grep -q RECEIVED "/tmp/fw-$port.recv" 2>/dev/null; then
			ok "$name: delivered"
		elif grep -q TIMEOUT "/tmp/fw-$port.recv" 2>/dev/null; then
			ok "$name: dropped"
		else
			bad "$name: no result"
		fi
		;;
	esac
	if [ "$irc" -ne 0 ]; then
		bad "$name: injector failed: $(cat "/tmp/fw-$port.inject")"
	fi
}

send_large() {
	port=$1
	marker=$2
	$IP netns exec right /test/udp6 recv "$port" 6 \
		>"/tmp/fw-$port.recv" 2>&1 &
	rpid=$!
	sleep 0.3
	UDP6_MTU=1280 UDP6_DF=0 $IP netns exec src /test/udp6 send "$SERVICE" \
		"$port" "$marker" 1800 >"/tmp/fw-$port.send" 2>&1
	irc=$?
	wait "$rpid" 2>/dev/null || true
	if grep -q '^RECEIVED 1800' "/tmp/fw-$port.recv" 2>/dev/null; then
		return 0
	fi
	if [ "$irc" -ne 0 ]; then
		echo "  large send failed: $(cat "/tmp/fw-$port.send" 2>/dev/null)"
	fi
	echo "  large recv: $(cat "/tmp/fw-$port.recv" 2>/dev/null)"
	return 1
}

flush_policy() {
	$IP netns exec r2 ip6tables -F
	$IP netns exec r2 ip6tables -X
	$IP netns exec r2 ip6tables -P INPUT ACCEPT
	$IP netns exec r2 ip6tables -P FORWARD ACCEPT
	$IP netns exec r2 ip6tables -P OUTPUT ACCEPT
	$IP netns exec r2 ip6tables -t mangle -F
	$IP netns exec r2 ip6tables -t mangle -P PREROUTING ACCEPT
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
$IP -n untrusted -6 addr add "$UNTRUSTED_SRC/64" dev u0
$IP -n r2 -6 addr add 2001:db8:66::2/64 dev r2u
sleep 2

# Reach the additional test SIDs from the ingress router and the mid router.
for sid in "$ALT_SID" "$OUT_SID"; do
	$IP -n left -6 route add "$sid/128" via 2001:db8:11::2 || \
		bad "route $sid on left"
	$IP -n r1 -6 route add "$sid/128" via 2001:db8:12::2 || \
		bad "route $sid on r1"
done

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
	exit 1
fi
flush_policy

echo "=== SRH-less locator DROP and authorized-SID control ==="
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$AUTH_SID" \
	-m comment --comment gaps-allow -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$LOC" \
	-m comment --comment gaps-locdrop -j DROP
$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_packet "authorized SRH-bearing SID delivered" src src0 "$LEFT_MAC" \
	5701 gaps-auth recv "$AUTH_SID" -r "$AUTH_SID" -l 0 \
	-t "$INNER_SRC" -u "$SERVICE"
allow=$(count_mangle gaps-allow)
drop=$(count_mangle gaps-locdrop)
echo "COUNTER gaps_allow=${allow:-0} gaps_locdrop=${drop:-0}"
[ "${allow:-0}" -gt 0 ] && ok "authorized SID matched the allow rule" || \
	bad "authorized SID did not match the allow rule"
[ "${drop:-0}" -eq 0 ] && ok "authorized SID did not hit the locator DROP" || \
	bad "authorized SID hit the locator DROP"

$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_packet "SRH-less packet to unallowed locator SID dropped" src src0 \
	"$LEFT_MAC" 5702 gaps-nosrh drop "$ALT_SID" -t "$INNER_SRC" \
	-u "$SERVICE"
drop=$(count_mangle gaps-locdrop)
echo "COUNTER gaps_locdrop=${drop:-0}"
[ "${drop:-0}" -gt 0 ] && ok "SRH-less locator DROP counted the packet" || \
	bad "SRH-less locator DROP did not count the packet"

$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_packet "SRH-bearing unauthorized locator SID dropped" src src0 \
	"$LEFT_MAC" 5703 gaps-altsrh drop "$ALT_SID" -r "$ALT_SID" -l 0 \
	-t "$INNER_SRC" -u "$SERVICE"
drop=$(count_mangle gaps-locdrop)
echo "COUNTER gaps_locdrop=${drop:-0}"
[ "${drop:-0}" -gt 0 ] && ok "unauthorized locator SID matched the DROP rule" || \
	bad "unauthorized locator SID did not match the DROP rule"

$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_packet "SRH-less packet to authorized SID accepted by specific allow" \
	src src0 "$LEFT_MAC" 5704 gaps-authnosrh recv "$AUTH_SID" \
	-t "$INNER_SRC" -u "$SERVICE"
allow=$(count_mangle gaps-allow)
echo "COUNTER gaps_allow=${allow:-0}"
[ "${allow:-0}" -gt 0 ] && \
	ok "SRH-less authorized-SID packet matched the specific allow" || \
	bad "SRH-less authorized-SID packet did not match the specific allow"
echo "NOTE: the specific allow does not distinguish SRH presence; the locator DROP applies only to non-allowed SIDs"

echo "=== SRH-presence negation with the stock rt matcher ==="
if $IP netns exec r2 ip6tables -t mangle -I PREROUTING 1 -d "$AUTH_SID" \
	-m rt ! --rt-type 4 -m comment --comment gaps-rt -j DROP \
	2>/tmp/fw-rt.err; then
	$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
	run_packet "rt ! --rt-type 4 on SRH-less packet" src src0 "$LEFT_MAC" \
		5705 gaps-rt either "$AUTH_SID" -t "$INNER_SRC" -u "$SERVICE"
	rt=$(count_mangle gaps-rt)
	echo "COUNTER gaps_rt=${rt:-0}"
	if [ "${rt:-0}" -eq 0 ]; then
		skip "SRH-presence negation did not match SRH-less traffic; not expressible with this rt matcher"
	else
		ok "rt matcher counted the SRH-less packet"
	fi
	$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
	run_packet "SRH-bearing control survives the rt rule" src src0 \
		"$LEFT_MAC" 5706 gaps-rt-control recv "$AUTH_SID" \
		-r "$AUTH_SID" -l 0 -t "$INNER_SRC" -u "$SERVICE"
	$IP netns exec r2 ip6tables -t mangle -D PREROUTING 1
else
	skip "rt ! --rt-type 4 rule not expressible: $(cat /tmp/fw-rt.err)"
fi

echo "=== fragmented encapsulated datagram ==="
flush_policy
set_encap_route "$AUTH_SID"
if send_large 5710 frag-baseline; then
	ok "fragmented encapsulated datagram delivered without policy"
else
	bad "fragmented encapsulated datagram failed without policy"
	echo "  r2_snmp6: $(snmp6)"
fi

flush_policy
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$AUTH_SID" \
	-m comment --comment gaps-frag-allow -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$LOC" \
	-m comment --comment gaps-frag-drop -j DROP
$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
set_encap_route "$AUTH_SID"
if send_large 5711 frag-allow; then
	ok "fragmented authorized SID delivered with policy"
else
	bad "fragmented authorized SID dropped by policy"
fi
frag_allow=$(count_mangle gaps-frag-allow)
frag_drop=$(count_mangle gaps-frag-drop)
echo "COUNTER frag_allow=${frag_allow:-0} frag_drop=${frag_drop:-0}"
[ "${frag_allow:-0}" -gt 1 ] && \
	ok "first and non-first authorized fragments matched the allow" || \
	bad "authorized fragment count was not greater than one"
[ "${frag_drop:-0}" -eq 0 ] && ok "authorized fragments did not hit the DROP" || \
	bad "authorized fragments hit the DROP"

$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
set_encap_route "$ALT_SID"
if send_large 5712 frag-drop; then
	bad "fragmented unallowed SID was delivered"
else
	ok "fragmented unallowed SID was dropped"
fi
frag_drop=$(count_mangle gaps-frag-drop)
echo "COUNTER frag_drop=${frag_drop:-0}"
[ "${frag_drop:-0}" -gt 1 ] && \
	ok "first and non-first unallowed fragments matched the DROP" || \
	bad "unallowed fragment count was not greater than one"

echo "=== unauthorized SID invocation from trusted and untrusted interfaces ==="
flush_policy
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -i "$IF_R2L" \
	-d "$AUTH_SID" -m comment --comment gaps-trusted -j ACCEPT
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -i "$IF_R2U" \
	-d "$LOC" -m comment --comment gaps-untrusted -j DROP
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$LOC" \
	-m comment --comment gaps-locdrop -j DROP
$IP netns exec r2 ip6tables -t mangle -A PREROUTING -d "$OUT_LOC" \
	-m comment --comment gaps-outside -j DROP
$IP netns exec r2 ip6tables -t mangle -Z PREROUTING

before=$(snmp6)
run_packet "trusted authorized SID delivered" src src0 "$LEFT_MAC" \
	5720 gaps-trusted-ok recv "$AUTH_SID" -r "$AUTH_SID" -l 0 \
	-t "$INNER_SRC" -u "$SERVICE"
trusted=$(count_mangle gaps-trusted)
echo "COUNTER gaps_trusted=${trusted:-0}"
[ "${trusted:-0}" -gt 0 ] && ok "trusted authorized SID matched the allow" || \
	bad "trusted authorized SID did not match the allow"

run_packet "untrusted authorized SID dropped" untrusted u0 "$R2U_MAC" \
	5721 gaps-untrusted drop "$AUTH_SID" -s "$UNTRUSTED_SRC" \
	-r "$AUTH_SID" -l 0 -t "$UNTRUSTED_SRC" -u "$SERVICE"
unt=$(count_mangle gaps-untrusted)
echo "COUNTER gaps_untrusted=${unt:-0}"
[ "${unt:-0}" -gt 0 ] && ok "untrusted-interface rule counted the packet" || \
	bad "untrusted-interface rule did not count the packet"

$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_packet "trusted unauthorized locator SID dropped" src src0 \
	"$LEFT_MAC" 5722 gaps-altsrh2 drop "$ALT_SID" -r "$ALT_SID" -l 0 \
	-t "$INNER_SRC" -u "$SERVICE"
drop=$(count_mangle gaps-locdrop)
echo "COUNTER gaps_locdrop=${drop:-0}"
[ "${drop:-0}" -gt 0 ] && ok "trusted unauthorized locator SID hit the DROP" || \
	bad "trusted unauthorized locator SID did not hit the DROP"

run_packet "untrusted unauthorized locator SID dropped" untrusted u0 \
	"$R2U_MAC" 5723 gaps-unt-alt drop "$ALT_SID" -s "$UNTRUSTED_SRC" \
	-r "$ALT_SID" -l 0 -t "$UNTRUSTED_SRC" -u "$SERVICE"
unt=$(count_mangle gaps-untrusted)
echo "COUNTER gaps_untrusted=${unt:-0}"
[ "${unt:-0}" -gt 0 ] && ok "untrusted-interface rule counted the unauthorized SID" || \
	bad "untrusted-interface rule did not count the unauthorized SID"

$IP netns exec r2 ip6tables -t mangle -Z PREROUTING
run_packet "trusted outside-locator SID dropped" src src0 "$LEFT_MAC" \
	5724 gaps-outside drop "$OUT_SID" -r "$OUT_SID" -l 0 \
	-t "$INNER_SRC" -u "$SERVICE"
outside=$(count_mangle gaps-outside)
echo "COUNTER gaps_outside=${outside:-0}"
[ "${outside:-0}" -gt 0 ] && ok "outside-locator SID matched the outside DROP" || \
	bad "outside-locator SID did not match the outside DROP"

after=$(snmp6)
echo "SNMP6_BEFORE: $before"
echo "SNMP6_AFTER:  $after"

echo "=== inner-decapsulated policy control ==="
$IP netns exec r2 ip6tables -A FORWARD -p udp -d "$SERVICE" \
	-m comment --comment gaps-inner -j ACCEPT
$IP netns exec r2 ip6tables -A FORWARD -p udp -d "$SERVICE" -j DROP
$IP netns exec r2 ip6tables -Z FORWARD
run_packet "permitted inner destination delivered" src src0 "$LEFT_MAC" \
	5730 gaps-inner-ok recv "$AUTH_SID" -r "$AUTH_SID" -l 0 \
	-t "$INNER_SRC" -u "$SERVICE"
inner=$(count_filter gaps-inner FORWARD)
echo "COUNTER gaps_inner=${inner:-0}"
[ "${inner:-0}" -gt 0 ] && ok "decapsulated inner packet traversed FORWARD" || \
	bad "decapsulated inner packet did not traverse FORWARD"

dmesg_issues
result "$NAME"
