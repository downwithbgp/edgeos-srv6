#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H4 legacy endpoint harness.
#
# Runs on the physical ER-X or in the Malta 4.14.54 reference guest.  It owns
# only the experimental namespaces, routes, SIDs, sysctls and the temporary
# H4_BOUNDARY/H4_INNER firewall chains.  It never loads or removes a module.
#
# Environment:
#   H4_IP            ip binary (default /sbin/ip)
#   H4_IP6TABLES     ip6tables binary (default /sbin/ip6tables)
#   H4_TOOLS         directory with udp6, tcp6, srv6sniff, sr6inject
#   H4_UNDERLAY      experimental underlay interface
#   H4_LOCAL         local underlay address
#   H4_PEER          peer underlay address (next hop)
#   H4_PEER_XFER     peer h4j0 transfer address (outer source allowlist)
#   H4_LOG_DIR       private evidence directory (default /tmp/h4)
#   H4_PREFIX        logical prefix for this endpoint (default h4)
set -u

IP=${H4_IP:-/sbin/ip}
IPT=${H4_IP6TABLES:-/sbin/ip6tables}
TOOLS=${H4_TOOLS:-/test}
UL=${H4_UNDERLAY:-eth0}
LOCAL=${H4_LOCAL:-2001:db8:9000::1}
PEER=${H4_PEER:-2001:db8:9000::2}
PEER_XFER=${H4_PEER_XFER:-2001:db8:9002:2ff::2}
LOGDIR=${H4_LOG_DIR:-/tmp/h4}
CAPDIR=$LOGDIR/caps

ERX_LOC=2001:db8:9001:100
JAYNE_LOC=2001:db8:9001:200
SID1=$ERX_LOC::1
SIDX=$ERX_LOC::2
SID3=$ERX_LOC::3
SID4=$ERX_LOC::4
SELFTEST_SID=$ERX_LOC::99
SERVICE=2001:db8:4000::/64
SVC1=2001:db8:4000::11
SVC1X=2001:db8:4000::13
SVC2=2001:db8:4000::12
DECOY=2001:db8:4000::99
SUPER=2001:db8:9001::/48
DOC=2001:db8::/32
PRIOR=$LOGDIR/prior

fail() {
	echo "H4_LEGACY_FAIL: $*" >&2
	return 1
}

note() {
	echo "H4_LEGACY: $*"
}

prior_get() {
	# prior_get PATH NAME
	[ -r "$1" ] || return 0
	mkdir -p "$PRIOR" || return 1
	cat "$1" >"$PRIOR/$2" || return 1
}

restore_prior() {
	# restore_prior PATH NAME
	[ -r "$PRIOR/$2" ] || return 0
	val=$(cat "$PRIOR/$2")
	printf '%s\n' "$val" >"$1" || { fail "restore $1"; return 1; }
	now=$(cat "$1" 2>/dev/null)
	[ "$now" = "$val" ] || { fail "restore $1 mismatch"; return 1; }
	return 0
}

veth_pair() {
	# veth_pair A B; try the grammars qualified by H3.
	a=$1
	b=$2
	$IP link add "$a" type veth peer name "$b" 2>/dev/null && return 0
	$IP link add name "$a" type veth peer name "$b" 2>/dev/null && return 0
	$IP link add "$a" type veth peer "$b" 2>/dev/null && return 0
	return 1
}

nsadd() {
	$IP netns add "$1" || fail "netns add $1"
}

nsup() {
	$IP -n "$1" link set lo up || fail "$1 lo up"
}

addr() {
	# addr NS DEV ADDR
	$IP -n "$1" -6 addr add "$3" dev "$2" || fail "addr $3 on $1/$2"
}

route() {
	# route NS TABLE-OR-"" ARGS...
	ns=$1
	table=$2
	shift 2
	if [ -n "$table" ]; then
		$IP -n "$ns" -6 route add "$@" table "$table" || \
			fail "route $ns table $table $*"
	else
		$IP -n "$ns" -6 route add "$@" || fail "route $ns $*"
	fi
}

setup_sysctls() {
	mkdir -p "$LOGDIR" "$PRIOR" "$CAPDIR" || fail "create $LOGDIR"
	prior_get /proc/sys/net/ipv6/conf/all/forwarding all_forwarding
	prior_get /proc/sys/net/ipv6/conf/all/seg6_enabled all_seg6
	prior_get /proc/sys/net/ipv6/conf/default/forwarding default_forwarding
	prior_get /proc/sys/net/ipv6/conf/default/seg6_enabled default_seg6
	prior_get "/proc/sys/net/ipv6/conf/$UL/forwarding" ul_forwarding
	prior_get "/proc/sys/net/ipv6/conf/$UL/seg6_enabled" ul_seg6
	prior_mtu=$(cat "/sys/class/net/$UL/mtu" 2>/dev/null)
	[ -n "$prior_mtu" ] && echo "$prior_mtu" >"$PRIOR/ul_mtu"
	$IP link set "$UL" up || fail "$UL up"
	$IP -6 addr replace "$LOCAL/64" dev "$UL" 2>/dev/null || \
		$IP -6 addr add "$LOCAL/64" dev "$UL" 2>/dev/null || true
	$IP link set "$UL" mtu 1430 2>/dev/null || fail "$UL mtu 1430"
	prior_tunsrc=$($IP sr tunsrc show 2>/dev/null | awk '{print $NF}' | head -1)
	[ -n "$prior_tunsrc" ] && echo "$prior_tunsrc" >"$PRIOR/tunsrc"
	if [ "${H4_SKIP_TUNSRC:-0}" != "1" ]; then
		$IP sr tunsrc set "$LOCAL" || fail "tunsrc $LOCAL"
	fi
	echo "${H4_ALL_FORWARD:-1}" >/proc/sys/net/ipv6/conf/all/forwarding || fail "all.forwarding"
	echo "${H4_ALL_SEG6:-1}" >/proc/sys/net/ipv6/conf/all/seg6_enabled || fail "all.seg6_enabled"
	echo "${H4_UL_FORWARD:-1}" >"/proc/sys/net/ipv6/conf/$UL/forwarding" || fail "$UL.forwarding"
	echo "${H4_UL_SEG6:-1}" >"/proc/sys/net/ipv6/conf/$UL/seg6_enabled" || fail "$UL.seg6_enabled"
	if [ "${H4_FAIL_SETUP_AT:-}" = "after_sysctls" ]; then
		fail "injected setup failure after_sysctls"
		return 1
	fi
}

create_topology() {
	for ns in h4e1 h4e2 h4decoy h4u; do
		nsadd "$ns" || return 1
		nsup "$ns" || return 1
	done

	veth_pair h4e1i h4e1s || fail "veth h4e1"
	veth_pair h4e2i h4e2s || fail "veth h4e2"
	veth_pair h4decoyi h4decoys || fail "veth h4decoy"
	veth_pair h4u0 h4u1 || fail "veth h4u"
	veth_pair h4a0 h4a1 || fail "veth h4a0"
	$IP link set h4a0 up || fail "h4a0 up"
	$IP link set h4a1 up || fail "h4a1 up"

	$IP link set h4e1s netns h4e1 || fail "move h4e1s"
	$IP link set h4e2s netns h4e2 || fail "move h4e2s"
	$IP link set h4decoys netns h4decoy || fail "move h4decoys"
	$IP link set h4u1 netns h4u || fail "move h4u1"

	addr h4e1 h4e1s 2001:db8:4e01::2/64 || return 1
	addr h4e1 h4e1s $SVC1/128 || return 1
	addr h4e1 h4e1s $SVC1X/128 || return 1
	addr h4e2 h4e2s 2001:db8:4e02::2/64 || return 1
	addr h4e2 h4e2s $SVC2/128 || return 1
	addr h4decoy h4decoys 2001:db8:4d00::2/64 || return 1
	addr h4decoy h4decoys $DECOY/128 || return 1
	addr h4u h4u1 2001:db8:bad::2/64 || return 1

	$IP -6 addr add 2001:db8:4e01::1/64 dev h4e1i || fail "addr h4e1i"
	$IP -6 addr add 2001:db8:4e02::1/64 dev h4e2i || fail "addr h4e2i"
	$IP -6 addr add 2001:db8:4d00::1/64 dev h4decoyi || fail "addr h4decoyi"
	$IP -6 addr add 2001:db8:bad::1/64 dev h4u0 || fail "addr h4u0"

	for dev in h4e1i h4e2i h4decoyi h4u0; do
		$IP link set "$dev" up || fail "$dev up"
	done
	for spec in "h4e1 h4e1s" "h4e2 h4e2s" "h4decoy h4decoys" "h4u h4u1"; do
		# shellcheck disable=SC2086
		set -- $spec
		$IP -n "$1" link set "$2" up || fail "$1 $2 up"
	done

	route h4e1 "" $SERVICE via 2001:db8:4e01::1 || return 1
	route h4e2 "" $SERVICE via 2001:db8:4e02::1 || return 1
	route h4u "" $ERX_LOC::/64 via 2001:db8:bad::1 || return 1
	# Respect the requested matrix values: the experiment interfaces follow
	# the global setting and the ingress interface follows H4_UL_SEG6.
	for f in /proc/sys/net/ipv6/conf/h4*/seg6_enabled; do
		[ -e "$f" ] && echo "${H4_ALL_SEG6:-1}" >"$f" 2>/dev/null || true
	done
	echo "${H4_UL_SEG6:-1}" >"/proc/sys/net/ipv6/conf/$UL/seg6_enabled" \
		2>/dev/null || true
}

install_routes() {
	# Main-table decoy and /128 encap routes to the modern service hosts.
	$IP -6 route add "$SERVICE" dev h4decoyi proto 99 || \
		fail "main decoy"
	$IP -6 route add "$SVC1/128" encap seg6 mode encap \
		segs "$JAYNE_LOC::1" dev "$UL" proto 99 || \
		fail "encap svc1"
	$IP -6 route add "$SVC2/128" encap seg6 mode encap \
		segs "$JAYNE_LOC::3" dev "$UL" proto 99 || \
		fail "encap svc2"
	$IP -6 route add 2001:db8:4000::21/128 encap seg6 mode encap \
		segs "$JAYNE_LOC::1" dev "$UL" proto 99 || \
		fail "encap j1"
	$IP -6 route add 2001:db8:4000::22/128 encap seg6 mode encap \
		segs "$JAYNE_LOC::3" dev "$UL" proto 99 || \
		fail "encap j2"
	$IP -6 route add "$JAYNE_LOC::/64" via "$PEER" dev "$UL" \
		proto 99 || fail "outer route"
	if [ "${H4_TRANSFER_ROUTE:-1}" = "1" ]; then
		$IP -6 route add 2001:db8:9002:2ff::/64 via "$PEER" dev "$UL" \
			proto 99 || fail "transfer route"
	fi

	$IP -6 route add "$SERVICE" dev h4e1i table 100 proto 99 || \
		fail "table 100"
	$IP -6 route add "$SERVICE" dev h4e2i table 101 proto 99 || \
		fail "table 101"

	$IP -6 route add "$SID1/128" encap seg6local action End.DT6 \
		table 100 dev h4a0 proto 99 || fail "SID1"
	$IP -6 route add "$SIDX/128" encap seg6local action End.X \
		nh6 "$PEER" dev "$UL" proto 99 || fail "SIDX"
	$IP -6 route add "$SID3/128" encap seg6local action End.DT6 \
		table 101 dev h4a0 proto 99 || fail "SID3"
}

install_boundary() {
	# Outer boundary: mangle PREROUTING.  The source allowlist is the peer
	# transfer address; the underlay endpoints are exempt from the catch-all.
	$IPT -t mangle -N H4_BOUNDARY || fail "H4_BOUNDARY create"
	for sid in "$SID1" "$SID3" "$SIDX" "$SID4"; do
		$IPT -t mangle -A H4_BOUNDARY -i "$UL" -s "$PEER_XFER" \
			-d "$sid/128" -m comment \
			--comment "h4-allow-$sid" -j ACCEPT || \
			fail "boundary allow $sid"
	done
	$IPT -t mangle -A H4_BOUNDARY -i "$UL" -d "$ERX_LOC::/64" \
		-m comment --comment h4-locator-drop -j DROP || \
		fail "boundary locator"
	$IPT -t mangle -A H4_BOUNDARY ! -i "$UL" -d "$ERX_LOC::/64" \
		-m comment --comment h4-untrusted-drop -j DROP || \
		fail "boundary untrusted"
	$IPT -t mangle -A H4_BOUNDARY -d "$JAYNE_LOC::/64" \
		-m comment --comment h4-remote-locator-drop -j DROP || \
		fail "boundary remote locator"
	$IPT -t mangle -A H4_BOUNDARY -d "$LOCAL/128" \
		-m comment --comment h4-underlay-local -j RETURN || \
		fail "boundary underlay local"
	$IPT -t mangle -A H4_BOUNDARY -d "$PEER/128" \
		-m comment --comment h4-underlay-peer -j RETURN || \
		fail "boundary underlay peer"
	# Service-egress policy.  The kernel's seg6 input redirect ($IP route
	# with encap seg6) encapsulates a forwarded service packet in place and
	# re-injects it, so netfilter FORWARD sees the outer SRv6 packet, not the
	# inner service packet.  The only point that sees the inner packet on the
	# service-egress path is PREROUTING, before the input redirect.
	for dev in h4e1i h4e2i h4decoyi; do
		$IPT -t mangle -A H4_BOUNDARY -i "$dev" -d "$SERVICE" -m comment \
			--comment "h4-svc-out-$dev" -j ACCEPT || \
			fail "svc egress allow $dev"
		$IPT -t mangle -A H4_BOUNDARY -i "$dev" -d ff00::/8 -m comment \
			--comment "h4-svc-mcast-$dev" -j ACCEPT || \
			fail "svc egress multicast $dev"
		$IPT -t mangle -A H4_BOUNDARY -i "$dev" -d fe80::/10 -m comment \
			--comment "h4-svc-ll-$dev" -j ACCEPT || \
			fail "svc egress link-local $dev"
		case "$dev" in
		h4e1i) link=2001:db8:4e01::/64 ;;
		h4e2i) link=2001:db8:4e02::/64 ;;
		h4decoyi) link=2001:db8:4d00::/64 ;;
		esac
		$IPT -t mangle -A H4_BOUNDARY -i "$dev" -d "$link" -m comment \
			--comment "h4-svc-link-$dev" -j ACCEPT || \
			fail "svc egress on-link $dev"
	done
	for dev in h4e1i h4e2i h4decoyi; do
		$IPT -t mangle -A H4_BOUNDARY -i "$dev" -m comment \
			--comment "h4-svc-drop-$dev" -j DROP || \
			fail "svc egress drop $dev"
	done
	$IPT -t mangle -A H4_BOUNDARY -d "$SERVICE" \
		-m comment --comment h4-service-return -j RETURN || \
		fail "boundary service return"
	# Neighbor discovery for the underlay peer is required for the transport
	# itself.  A solicitation is sent to the solicited-node multicast group,
	# not to the unicast underlay address, so the underlay RETURN rules above
	# cannot exempt it.  Scope the exemption to the underlay interface and
	# ICMPv6 Neighbor Solicitation only.
	$IPT -t mangle -A H4_BOUNDARY -i "$UL" -p ipv6-icmp \
		--icmpv6-type 135 -m comment --comment h4-nd-solicit \
		-j RETURN || fail "boundary nd solicitation"
	$IPT -t mangle -A H4_BOUNDARY -i "$UL" -s "$PEER_XFER" \
		-m comment --comment h4-source-contain -j DROP || \
		fail "boundary source containment"
	$IPT -t mangle -I PREROUTING 1 -j H4_BOUNDARY || \
		fail "boundary jump"
	save_boundary || fail "save boundary"

	# Inner boundary: filter FORWARD.  The decoy is reachable for the
	# table-less-SID self-test; the service veths may only target the
	# service prefix.
	if [ "${H4_SKIP_INNER:-0}" = "1" ]; then
		echo "H4_LEGACY: H4_INNER skipped"
		return 0
	fi
	$IPT -N H4_INNER || fail "H4_INNER create"
	$IPT -A H4_INNER -i "$UL" -d "$SERVICE" -o h4e1i -m comment \
		--comment h4-inner-svc1 -j ACCEPT || fail "inner svc1"
	$IPT -A H4_INNER -i "$UL" -d "$SERVICE" -o h4e2i -m comment \
		--comment h4-inner-svc2 -j ACCEPT || fail "inner svc2"
	$IPT -A H4_INNER -i "$UL" -d "$SERVICE" -o h4decoyi -m comment \
		--comment h4-inner-decoy -j ACCEPT || fail "inner decoy"
	$IPT -A H4_INNER -i "$UL" -d "$ERX_LOC::/64" -m comment \
		--comment h4-inner-outer -j ACCEPT || fail "inner outer"
	$IPT -A H4_INNER -i "$UL" -d "$JAYNE_LOC::/64" -m comment \
		--comment h4-inner-outer-remote -j ACCEPT || fail "inner outer remote"
	$IPT -A H4_INNER -i "$UL" -m comment --comment h4-inner-drop -j DROP || \
		fail "inner drop"
	# Service-egress policy lives in mangle PREROUTING above; FORWARD only
	# carries the post-decap inbound policy and the untrusted local inject.
	$IPT -A H4_INNER -i h4u0 -m comment --comment h4-untrusted-fwd -j DROP || \
		fail "untrusted fwd"
	$IPT -I FORWARD 1 -j H4_INNER || fail "inner jump"
	save_boundary || fail "save boundary"
}

save_boundary() {
	mkdir -p "$PRIOR" || return 1
	$IPT -t mangle -S H4_BOUNDARY >"$PRIOR/h4_boundary.rules" || return 1
	if [ "${H4_SKIP_INNER:-0}" = "1" ] || ! $IPT -S H4_INNER >/dev/null 2>&1; then
		: >"$PRIOR/h4_inner.rules"
	else
		$IPT -S H4_INNER >"$PRIOR/h4_inner.rules" || return 1
	fi
	rules_hash >"$PRIOR/h4_rules.hash" || return 1
	return 0
}

verify_boundary() {
	[ -s "$PRIOR/h4_boundary.rules" ] || { fail "saved boundary missing"; return 1; }
	[ -s "$PRIOR/h4_rules.hash" ] || { fail "saved hash missing"; return 1; }
	current=$(rules_hash) || { fail "rules hash unavailable"; return 1; }
	saved=$(cat "$PRIOR/h4_rules.hash") || { fail "saved hash unreadable"; return 1; }
	[ "$current" = "$saved" ] || { fail "boundary rule set mismatch"; return 1; }
	$IPT -t mangle -S PREROUTING 2>/dev/null | grep -q -- '-j H4_BOUNDARY' || {
		fail "boundary jump missing"; return 1;
	}
	if [ "${H4_SKIP_INNER:-0}" != "1" ]; then
		[ -s "$PRIOR/h4_inner.rules" ] || { fail "saved inner missing"; return 1; }
		$IPT -S FORWARD 2>/dev/null | grep -q -- '-j H4_INNER' || {
			fail "inner jump missing"; return 1;
		}
	fi
	$IPT -t mangle -S H4_BOUNDARY 2>/dev/null | grep -q -- 'h4-source-contain' || {
		fail "source containment missing"; return 1;
	}
	return 0
}

remove_boundary() {
	if [ ! -s "$PRIOR/h4_boundary.rules" ]; then
		if $IPT -t mangle -S H4_BOUNDARY >/dev/null 2>&1; then
			fail "boundary exists without saved rules; retaining"
			return 1
		fi
		return 0
	fi
	if [ "${H4_FAIL_BOUNDARY_SET:-0}" = "1" ]; then
		$IPT -t mangle -A H4_BOUNDARY -m comment \
			--comment h4-injected-mismatch -j DROP 2>/dev/null || true
	fi
	saved=$(cat "$PRIOR/h4_rules.hash" 2>/dev/null) || {
		fail "saved hash missing"; return 1;
	}
	current=$(rules_hash) || { fail "rules hash unavailable"; return 1; }
	[ "$current" = "$saved" ] || {
		fail "boundary rule set changed; retaining"; return 1;
	}
	$IPT -t mangle -D PREROUTING -j H4_BOUNDARY || {
		fail "boundary jump delete"; return 1;
	}
	while IFS= read -r line; do
		case "$line" in
			"-A H4_BOUNDARY "*) spec=${line#-A H4_BOUNDARY } ;;
			*) continue ;;
		esac
		spec=$(printf '%s' "$spec" | tr -d '"')
		[ -n "$spec" ] && $IPT -t mangle -D H4_BOUNDARY $spec || {
			# Restore the jump so a partially removed set is still
			# traversed; a RETAIN result must never mean "unreachable".
			$IPT -t mangle -I PREROUTING 1 -j H4_BOUNDARY 2>/dev/null || true
			fail "boundary rule delete: $spec"; return 1;
		}
	done <"$PRIOR/h4_boundary.rules"
	$IPT -t mangle -X H4_BOUNDARY || {
		$IPT -t mangle -I PREROUTING 1 -j H4_BOUNDARY 2>/dev/null || true
		fail "boundary chain delete"; return 1;
	}
	if [ -s "$PRIOR/h4_inner.rules" ]; then
		$IPT -D FORWARD -j H4_INNER || { fail "inner jump delete"; return 1; }
		while IFS= read -r line; do
			case "$line" in
				"-A H4_INNER "*) spec=${line#-A H4_INNER } ;;
				*) continue ;;
			esac
			spec=$(printf '%s' "$spec" | tr -d '"')
			[ -n "$spec" ] && $IPT -D H4_INNER $spec || {
				$IPT -I FORWARD 1 -j H4_INNER 2>/dev/null || true
				fail "inner rule delete: $spec"; return 1;
			}
		done <"$PRIOR/h4_inner.rules"
		$IPT -X H4_INNER || {
			$IPT -I FORWARD 1 -j H4_INNER 2>/dev/null || true
			fail "inner chain delete"; return 1;
		}
	fi
	return 0
}

del_route() {
	spec=$1
	table=${2:-}
	if [ -n "$table" ]; then
		$IP -6 route del "$spec" table "$table" proto 99 2>/dev/null || true
		$IP -6 route show table "$table" "$spec" proto 99 2>/dev/null |
			grep -q . && return 1
	else
		$IP -6 route del "$spec" proto 99 2>/dev/null || true
		$IP -6 route show "$spec" proto 99 2>/dev/null | grep -q . && return 1
	fi
	return 0
}

remove_service_routes() {
	if [ "${H4_FAIL_ROUTE_DEL:-0}" = "1" ]; then
		fail "injected route-removal failure"
		return 1
	fi
	rc=0
	for spec in \
		"$SID1/128" "$SIDX/128" "$SID3/128" \
		"$SELFTEST_SID/128" "2001:db8:9001:100::4/128" \
		"$SVC1/128" "$SVC2/128" \
		"2001:db8:4000::21/128" "2001:db8:4000::22/128"; do
		del_route "$spec" || { fail "route remove $spec"; rc=1; }
	done
	return "$rc"
}

verify_sids_absent() {
	rc=0
	for spec in \
		"$SID1/128" "$SIDX/128" "$SID3/128" \
		"$SELFTEST_SID/128" "2001:db8:9001:100::4/128"; do
		$IP -6 route show "$spec" proto 99 2>/dev/null | grep -q . && {
			fail "SID still present: $spec"; rc=1;
		}
	done
	return "$rc"
}

remove_remaining_routes() {
	rc=0
	for spec in "$JAYNE_LOC::/64" "2001:db8:9002:2ff::/64" "$SERVICE"; do
		del_route "$spec" || { fail "route remove $spec"; rc=1; }
	done
	del_route "$SERVICE" 100 || { fail "table 100 service route"; rc=1; }
	del_route "$SERVICE" 101 || { fail "table 101 service route"; rc=1; }
	del_route "${H4_TEST_PREFIX:-2001:db8:9000::/64}" 100 || {
		fail "table 100 test route"; rc=1;
	}
	$IP -6 route del unreachable "$SERVICE" table 102 2>/dev/null || true
	$IP -6 route show table 102 2>/dev/null | grep -q "$SERVICE" && {
		fail "table 102 route remains"; rc=1;
	}
	return "$rc"
}

cleanup_topology() {
	for ns in h4e1 h4e2 h4decoy h4u; do
		$IP netns del "$ns" 2>/dev/null || true
	done
	for dev in h4e1i h4e2i h4decoyi h4u0 h4a0; do
		$IP link del "$dev" 2>/dev/null || true
	done
}

setup() {
	setup_sysctls || return 1
	create_topology || return 1
	if [ "${H4_FAIL_SETUP_AT:-}" = "after_topology" ]; then
		fail "injected setup failure after_topology"; return 1
	fi
	install_boundary || return 1
	verify_boundary || return 1
	if [ "${H4_FAIL_SETUP_AT:-}" = "after_boundary" ]; then
		fail "injected setup failure after_boundary"; return 1
	fi
	install_routes || return 1
	if [ "${H4_FAIL_SETUP_AT:-}" = "after_routes" ]; then
		fail "injected setup failure after_routes"; return 1
	fi
	echo "H4_LEGACY_SETUP PASS"
	return 0
}

stop_processes() {
	ps 2>/dev/null | grep -E 'udp6|tcp6|srv6sniff|sr6inject|h4-legacy.sh recv' | \
		grep -v grep | awk '{print $1}' | while read -r pid; do
		[ -n "$pid" ] && kill "$pid" 2>/dev/null || true
	done
	return 0
}

restore_settings() {
	if [ "${H4_FAIL_SYSCTL_RESTORE:-0}" = "1" ]; then
		fail "injected sysctl restoration failure"
		return 1
	fi
	rc=0
	restore_prior /proc/sys/net/ipv6/conf/all/forwarding all_forwarding || rc=1
	restore_prior /proc/sys/net/ipv6/conf/all/seg6_enabled all_seg6 || rc=1
	restore_prior /proc/sys/net/ipv6/conf/default/forwarding default_forwarding || rc=1
	restore_prior /proc/sys/net/ipv6/conf/default/seg6_enabled default_seg6 || rc=1
	restore_prior "/proc/sys/net/ipv6/conf/$UL/forwarding" ul_forwarding || rc=1
	restore_prior "/proc/sys/net/ipv6/conf/$UL/seg6_enabled" ul_seg6 || rc=1
	if [ -r "$PRIOR/ul_mtu" ]; then
		mtu=$(cat "$PRIOR/ul_mtu")
		$IP link set "$UL" mtu "$mtu" 2>/dev/null || { fail "restore mtu"; rc=1; }
		now=$(cat "/sys/class/net/$UL/mtu" 2>/dev/null)
		[ "$now" = "$mtu" ] || { fail "mtu mismatch"; rc=1; }
	fi
	if [ -r "$PRIOR/tunsrc" ]; then
		prior=$(cat "$PRIOR/tunsrc")
		if $IP sr tunsrc set "$prior" 2>/dev/null; then
			now=$($IP sr tunsrc show 2>/dev/null | awk '{print $NF}' | head -1)
			[ "$now" = "$prior" ] || { fail "tunsrc mismatch"; rc=1; }
		else
			fail "tunsrc restore failed (prior=$prior)"
			rc=1
		fi
	else
		$IP sr tunsrc set :: 2>/dev/null || true
	fi
	return "$rc"
}

cleanup() {
	rc=0
	stop_processes || rc=1
	remove_service_routes || rc=1
	if [ "$rc" -ne 0 ]; then
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=route-removal"
		return 1
	fi
	verify_sids_absent || {
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=sid-present"
		return 1
	}
	remove_remaining_routes || {
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=remaining-routes"
		return 1
	}
	restore_settings || {
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=restore"
		return 1
	}
	cleanup_topology || {
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=topology"
		return 1
	}
	if $IP netns list 2>/dev/null | grep -q '^h4'; then
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=namespaces"
		return 1
	fi
	if $IP -6 route show table all 2>/dev/null | grep -q '2001:db8:9001'; then
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=routes"
		return 1
	fi
	if $IP link show 2>/dev/null | grep -qE 'h4(e1i|e2i|decoyi|u0|a0)'; then
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=links"
		return 1
	fi
	remove_boundary || {
		echo "H4_LEGACY_CLEANUP RETAIN boundary=1 reason=boundary-remove"
		return 1
	}
	if $IPT -t mangle -S H4_BOUNDARY >/dev/null 2>&1; then
		fail "H4_BOUNDARY remains"
		rc=1
	fi
	if $IPT -S H4_INNER >/dev/null 2>&1; then
		fail "H4_INNER remains"
		rc=1
	fi
	if $IPT -t mangle -S PREROUTING 2>/dev/null | grep -q 'H4_BOUNDARY'; then
		fail "boundary jump remains"
		rc=1
	fi
	if $IPT -S FORWARD 2>/dev/null | grep -q 'H4_INNER'; then
		fail "inner jump remains"
		rc=1
	fi
	if [ "$rc" -eq 0 ]; then
		echo "H4_LEGACY_CLEANUP PASS"
	else
		echo "H4_LEGACY_CLEANUP FAIL"
	fi
	return "$rc"
}

selftest_on() {
	$IPT -t mangle -I H4_BOUNDARY 1 -i "$UL" -s "$PEER_XFER" \
		-d "$SELFTEST_SID/128" -m comment --comment h4-selftest-allow \
		-j ACCEPT || fail "selftest allow"
	$IP -6 route add "$SELFTEST_SID/128" encap seg6local action End.DT6 \
		table 254 dev h4a0 proto 99 || fail "selftest SID"
	$IPT -t mangle -S H4_BOUNDARY 2>/dev/null | grep -q 'h4-selftest-allow' || {
		fail "selftest rule missing"; return 1;
	}
	$IP -6 route show table 254 2>/dev/null | grep -q "$SELFTEST_SID" || {
		fail "selftest route missing"; return 1;
	}
	echo "H4_LEGACY_SELFTEST_ON PASS"
}

selftest_off() {
	$IP -6 route del "$SELFTEST_SID/128" proto 99 2>/dev/null || true
	$IPT -t mangle -D H4_BOUNDARY -i "$UL" -s "$PEER_XFER" \
		-d "$SELFTEST_SID/128" -m comment --comment h4-selftest-allow \
		-j ACCEPT 2>/dev/null || true
	if $IPT -t mangle -S H4_BOUNDARY 2>/dev/null | grep -q 'h4-selftest-allow'; then
		fail "selftest rule remains"; return 1
	fi
	if $IP -6 route show table 254 2>/dev/null | grep -q "$SELFTEST_SID"; then
		fail "selftest route remains"; return 1
	fi
	echo "H4_LEGACY_SELFTEST_OFF PASS"
}

check() {
	rc=0
	$IP -6 route show "$SID1/128" 2>/dev/null | grep -q 'End.DT6 table 100' || {
		fail "SID1 missing"; rc=1;
	}
	$IP -6 route show "$SID3/128" 2>/dev/null | grep -q 'End.DT6 table 101' || {
		fail "SID3 missing"; rc=1;
	}
	$IP -6 route show "$SIDX/128" 2>/dev/null | grep -q 'End.X' || {
		fail "SIDX missing"; rc=1;
	}
	$IPT -t mangle -L H4_BOUNDARY -n >/dev/null 2>&1 || {
		fail "boundary chain missing"; rc=1;
	}
	if [ "${H4_SKIP_INNER:-0}" != "1" ]; then
		$IPT -L H4_INNER -n >/dev/null 2>&1 || {
			fail "inner chain missing"; rc=1;
		}
	fi
	[ "$rc" -eq 0 ] && echo "H4_LEGACY_CHECK PASS"
	return "$rc"
}

rules_hash() {
	{
		$IPT -t mangle -S H4_BOUNDARY 2>/dev/null
		$IPT -S H4_INNER 2>/dev/null
		$IPT -t mangle -S PREROUTING 2>/dev/null | grep -E '^-A PREROUTING .*H4_BOUNDARY' | head -1
		$IPT -S FORWARD 2>/dev/null | grep -E '^-A FORWARD .*H4_INNER' | head -1
	} | sha256sum | awk '{print $1}'
}

module_refs() {
	# Injected drain failure: exercise the "never force rmmod" guard without
	# leaving a real reference behind.  The drill is labelled by the caller.
	if [ "${H4_FAIL_DRAIN:-0}" = "1" ]; then
		echo "H4_MODULE_REFS 1"
		return 0
	fi
	n=$(awk '$1 == "srv6_core" {print $3}' /proc/modules 2>/dev/null)
	echo "H4_MODULE_REFS ${n:-absent}"
}

resource() {
	# Read-only resource report.  H4_RESOURCE_FAIL injects a controlled
	# disposal-environment violation; the driver/controller enforces the
	# thresholds, not this shell function.
	if [ -n "${H4_RESOURCE_FAIL:-}" ]; then
		echo "H4_RESOURCE_INJECTED ${H4_RESOURCE_FAIL}"
	fi
	mem=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo 2>/dev/null)
	root=$(df -k / 2>/dev/null | awk 'NR==2 {print $4}')
	tmp=$(df -k /tmp 2>/dev/null | awk 'NR==2 {print $4}')
	load=$(cut -d' ' -f1 /proc/loadavg 2>/dev/null)
	echo "H4_RESOURCE mem_available_kb=${mem:-unavailable} rootfs_free_kb=${root:-unavailable} tmp_free_kb=${tmp:-unavailable} load=${load:-unavailable}"
	# Memory-pressure and production-health supplement.  Read-only; the
	# driver evaluates the deltas, not this shell function.
	shmem=$(awk '/^Shmem:/ {print $2}' /proc/meminfo 2>/dev/null)
	slab=$(awk '/^Slab:/ {print $2}' /proc/meminfo 2>/dev/null)
	sunreclaim=$(awk '/^SUnreclaim:/ {print $2}' /proc/meminfo 2>/dev/null)
	oom=$(awk '/^oom_kill / {print $2}' /proc/vmstat 2>/dev/null)
	allocstall=$(awk '/^allocstall/ {s+=$2} END {print s+0}' /proc/vmstat 2>/dev/null)
	pgscan=$(awk '/^pgscan_direct/ {s+=$2} END {print s+0}' /proc/vmstat 2>/dev/null)
	pgsteal=$(awk '/^pgsteal_direct/ {s+=$2} END {print s+0}' /proc/vmstat 2>/dev/null)
	sock_tcp=$(awk '/^TCP:/ {print $3}' /proc/net/sockstat 2>/dev/null)
	sock_udp=$(awk '/^UDP:/ {print $3}' /proc/net/sockstat 2>/dev/null)
	dmesg_fail=$(dmesg 2>/dev/null | grep -Eci 'out of memory|oom-kill|page allocation failure|allocation failure')
	echo "H4_HEALTH shmem_kb=${shmem:-unavailable} slab_kb=${slab:-unavailable} sunreclaim_kb=${sunreclaim:-unavailable} oom_kill=${oom:-unavailable} allocstall=${allocstall:-unavailable} pgscan_direct=${pgscan:-unavailable} pgsteal_direct=${pgsteal:-unavailable} sock_tcp=${sock_tcp:-unavailable} sock_udp=${sock_udp:-unavailable} dmesg_fail=${dmesg_fail:-unavailable}"
	if [ -n "${H4_RESOURCE_FAIL:-}" ]; then
		return 1
	fi
	return 0
}

counter() {
	# counter mangle|filter CHAIN COMMENT
	table=$1
	chain=$2
	comment=$3
	if [ "$table" = mangle ]; then
		count=$($IPT -t mangle -L "$chain" -v -n 2>/dev/null |
			awk -v c="$comment" 'index($0, c) {print $1; exit}')
	else
		count=$($IPT -L "$chain" -v -n 2>/dev/null |
			awk -v c="$comment" 'index($0, c) {print $1; exit}')
	fi
	echo "H4_COUNTER ${count:-0}"
}

start_sniff() {
	# start_sniff NAME IFACE MARKER TIMEOUT [COUNT]
	name=$1
	iface=$2
	marker=$3
	tmo=$4
	count=${5:-1}
	mkdir -p "$CAPDIR" || return 1
	$TOOLS/srv6sniff -i "$iface" -m "$marker" -t "$tmo" -c "$count" \
		>"$CAPDIR/$name.cap" 2>&1 &
	echo $!
}

show_cap() {
	cat "$CAPDIR/$1.cap" 2>/dev/null
}

ping6_cmd() {
	# ping6_cmd IFACE DEST [COUNT] [BOUND]
	# Uses the absolute EdgeOS binary and the qualified external timeout;
	# the root shell's Vyatta ping6 alias rejects -W.
	iface=$1
	dest=$2
	count=${3:-3}
	bound=${4:-10}
	"$TOOLS/h4-ping6" "$iface" "$dest" "$count" "$bound"
}

send() {
	# send NS DEST PORT MARKER [BYTES]
	ns=$1
	dest=$2
	port=$3
	marker=$4
	bytes=${5:-}
	if [ -n "$bytes" ]; then
		$IP netns exec "$ns" "$TOOLS/udp6" send "$dest" "$port" "$marker" "$bytes"
	else
		$IP netns exec "$ns" "$TOOLS/udp6" send "$dest" "$port" "$marker"
	fi
}

recv() {
	# recv NS PORT TIMEOUT
	ns=$1
	port=$2
	tmo=$3
	$IP netns exec "$ns" "$TOOLS/udp6" recv "$port" "$tmo"
}

recv_bg() {
	# recv_bg ID NS PORT TIMEOUT
	# Readiness-gated receiver.  READY is published only after the port
	# appears in the target namespace's UDP6 socket table.  The child's exit
	# status is recorded separately, and a watchdog bounds the lifetime.
	id=$1
	ns=$2
	port=$3
	tmo=$4
	base=$LOGDIR/recv/$id
	mkdir -p "$LOGDIR/recv" || return 1
	# IDs are unique, so a receiver record is never reused.
	$IP netns exec "$ns" "$TOOLS/udp6" recv "$port" "$tmo" \
		>"$base.out" 2>&1 &
	recv_child=$!
	(
		sleep $((tmo + 8))
		echo "LIFETIME_EXCEEDED port=$port" >"$base.limit"
		kill "$recv_child" 2>/dev/null
	) &
	watchdog=$!
	hex=$(printf '%04X' "$port")
	i=0
	while [ "$i" -lt 12 ]; do
		if $IP netns exec "$ns" /bin/grep -qi ":$hex " \
			/proc/net/udp6 2>/dev/null; then
			echo "READY port=$port" >"$base.ready"
			break
		fi
		sleep 1
		i=$((i + 1))
	done
	if [ ! -f "$base.ready" ]; then
		echo "STARTUP_TIMEOUT port=$port" >"$base.ready"
	fi
	wait "$recv_child"
	echo "EXIT $?" >"$base.status"
	kill "$watchdog" 2>/dev/null
	wait "$watchdog" 2>/dev/null
}

recv_state() {
	# recv_state ID
	# Emit the receiver records with explicit delimiters so the caller can
	# distinguish an absent record from an empty one.
	id=$1
	base=$LOGDIR/recv/$id
	echo "H4RECV_BEGIN $id"
	for part in ready out status limit; do
		echo "H4RECV_SECTION $part"
		if [ -f "$base.$part" ]; then
			cat "$base.$part"
		else
			echo "__ABSENT__"
		fi
	done
	echo "H4RECV_END $id"
}

send_mtu() {
	# send_mtu NS DEST PORT MARKER BYTES MTU
	ns=$1
	dest=$2
	port=$3
	marker=$4
	bytes=$5
	mtu=$6
	$IP netns exec "$ns" sh -c \
		"UDP6_MTU='$mtu' UDP6_DF=1 exec '$TOOLS/udp6' send '$dest' '$port' '$marker' '$bytes'"
}

tcp_server() {
	# tcp_server NS PORT TIMEOUT
	$IP netns exec "$1" "$TOOLS/tcp6" server "$2" "$3"
}

tcp_client() {
	# tcp_client NS DEST PORT MARKER
	$IP netns exec "$1" "$TOOLS/tcp6" client "$2" "$3" "$4"
}

inject() {
	# inject NS IFACE ARGS...
	ns=$1
	iface=$2
	shift 2
	$IP netns exec "$ns" "$TOOLS/sr6inject" -i "$iface" "$@"
}

set_mtu() {
	# set_mtu DEV MTU
	$IP link set "$1" mtu "$2" || fail "set mtu $1 $2"
}

add_unreachable_sid() {
	$IP -6 route add "$SID4/128" encap seg6local \
		action End.DT6 table 102 dev h4a0 proto 99 || \
		fail "unreachable SID"
	$IP -6 route add unreachable "$SERVICE" table 102 proto 99 || \
		fail "unreachable table"
	echo "H4_LEGACY_UNREACH PASS"
}

del_unreachable_sid() {
	$IP -6 route del "$SID4/128" proto 99 2>/dev/null || true
	$IP -6 route del unreachable "$SERVICE" table 102 2>/dev/null || true
	echo "H4_LEGACY_UNREACH_OFF PASS"
}

case "${1:-}" in
setup) setup ;;
cleanup) cleanup ;;
h6p-prep) setup_sysctls || return 1; create_topology || return 1; echo H6P_TOPOLOGY_PASS ;;
h6p-clean) cleanup_topology || return 1; restore_settings || return 1; echo H6P_TOPOLOGY_CLEAN ;;
check) check ;;
debug)
	echo H4_DEBUG_ROUTES
	$IP -6 route show 2>/dev/null | grep -E '2001:db8:9001|2001:db8:4000' | head -40
	echo H4_DEBUG_TABLE100
	$IP -6 route show table 100 2>/dev/null
	echo H4_DEBUG_TABLE101
	$IP -6 route show table 101 2>/dev/null
	echo H4_DEBUG_MANGLE
	$IPT -t mangle -S H4_BOUNDARY 2>&1
	echo H4_DEBUG_FILTER
	$IPT -S H4_INNER 2>&1
	echo H4_DEBUG_TUNSRC
	$IP sr tunsrc show 2>/dev/null
	echo H4_DEBUG_SYSCTL
	cat /proc/sys/net/ipv6/conf/all/seg6_enabled 2>/dev/null
	cat "/proc/sys/net/ipv6/conf/$UL/seg6_enabled" 2>/dev/null
	echo H4_DEBUG_DONE
	;;
selftest-on) selftest_on ;;
selftest-off) selftest_off ;;
rules-hash) rules_hash ;;
module-refs) module_refs ;;
counter) shift; counter "$@" ;;
counter-mangle) shift; counter mangle "$@" ;;
counter-filter) shift; counter filter "$@" ;;
sniff) shift; start_sniff "$@" ;;
show-cap) shift; show_cap "$@" ;;
ping6) shift; ping6_cmd "$@" ;;
resource) resource ;;
send) shift; send "$@" ;;
recv) shift; recv "$@" ;;
recv-bg) shift; recv_bg "$@" ;;
recv-state) shift; recv_state "$@" ;;
send-mtu) shift; send_mtu "$@" ;;
tcp-server) shift; tcp_server "$@" ;;
tcp-client) shift; tcp_client "$@" ;;
inject) shift; inject "$@" ;;
set-mtu) shift; set_mtu "$@" ;;
unreach-on) add_unreachable_sid ;;
unreach-off) del_unreachable_sid ;;
*)
	echo "usage: $0 {setup|cleanup|h6p-prep|h6p-clean|check|selftest-on|selftest-off|rules-hash|module-refs|counter|resource|sniff|show-cap|ping6|send|recv|recv-bg|recv-state|send-mtu|tcp-server|tcp-client|inject|set-mtu|unreach-on|unreach-off}" >&2
	exit 2
	;;
esac
