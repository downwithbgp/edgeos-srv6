#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Reproduce the Phase SR-I evidence chain off-device.
#
# Required environment:
#   SR_I_KERNEL_TREE   prepared 4.14.54-UBNT kernel tree with Module.symvers,
#                      scripts/mod/modpost and net/ipv6/ipv6.ko
# Optional:
#   SR_I_GPL_ARCHIVE   local GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2
#   SR_I_WORKDIR       work directory (default $REPO_ROOT/.work)
#   SR_I_CROSS_IMAGE   cross container (default lochnair/debian-crossenv:mipsel)
set -euo pipefail
# shellcheck disable=SC1091
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

: "${SR_I_KERNEL_TREE:?set SR_I_KERNEL_TREE to the prepared 4.14.54-UBNT tree}"
require_file "$SR_I_KERNEL_TREE/Module.symvers"
require_file "$SR_I_KERNEL_TREE/net/ipv6/ipv6.ko"
require_cmd mipsel-linux-gnu-nm
require_cmd python3

note "1/5 fetch artifacts"
"$SCRIPT_DIR/fetch-artifacts.sh"

note "2/5 extract artifacts"
"$SCRIPT_DIR/extract-artifacts.sh"

note "3/5 verify provenance"
if [ -z "${SR_I_STOCK_VMLINUX_TMP:-}" ] && [ -f "$SR_I_EXTRACTED/firmware/vmlinux.tmp" ]; then
	SR_I_STOCK_VMLINUX_TMP="$SR_I_EXTRACTED/firmware/vmlinux.tmp"
fi
if [ -z "${SR_I_REBUILT_VMLINUX:-}" ] && [ -f "$SR_I_KERNEL_TREE/vmlinux" ]; then
	SR_I_REBUILT_VMLINUX="$SR_I_KERNEL_TREE/vmlinux"
fi
export SR_I_STOCK_VMLINUX_TMP="${SR_I_STOCK_VMLINUX_TMP:-}"
export SR_I_REBUILT_VMLINUX="${SR_I_REBUILT_VMLINUX:-}"
"$SCRIPT_DIR/verify-provenance.sh"

note "4/5 build probes"
"$SCRIPT_DIR/build-probe.sh"

note "5/5 classify probe imports"
PROBE_KO="$SR_I_WORKDIR/probe/shimmed/srv6_probe.ko"
require_file "$PROBE_KO"
mipsel-linux-gnu-nm -u "$PROBE_KO" > "$SR_I_REPORTS/probe-shimmed.nm"
python3 "$SCRIPT_DIR/classify-probe.py" \
	--symvers "$SR_I_KERNEL_TREE/Module.symvers" \
	--stock-exports "$SR_I_REPORTS/stock-ipv6-exports.txt" \
	--vmlinux-exports "$SR_I_REPORTS/vmlinux-exports.txt" \
	--nm-output "$SR_I_REPORTS/probe-shimmed.nm" \
	--out "$SR_I_REPORTS/probe-imports.csv"

note "done; reports in $SR_I_REPORTS"
