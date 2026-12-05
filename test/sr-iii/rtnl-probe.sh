#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Compare the 4.14 loopback route promotion with the MIPS probe.
set -u
IP=/sbin/ip
echo "=== RTM_NEWROUTE via lo ==="
/test/rtnlprobe add lo 100 2001:db8:ffff::10
$IP -6 route show table 100
echo "=== RTM_NEWROUTE via veth ==="
$IP link add v0 type veth peer name v1
$IP link set v0 up
$IP link set v1 up
$IP -6 addr add 2001:db8:aa::1/64 dev v0
/test/rtnlprobe add v0 100 2001:db8:ffff::12
$IP -6 route show table 100
echo "SRIII_RTNL_PROBE_DONE"
