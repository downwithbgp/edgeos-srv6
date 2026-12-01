#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Read-only H3 production-invariant capture.
#
# Runs on the EdgeOS router.  It never mutates a route, rule, interface,
# namespace, module or sysctl.  The output directory contains production
# addressing and must remain private; only the normalized comparison summary
# is publication-safe.
#
# Usage: capture-invariants.sh LABEL [OUTDIR]
#   LABEL   pre, p1, checkpoint-H3-A, pre-removal, post, ...
#   OUTDIR  default /tmp/h3/private/invariants/LABEL
set -u

LABEL=${1:?usage: capture-invariants.sh LABEL [OUTDIR]}
OUT=${2:-/tmp/h3/private/invariants/$LABEL}
IP=${H3_IP:-/sbin/ip}
CANDIDATE=${H3_MODULE:-srv6_core}
VTYSH=${H3_VTYSH:-vtysh}

TIMEOUT_MODE=""
if command -v timeout >/dev/null 2>&1; then
	if timeout -t 1 sh -c 'exit 0' >/dev/null 2>&1; then
		TIMEOUT_MODE=busybox_t
	elif timeout 1 sh -c 'exit 0' >/dev/null 2>&1; then
		TIMEOUT_MODE=coreutils
	fi
fi

run() {
	if [ "$TIMEOUT_MODE" = busybox_t ]; then
		timeout -t 10 "$@"
	elif [ "$TIMEOUT_MODE" = coreutils ]; then
		timeout 10 "$@"
	else
		"$@"
	fi
}

capture() {
	file=$1
	shift
	if ! run "$@" >"$OUT/$file" 2>&1; then
		echo "UNAVAILABLE $*" >"$OUT/$file"
	fi
}

mkdir -p "$OUT" || {
	echo "H3_INVARIANTS_FAIL cannot create $OUT" >&2
	exit 1
}

# Identity and module state.
{
	uname -a 2>&1 || true
	cat /etc/version 2>/dev/null || true
	cat /proc/cmdline 2>/dev/null || true
} >"$OUT/identity"
cat /proc/sys/kernel/tainted 2>/dev/null >"$OUT/taint" || true
awk '{print $1}' /proc/modules 2>/dev/null | sort >"$OUT/modules"
cat /proc/modules 2>/dev/null >"$OUT/module_state"
sha256sum /config/config.boot 2>/dev/null >"$OUT/config_hash" || true

# Routing, policy routing and interface state.
capture routes4 "$IP" -4 route show table all
capture routes6 "$IP" -6 route show table all
capture rules4 "$IP" -4 rule
capture rules6 "$IP" -6 rule
capture links "$IP" link show
capture addrs4 "$IP" -4 addr show
capture addrs6 "$IP" -6 addr show
capture tunsrc "$IP" sr tunsrc show
{
	"$IP" netns list 2>/dev/null | awk '{print $1}' |
		grep -vE '^h3(src|mid|term|dst)$' | sort
} >"$OUT/netns" 2>/dev/null || true
{
	"$IP" netns list 2>/dev/null | awk '{print $1}' |
		grep -E '^h3(src|mid|term|dst)$' | sort
} >"$OUT/h3_netns" 2>/dev/null || true
{
	"$IP" link show 2>/dev/null |
		grep -E 'h3(s0|m0|m1|t0|t1|d0|a0|a1)' || true
} >"$OUT/h3_links" 2>/dev/null || true
{
	"$IP" -6 route show table all 2>/dev/null |
		grep -E 'encap seg6|seg6local' || true
} >"$OUT/srv6_routes" 2>/dev/null || true

# Firewall policy.  Prefer the save forms; fall back to -S.
if command -v iptables-save >/dev/null 2>&1; then
	capture firewall4 iptables-save
elif command -v iptables >/dev/null 2>&1; then
	capture firewall4 iptables -S
else
	echo "UNAVAILABLE iptables-save/iptables" >"$OUT/firewall4"
fi
if command -v ip6tables-save >/dev/null 2>&1; then
	capture firewall6 ip6tables-save
elif command -v ip6tables >/dev/null 2>&1; then
	capture firewall6 ip6tables -S
else
	echo "UNAVAILABLE ip6tables-save/ip6tables" >"$OUT/firewall6"
fi

# Control plane and VXLAN state.
if command -v "$VTYSH" >/dev/null 2>&1; then
	{
		"$VTYSH" -c 'show bgp ipv4 unicast summary' 2>&1 || true
		"$VTYSH" -c 'show bgp ipv6 unicast summary' 2>&1 || true
	} >"$OUT/bgp"
	if ! awk 'NF && $1 ~ /^[0-9A-Fa-f:.]+$/ { found = 1 } END { exit !found }' "$OUT/bgp"; then
		echo "UNAVAILABLE bgp-no-neighbor" >"$OUT/bgp"
	fi
else
	echo "UNAVAILABLE $VTYSH" >"$OUT/bgp"
fi
capture vxlan "$IP" -d link show type vxlan
{
	# shellcheck disable=SC2009  # pgrep is not guaranteed on EdgeOS
	# BusyBox `ps w` shows only tty processes; `ps -ef` shows the daemons.
	ps -ef 2>/dev/null | grep -E 'zebra|bgpd|staticd|mgmtd|watchfrr' |
		grep -v grep | awk '{print $8}' || true
} >"$OUT/frr_processes" 2>/dev/null || true

# Sysctls and resources (resources are observational, not invariants).
{
	if command -v sysctl >/dev/null 2>&1; then
		sysctl net.ipv6.conf.all.forwarding \
			net.ipv6.conf.all.seg6_enabled \
			net.ipv4.ip_forward 2>/dev/null || true
	else
		cat /proc/sys/net/ipv6/conf/all/forwarding 2>/dev/null || true
		cat /proc/sys/net/ipv6/conf/all/seg6_enabled 2>/dev/null || true
		cat /proc/sys/net/ipv4/ip_forward 2>/dev/null || true
	fi
} >"$OUT/sysctls"
{
	cat /proc/meminfo 2>/dev/null || true
	cat /proc/loadavg 2>/dev/null || true
	df -k 2>/dev/null || true
} >"$OUT/resources"

# Fail closed: a missing or unavailable invariant source is not a PASS.
missing=""
unavailable=""
nonempty="identity config_hash links sysctls bgp firewall4 firewall6 modules frr_processes"
required="identity config_hash routes4 routes6 rules4 rules6 links addrs4 addrs6 netns tunsrc sysctls firewall4 firewall6 bgp vxlan modules frr_processes"
for f in $required; do
	if [ ! -f "$OUT/$f" ]; then
		missing="$missing $f"
	elif head -n 1 "$OUT/$f" 2>/dev/null | grep -q '^UNAVAILABLE'; then
		unavailable="$unavailable $f"
	fi
done
for f in $nonempty; do
	if [ -f "$OUT/$f" ] && [ ! -s "$OUT/$f" ]; then
		unavailable="$unavailable $f-empty"
	fi
done
if [ -n "$missing" ] || [ -n "$unavailable" ]; then
	echo "H3_INVARIANTS_INCOMPLETE label=$LABEL dir=$OUT missing=$missing unavailable=$unavailable"
	exit 1
fi

# Hash the captured material without printing its content.
(
	cd "$OUT" || exit 1
	for f in identity taint modules module_state config_hash routes4 routes6 \
		rules4 rules6 links addrs4 addrs6 tunsrc netns h3_netns h3_links \
		srv6_routes firewall4 firewall6 bgp vxlan frr_processes sysctls resources; do
		[ -f "$f" ] && sha256sum "$f"
	done
) >"$OUT/SHA256SUMS" 2>/dev/null || true
if [ ! -s "$OUT/SHA256SUMS" ]; then
	echo "H3_INVARIANTS_INCOMPLETE label=$LABEL dir=$OUT missing=SHA256SUMS"
	exit 1
fi

files=$(find "$OUT" -maxdepth 1 -type f 2>/dev/null | wc -l)
echo "H3_INVARIANTS_OK label=$LABEL dir=$OUT files=$files candidate=$CANDIDATE"
