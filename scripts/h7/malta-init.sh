#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Malta H7 guest init: load the frozen-dataplane module build and the
# netfilter stack, then run an embedded scenario (if any) or an interactive
# console.  No physical hardware is touched.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/opt/vyatta/sbin
export LD_LIBRARY_PATH=/lib:/usr/lib:/usr/lib/mipsel-linux-gnu:/usr/lib/edgeos-frr/10.7.1/lib
mount -t proc proc /proc 2>/dev/null
mount -t sysfs sysfs /sys 2>/dev/null
mount -t devtmpfs devtmpfs /dev 2>/dev/null
mkdir -p /run/edgeos-frr/frr /run/edgeos-frr/lib/frr /var/lib/edgeos-srv6 /var/log /tmp

echo "MALTA_H7_BOOT $(uname -a)"

insmod /lib/modules/ipv6.ko 2>/tmp/ipv6.err || echo "INSMOD_FAIL ipv6: $(cat /tmp/ipv6.err)"
for m in x_tables ip6_tables ip6table_mangle ip6table_filter ip6table_raw \
	nf_reject_ipv6 ip6t_REJECT ip6t_rt ip6t_ipv6header ip6t_hbh ip6t_frag xt_limit \
	xt_comment srv6_core; do
	insmod "/lib/modules/$m.ko" 2>>/tmp/mod.err || echo "INSMOD_FAIL $m: $(tail -1 /tmp/mod.err)"
done
insmod /lib/modules/dummy.ko numdummies=0 2>/tmp/dummy.err || echo "INSMOD_FAIL dummy: $(cat /tmp/dummy.err)"
ip link set lo up
ip link set eth0 up 2>/dev/null || true

echo "MALTA_H7_SETUP mod_loaded=$(grep -c '^srv6_core' /proc/modules) perl=$(perl -e 'print 1' 2>&1)"

if [ -f /scenario.sh ]; then
	echo "MALTA_H7_SCENARIO_BEGIN"
	. /scenario.sh
	RC=$?
	echo "MALTA_H7_SCENARIO_END rc=$RC"
	poweroff -f
fi

echo "MALTA_H7_INTERACTIVE_READY"
exec sh -i </dev/console >/dev/console 2>&1
