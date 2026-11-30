#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Verify the stock ipv6.ko against the GPL rebuild and the upstream source.
# Writes a report and two export lists used by classify-probe.py.
set -euo pipefail
# shellcheck disable=SC1091
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

require_cmd mipsel-linux-gnu-objcopy
require_cmd mipsel-linux-gnu-nm
require_cmd mipsel-linux-gnu-readelf
require_cmd sha256sum
require_cmd modinfo
require_cmd xz
require_cmd python3
ensure_dir "$SR_I_REPORTS"

STOCK_ROOTFS="${SR_I_STOCK_ROOTFS:-$SR_I_EXTRACTED/firmware/rootfs}"
STOCK="$STOCK_ROOTFS/lib/modules/4.14.54-UBNT/kernel/net/ipv6/ipv6.ko"
REBUILT="${SR_I_REBUILT_IPV6_KO:-${SR_I_KERNEL_TREE:-}/net/ipv6/ipv6.ko}"
UPSTREAM="${SR_I_UPSTREAM_DIR:-$SR_I_EXTRACTED/upstream/linux-4.14.54}"
GPL_KERNEL="${SR_I_GPL_KERNEL_DIR:-$SR_I_EXTRACTED/gpl-kernel/kernel}"

require_file "$STOCK"
require_file "$REBUILT"

REPORT="$SR_I_REPORTS/provenance.txt"
STOCK_EXPORTS="$SR_I_REPORTS/stock-ipv6-exports.txt"
VMLINUX_EXPORTS="$SR_I_REPORTS/vmlinux-exports.txt"

exec > >(tee "$REPORT") 2>&1

echo "# SR-I provenance verification"
echo "# stock:   $STOCK"
echo "# rebuilt: $REBUILT"
echo

echo "## hashes"
sha256sum "$STOCK" "$REBUILT"
echo

echo "## sizes"
stat -c '%s %n' "$STOCK" "$REBUILT"
echo

echo "## section hashes"
sections=".text .rodata .data .init.text .modinfo __ksymtab __ksymtab_strings"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
for s in $sections; do
	mipsel-linux-gnu-objcopy -O binary --only-section="$s" "$STOCK" "$tmp/stock$s"
	mipsel-linux-gnu-objcopy -O binary --only-section="$s" "$REBUILT" "$tmp/rebuilt$s"
	printf '%-20s %s %s\n' "$s" \
		"$(sha256_of "$tmp/stock$s")" \
		"$(sha256_of "$tmp/rebuilt$s")"
done
echo

echo "## modinfo"
modinfo "$STOCK" | grep -v '^filename:' > "$tmp/stock.modinfo" || true
modinfo "$REBUILT" | grep -v '^filename:' > "$tmp/rebuilt.modinfo" || true
if diff -u "$tmp/stock.modinfo" "$tmp/rebuilt.modinfo"; then echo "modinfo: identical"; fi
echo

echo "## symbol table"
mipsel-linux-gnu-readelf -sW "$STOCK" > "$tmp/stock.syms"
mipsel-linux-gnu-readelf -sW "$REBUILT" > "$tmp/rebuilt.syms"
echo "stock entries:   $(grep -c '^ *[0-9]' "$tmp/stock.syms")"
echo "rebuilt entries: $(grep -c '^ *[0-9]' "$tmp/rebuilt.syms")"
tail -n +4 "$tmp/stock.syms" | sed -E 's/^ *[0-9]+: //' | sort > "$tmp/stock.records"
tail -n +4 "$tmp/rebuilt.syms" | sed -E 's/^ *[0-9]+: //' | sort > "$tmp/rebuilt.records"
if diff -q "$tmp/stock.records" "$tmp/rebuilt.records" >/dev/null; then
	echo "non-section+section symbol record sets: identical"
else
	echo "symbol record sets differ:"
	diff -u "$tmp/stock.records" "$tmp/rebuilt.records" | head -40 || true
fi
echo

echo "## whole-file difference"
if cmp -s "$STOCK" "$REBUILT"; then
	echo "whole file: identical"
else
	echo "whole file: differs"
	cmp -l "$STOCK" "$REBUILT" | wc -l || true
	cmp -l "$STOCK" "$REBUILT" | head -5 || true
fi
echo

echo "## stock ipv6.ko exports"
mipsel-linux-gnu-objcopy -O binary --only-section=__ksymtab_strings "$STOCK" "$tmp/stock.ksymstr"
tr '\0' '\n' < "$tmp/stock.ksymstr" | sed '/^$/d' | sort > "$STOCK_EXPORTS"
echo "export count: $(wc -l < "$STOCK_EXPORTS")"
echo

echo "## SRv6 source identity"
for f in net/ipv6/seg6.c net/ipv6/seg6_iptunnel.c net/ipv6/seg6_local.c net/ipv6/seg6_hmac.c \
         net/core/lwtunnel.c include/net/lwtunnel.h include/net/seg6.h \
         include/uapi/linux/seg6_local.h; do
	if [ -f "$UPSTREAM/$f" ] && [ -f "$GPL_KERNEL/$f" ]; then
		if diff -q "$UPSTREAM/$f" "$GPL_KERNEL/$f" >/dev/null; then
			echo "identical: $f"
		else
			echo "DIFFERS:   $f"
		fi
	fi
done
echo

echo "## vmlinux export blob (optional)"
if [ -n "${SR_I_STOCK_VMLINUX_TMP:-}" ] && [ -n "${SR_I_REBUILT_VMLINUX:-}" ]; then
	require_file "$SR_I_STOCK_VMLINUX_TMP"
	require_file "$SR_I_REBUILT_VMLINUX"
	dd if="$SR_I_STOCK_VMLINUX_TMP" bs=64 skip=1 of="$tmp/vmlinux.lzma" status=none
	xz --format=lzma -dc "$tmp/vmlinux.lzma" > "$tmp/vmlinux.stock"
	mipsel-linux-gnu-objcopy -O binary --only-section=__ksymtab_strings \
		"$SR_I_REBUILT_VMLINUX" "$tmp/vmlinux.ksymstr"
	tr '\0' '\n' < "$tmp/vmlinux.ksymstr" | sed '/^$/d' | sort > "$VMLINUX_EXPORTS"
	echo "export count: $(wc -l < "$VMLINUX_EXPORTS")"
	echo "blob sha256: $(sha256_of "$tmp/vmlinux.ksymstr")"
	python3 "$SCRIPT_DIR/find_blob.py" "$tmp/vmlinux.ksymstr" "$tmp/vmlinux.stock"
else
	echo "skipped (set SR_I_STOCK_VMLINUX_TMP and SR_I_REBUILT_VMLINUX)"
fi

echo
echo "report: $REPORT"
