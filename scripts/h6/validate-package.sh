#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
#
# Validate the built H6 packages without installing them on a router.
# The package maintainer scripts use the same test-root overrides as the
# off-device reconciler.

set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
OUT=${1:-$ROOT/dist/h6}
KMOD=$(ls "$OUT"/edgeos-srv6-kmod_*.deb 2>/dev/null | head -1 || true)
CONFIG=$(ls "$OUT"/edgeos-srv6_*.deb 2>/dev/null | head -1 || true)

fail()
{
    echo "H6_PACKAGE_VALIDATE_FAIL: $*" >&2
    exit 1
}

must_fail()
{
    if "$@" >/dev/null 2>&1; then
        fail "expected failure: $*"
    fi
}

must_pass()
{
    "$@" >/dev/null 2>&1 || fail "expected pass: $*"
}

[ -n "$KMOD" ] || fail "missing kmod package in $OUT"
[ -n "$CONFIG" ] || fail "missing config package in $OUT"

TMP=$(mktemp -d)
mkdir -p "$TMP/kmod/DEBIAN" "$TMP/config/DEBIAN"
dpkg-deb -x "$KMOD" "$TMP/kmod"
dpkg-deb -e "$KMOD" "$TMP/kmod/DEBIAN"
dpkg-deb -x "$CONFIG" "$TMP/config"
dpkg-deb -e "$CONFIG" "$TMP/config/DEBIAN"

chmod 755 "$TMP/kmod/DEBIAN/preinst" "$TMP/kmod/DEBIAN/postinst" \
    "$TMP/kmod/DEBIAN/prerm" "$TMP/kmod/DEBIAN/postrm" \
    "$TMP/config/DEBIAN/preinst" "$TMP/config/DEBIAN/postinst" \
    "$TMP/config/DEBIAN/prerm" "$TMP/config/DEBIAN/postrm"

MODULE="$TMP/kmod/lib/modules/4.14.54-UBNT/extra/srv6_core.ko"
[ -f "$MODULE" ] || fail "module missing from kmod package"
[ "$(wc -c <"$MODULE" | tr -d ' ')" = "19452" ] ||
    fail "packaged module size changed"
[ "$(sha256sum "$MODULE" | awk '{print $1}')" = \
  "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32" ] ||
    fail "packaged module hash changed"

for f in opt/vyatta/sbin/vyatta-srv6 \
         opt/vyatta/share/vyatta-cfg/templates/service/srv6/node.def \
         opt/vyatta/share/vyatta-op/templates/show/srv6/node.def \
         config/scripts/commit/post-hooks.d/90-edgeos-srv6; do
    [ -e "$TMP/config/$f" ] || fail "missing config package file: $f"
done

BAD_VERSION=$TMP/version-bad
GOOD_VERSION=$TMP/version-good
BOARD=$TMP/board
EMPTY_PROC=$TMP/modules-empty
LOADED_PROC=$TMP/modules-loaded
printf '%s\n' 'not-edgeos' >"$BAD_VERSION"
printf '%s\n' 'EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407' >"$GOOD_VERSION"
printf '%s\n' 'ER-e50' >"$BOARD"
: >"$EMPTY_PROC"
printf '%s\n' 'srv6_core 11387 2 - Live 0x00000000 (O)' >"$LOADED_PROC"

# Kmod platform and module checks.
must_fail env EDGEOS_SRV6_TEST_VERSION_FILE="$BAD_VERSION" \
    EDGEOS_SRV6_TEST_UNAME=4.14.54-UBNT EDGEOS_SRV6_BOARD_FILE="$BOARD" \
    "$TMP/kmod/DEBIAN/preinst" install
must_pass env EDGEOS_SRV6_TEST_VERSION_FILE="$GOOD_VERSION" \
    EDGEOS_SRV6_TEST_UNAME=4.14.54-UBNT EDGEOS_SRV6_BOARD_FILE="$BOARD" \
    "$TMP/kmod/DEBIAN/preinst" install
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/kmod" \
    EDGEOS_SRV6_MODULE="$MODULE" "$TMP/kmod/DEBIAN/postinst" configure
must_pass env EDGEOS_SRV6_PROC_MODULES="$EMPTY_PROC" \
    "$TMP/kmod/DEBIAN/prerm" remove
must_fail env EDGEOS_SRV6_PROC_MODULES="$LOADED_PROC" \
    "$TMP/kmod/DEBIAN/prerm" remove

# The kmod postrm must not delete the new module on upgrade.
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/kmod" "$TMP/kmod/DEBIAN/postrm" upgrade
[ -f "$MODULE" ] || fail "kmod postrm upgrade removed the module"
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/kmod" "$TMP/kmod/DEBIAN/postrm" remove
[ ! -f "$MODULE" ] || fail "kmod postrm remove retained the module"

# Config package platform and no-activation checks.
must_fail env EDGEOS_SRV6_TEST_VERSION_FILE="$BAD_VERSION" \
    EDGEOS_SRV6_TEST_UNAME=4.14.54-UBNT EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    "$TMP/config/DEBIAN/preinst" install
must_pass env EDGEOS_SRV6_TEST_VERSION_FILE="$GOOD_VERSION" \
    EDGEOS_SRV6_TEST_UNAME=4.14.54-UBNT EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    "$TMP/config/DEBIAN/preinst" install
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    "$TMP/config/DEBIAN/postinst" configure

# A saved enabled subtree blocks removal; an absent one does not.
mkdir -p "$TMP/config/config"
printf '%s\n' 'service { srv6 { underlay vxlan900 } }' \
    >"$TMP/config/config/config.boot"
must_fail env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    "$TMP/config/DEBIAN/prerm" remove
rm -f "$TMP/config/config/config.boot"
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    "$TMP/config/DEBIAN/prerm" remove

# Upgrade preserves recovery state; removal preserves it; purge refuses
# while residue exists.
STATE=$TMP/config/var/lib/edgeos-srv6
mkdir -p "$STATE"
printf '%s\n' '{"config_sha":"test"}' >"$STATE/state.json"
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    EDGEOS_SRV6_STATE_DIR="$STATE" "$TMP/config/DEBIAN/postrm" upgrade
[ -f "$STATE/state.json" ] || fail "config postrm upgrade removed state"
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    EDGEOS_SRV6_STATE_DIR="$STATE" "$TMP/config/DEBIAN/postrm" remove
[ -f "$STATE/state.json" ] || fail "config postrm remove removed state"
must_fail env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    EDGEOS_SRV6_STATE_DIR="$STATE" "$TMP/config/DEBIAN/postrm" purge
rm -f "$STATE/state.json"
must_pass env EDGEOS_SRV6_TEST_ROOT="$TMP/config" \
    EDGEOS_SRV6_STATE_DIR="$STATE" "$TMP/config/DEBIAN/postrm" purge

echo "H6_PACKAGE_VALIDATE_PASS"
