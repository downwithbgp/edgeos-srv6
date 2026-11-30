#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Build the baseline and shimmed out-of-tree SRv6 data-plane probes against
# the reconstructed vendor kernel tree.  Never loads the module.
set -euo pipefail
# shellcheck disable=SC1091
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

: "${SR_I_KERNEL_TREE:?set SR_I_KERNEL_TREE to the prepared 4.14.54-UBNT tree}"
require_file "$SR_I_KERNEL_TREE/Module.symvers"
require_file "$SR_I_KERNEL_TREE/scripts/mod/modpost"
require_cmd docker
require_cmd mipsel-linux-gnu-nm
ensure_dir "$SR_I_REPORTS"

PROBE_SRC="$REPO_ROOT/research/probes/sr6-module"
BUILD_ROOT="$SR_I_WORKDIR/probe"

build_baseline() {
	local dir="$BUILD_ROOT/baseline"
	rm -rf "$dir"
	mkdir -p "$dir"
	cp "$SR_I_KERNEL_TREE/net/ipv6/seg6_iptunnel.c" "$dir/"
	cp "$SR_I_KERNEL_TREE/net/ipv6/seg6_local.c" "$dir/"
	cat > "$dir/Makefile" <<'EOF'
obj-m += baseline.o
baseline-y := seg6_iptunnel.o seg6_local.o
EOF
	note "baseline build"
	run_cross "$dir" "make -C '$SR_I_KERNEL_TREE' M='$dir' ARCH=mips CROSS_COMPILE=mipsel-linux-gnu- modules" \
		> "$SR_I_REPORTS/probe-baseline.log" 2>&1 || true
	cat "$SR_I_REPORTS/probe-baseline.log"
	grep -q 'WARNING: "seg6_validate_srh"' "$SR_I_REPORTS/probe-baseline.log" \
		|| die "baseline did not report the expected seg6_validate_srh warning"
	grep -q 'WARNING: "ip6_route_input"' "$SR_I_REPORTS/probe-baseline.log" \
		|| die "baseline did not report the expected ip6_route_input warning"
	[ -f "$dir/baseline.ko" ] || die "baseline.ko not produced"
	note "baseline: 2 expected unresolved symbols, module built"
}

build_shimmed() {
	local dir="$BUILD_ROOT/shimmed"
	rm -rf "$dir"
	mkdir -p "$dir"
	cp "$PROBE_SRC/Makefile" "$PROBE_SRC/compat.c" "$PROBE_SRC/compat.h" "$PROBE_SRC/init.c" "$dir/"
	cp "$SR_I_KERNEL_TREE/net/ipv6/seg6_iptunnel.c" "$dir/"
	cp "$SR_I_KERNEL_TREE/net/ipv6/seg6_local.c" "$dir/"
	# Add the local declarations and redirect the two non-exported calls.
	sed -i '1i #include "compat.h"' "$dir/seg6_iptunnel.c" "$dir/seg6_local.c"
	sed -i 's/ip6_route_input(skb)/srv6_route_input(skb)/' "$dir/seg6_iptunnel.c"
	sed -i 's/seg6_validate_srh(/srv6_validate_srh(/g' "$dir/seg6_iptunnel.c" "$dir/seg6_local.c"

	note "shimmed build"
	run_cross "$dir" "make -C '$SR_I_KERNEL_TREE' M='$dir' ARCH=mips CROSS_COMPILE=mipsel-linux-gnu- modules" \
		> "$SR_I_REPORTS/probe-shimmed.log" 2>&1
	cat "$SR_I_REPORTS/probe-shimmed.log"
	if grep -q 'WARNING:' "$SR_I_REPORTS/probe-shimmed.log"; then
		die "shimmed build still has modpost warnings"
	fi
	[ -f "$dir/srv6_probe.ko" ] || die "srv6_probe.ko not produced"
	local imports
	imports="$(mipsel-linux-gnu-nm -u "$dir/srv6_probe.ko" 2>/dev/null | grep -c ' U ' || true)"
	[ "$imports" -eq 39 ] || die "expected 39 exports-resolved imports, got $imports"
	note "shimmed: $imports undefined imports (all exported)"
	modinfo "$dir/srv6_probe.ko" | grep -v '^filename:' || true
}

build_baseline
build_shimmed
note "probe logs in $SR_I_REPORTS"
