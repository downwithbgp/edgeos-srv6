#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Device-local H6-P recovery. Scoped to experiment-owned state only.
set -u

WRAP=/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper
SRV6=/opt/vyatta/sbin/vyatta-srv6
LOG=/tmp/h6p/recover.log
mkdir -p /tmp/h6p
{
	echo "H6P_RECOVER_BEGIN $(date -u +%FT%TZ)"
	if [ -x "$WRAP" ]; then
		$WRAP begin || true
		$WRAP delete service srv6 || true
		$WRAP commit || true
		$WRAP end || true
	fi
	if [ -x "$SRV6" ]; then
		$SRV6 withdraw --allow-enabled || true
	fi
	dpkg -r edgeos-srv6 edgeos-srv6-kmod || true
	if [ -x /tmp/h4/h4-legacy.sh ]; then
		sh /tmp/h4/h4-legacy.sh h6p-clean || true
	fi
	echo "H6P_RECOVER_END $(date -u +%FT%TZ)"
} >>"$LOG" 2>&1
