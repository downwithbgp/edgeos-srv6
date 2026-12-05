#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# H6-P2 device-local recovery. Scoped to experiment-owned state only.
#
# This script never flushes built-in chains, protocol-number routes or the
# production configuration. It removes only service srv6, the reconciler's
# recorded owned state and the two experiment packages.
set -u

WRAP=${H6P2_CONFIG_WRAPPER:-/opt/vyatta/sbin/vyatta-cfg-cmd-wrapper}
SRV6=${H6P2_RECONCILER:-/opt/vyatta/sbin/vyatta-srv6}
LOG=${H6P2_RECOVER_LOG:-/tmp/h6p2/recover.log}
DRY=${H6P2_RECOVER_DRY_RUN:-0}
rc=0

mkdir -p "$(dirname "$LOG")" 2>/dev/null || true

log()
{
	printf '%s\n' "$*" | tee -a "$LOG"
}

run_optional()
{
	log "+ $* (optional)"
	if [ "$DRY" = 1 ]; then
		return 0
	fi
	"$@" >>"$LOG" 2>&1 || log "H6P2_RECOVER_OPTIONAL_FAILED cmd=$*"
}

run()
{
	log "+ $*"
	if [ "$DRY" = 1 ]; then
		return 0
	fi
	"$@" >>"$LOG" 2>&1 || {
		log "H6P2_RECOVER_STEP_FAILED rc=$? cmd=$*"
		rc=1
	}
}

log "H6P2_RECOVER_BEGIN $(date -u +%FT%TZ) dry_run=$DRY"

# A recovery shell may inherit a stale EdgeOS configuration-session
# environment. Clear it so the wrapper starts a fresh session and the
# reconciler reads the committed active configuration.
unset CMD_WRAPPER_SESSION_ID VYATTA_EDIT_LEVEL VYATTA_CONFIG_TMP \
	VYATTA_TEMP_CONFIG_DIR VYATTA_CHANGES_ONLY_DIR

# 1. Remove only the experiment-owned configuration subtree. An absent
#    subtree is expected and not a recovery failure; the final audit below
#    decides whether owned state actually remained.
if [ -x "$WRAP" ]; then
	CMD_WRAPPER_SESSION_ID=h6p2-recover-$$
	export CMD_WRAPPER_SESSION_ID
	run_optional "$WRAP" begin
	run_optional "$WRAP" delete service srv6
	run_optional "$WRAP" commit
	run_optional "$WRAP" end
	unset CMD_WRAPPER_SESSION_ID VYATTA_EDIT_LEVEL VYATTA_CONFIG_TMP \
		VYATTA_TEMP_CONFIG_DIR VYATTA_CHANGES_ONLY_DIR
else
	log "H6P2_RECOVER_NO_CONFIG_WRAPPER"
fi

# 2. Withdraw the reconciler's exact recorded state. --source active is used
#    outside a configuration session so the committed configuration is read.
if [ -x "$SRV6" ]; then
	printf '%s\n' '{"disabled":true}' >/tmp/h6p2/recovery-disabled.json
	run "$SRV6" withdraw --config /tmp/h6p2/recovery-disabled.json \
		--source active --allow-enabled
else
	log "H6P2_RECOVER_NO_RECONCILER"
fi

# 3. Remove the experiment packages only if installed. The kmod package is
#    removed after the configuration package; module removal is left to the
#    reconciler and is never forced.
if command -v dpkg >/dev/null 2>&1; then
	for pkg in edgeos-srv6 edgeos-srv6-kmod; do
		if dpkg -s "$pkg" >/dev/null 2>&1; then
			run dpkg -r "$pkg"
		fi
	done
else
	log "H6P2_RECOVER_NO_DPKG"
fi

# 4. Remove only the H4 experiment topology (namespaces, veth/VXLAN links,
#    experiment routes and the H4_BOUNDARY/H4_INNER chains). The harness
#    refuses unknown state; it does not flush production objects.
if [ -x /tmp/h4/h4-legacy.sh ]; then
	run sh /tmp/h4/h4-legacy.sh h6p-clean
else
	log "H6P2_RECOVER_NO_H4_TOPOLOGY"
fi

# 5. Audit. Residuals are reported, never silently forced out.
if [ "$DRY" = 1 ]; then
	log "H6P2_RECOVER_DRY_RUN_DONE"
	exit 0
fi
if dpkg -l 2>/dev/null | awk '$1=="ii" && $2 ~ /^edgeos-srv6/ {found=1}
	END {exit found?0:1}'; then
	log "H6P2_RECOVER_RESIDUAL_PACKAGE"
	rc=1
fi
if grep -q '^srv6_core ' /proc/modules 2>/dev/null; then
	log "H6P2_RECOVER_RESIDUAL_MODULE"
	rc=1
fi
if ip -6 route show proto 99 2>/dev/null | grep -q .; then
	log "H6P2_RECOVER_RESIDUAL_ROUTE"
	rc=1
fi
if ip6tables -t mangle -S 2>/dev/null | grep -q 'EDGEOS-SRV6'; then
	log "H6P2_RECOVER_RESIDUAL_FIREWALL"
	rc=1
fi
if grep -q 'srv6' /config/config.boot 2>/dev/null; then
	log "H6P2_RECOVER_RESIDUAL_CONFIG_TEXT"
	rc=1
fi
log "H6P2_RECOVER_END $(date -u +%FT%TZ) rc=$rc"
exit "$rc"
