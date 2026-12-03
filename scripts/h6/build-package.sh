#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
#
# Deterministic EdgeOS package builder.  The qualified module is an external
# input; the builder verifies its exact size and SHA-256 before staging.

set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
VERSION=${EDGEOS_SRV6_VERSION:-0.1.3}
MODULE=${EDGEOS_SRV6_MODULE:-$ROOT/.work/sr-iv-b/module-mips/srv6_core.ko}
EXPECTED_SHA256=25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32
EXPECTED_SIZE=19452
OUT=${EDGEOS_SRV6_BUILD_OUT:-$ROOT/dist/h6}
MANIFEST=${EDGEOS_SRV6_MANIFEST:-$ROOT/manifests/h6/package.json}

fail()
{
    echo "H6_PACKAGE_BUILD_FAIL: $*" >&2
    exit 1
}

for tool in dpkg-deb sha256sum git find touch awk sed; do
    command -v "$tool" >/dev/null 2>&1 || fail "missing tool: $tool"
done

[ -f "$MODULE" ] || fail "qualified module not found: $MODULE"
actual_size=$(wc -c <"$MODULE" | tr -d ' ')
actual_sha=$(sha256sum "$MODULE" | awk '{print $1}')
[ "$actual_size" = "$EXPECTED_SIZE" ] ||
    fail "module size $actual_size != $EXPECTED_SIZE"
[ "$actual_sha" = "$EXPECTED_SHA256" ] ||
    fail "module hash $actual_sha != $EXPECTED_SHA256"

SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct)}
case "$SOURCE_DATE_EPOCH" in
    ''|*[!0-9]*) fail "invalid SOURCE_DATE_EPOCH" ;;
esac
export SOURCE_DATE_EPOCH

mkdir -p "$OUT" "$(dirname "$MANIFEST")"
STAGE=$(mktemp -d "$OUT/stage.XXXXXX")

# --- kernel-module package -------------------------------------------------
mkdir -p "$STAGE/kmod/lib/modules/4.14.54-UBNT/extra" "$STAGE/kmod/DEBIAN"
cp "$MODULE" "$STAGE/kmod/lib/modules/4.14.54-UBNT/extra/srv6_core.ko"
sed "s/^Version: .*/Version: $VERSION/" \
    "$ROOT/packaging/h6/kmod/DEBIAN/control" >"$STAGE/kmod/DEBIAN/control"
cp "$ROOT/packaging/h6/kmod/DEBIAN/preinst" "$STAGE/kmod/DEBIAN/preinst"
cp "$ROOT/packaging/h6/kmod/DEBIAN/postinst" "$STAGE/kmod/DEBIAN/postinst"
cp "$ROOT/packaging/h6/kmod/DEBIAN/prerm" "$STAGE/kmod/DEBIAN/prerm"
cp "$ROOT/packaging/h6/kmod/DEBIAN/postrm" "$STAGE/kmod/DEBIAN/postrm"
chmod 755 "$STAGE/kmod/DEBIAN/preinst" "$STAGE/kmod/DEBIAN/postinst" \
    "$STAGE/kmod/DEBIAN/prerm" "$STAGE/kmod/DEBIAN/postrm"

# --- configuration package -------------------------------------------------
mkdir -p "$STAGE/config/DEBIAN"
mkdir -p "$STAGE/config/opt/vyatta/sbin"
mkdir -p "$STAGE/config/opt/vyatta/share/vyatta-cfg/templates/service"
mkdir -p "$STAGE/config/opt/vyatta/share/vyatta-op/templates/show"
mkdir -p "$STAGE/config/config/scripts/commit/post-hooks.d"
mkdir -p "$STAGE/config/usr/share/doc/edgeos-srv6"
cp "$ROOT/src/h6/vyatta-srv6" "$STAGE/config/opt/vyatta/sbin/vyatta-srv6"
cp -R "$ROOT/templates/service/srv6" \
    "$STAGE/config/opt/vyatta/share/vyatta-cfg/templates/service/srv6"
cp -R "$ROOT/templates/op/show/srv6" \
    "$STAGE/config/opt/vyatta/share/vyatta-op/templates/show/srv6"
cp "$ROOT/packaging/h6/config/post-hook" \
    "$STAGE/config/config/scripts/commit/post-hooks.d/90-edgeos-srv6"
sed -e "s/^Version: .*/Version: $VERSION/" \
    -e "s/edgeos-srv6-kmod (= [^)]*)/edgeos-srv6-kmod (= $VERSION)/" \
    "$ROOT/packaging/h6/config/DEBIAN/control" \
    >"$STAGE/config/DEBIAN/control"
cp "$ROOT/packaging/h6/config/DEBIAN/preinst" "$STAGE/config/DEBIAN/preinst"
cp "$ROOT/packaging/h6/config/DEBIAN/postinst" "$STAGE/config/DEBIAN/postinst"
cp "$ROOT/packaging/h6/config/DEBIAN/prerm" "$STAGE/config/DEBIAN/prerm"
cp "$ROOT/packaging/h6/config/DEBIAN/postrm" "$STAGE/config/DEBIAN/postrm"
if [ -d "$ROOT/docs/phase-h6" ]; then
    cp "$ROOT/docs/phase-h6/"*.md "$STAGE/config/usr/share/doc/edgeos-srv6/" \
        2>/dev/null || true
fi
chmod 755 "$STAGE/config/opt/vyatta/sbin/vyatta-srv6" \
    "$STAGE/config/config/scripts/commit/post-hooks.d/90-edgeos-srv6" \
    "$STAGE/config/DEBIAN/preinst" "$STAGE/config/DEBIAN/postinst" \
    "$STAGE/config/DEBIAN/prerm" "$STAGE/config/DEBIAN/postrm"

find "$STAGE" -exec touch -d "@$SOURCE_DATE_EPOCH" {} +

KMOD_DEB="$OUT/edgeos-srv6-kmod_${VERSION}_mipsel.deb"
CONFIG_DEB="$OUT/edgeos-srv6_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group -Zgzip -z9 "$STAGE/kmod" "$KMOD_DEB" >/dev/null
dpkg-deb --build --root-owner-group -Zgzip -z9 "$STAGE/config" "$CONFIG_DEB" >/dev/null

kmod_sha=$(sha256sum "$KMOD_DEB" | awk '{print $1}')
config_sha=$(sha256sum "$CONFIG_DEB" | awk '{print $1}')
kmod_size=$(wc -c <"$KMOD_DEB" | tr -d ' ')
config_size=$(wc -c <"$CONFIG_DEB" | tr -d ' ')
commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)

cat >"$MANIFEST" <<EOF
{
  "schema_version": "1.0",
  "phase": "H6",
  "version": "$VERSION",
  "source_commit": "$commit",
  "module": {
    "name": "srv6_core.ko",
    "size": $EXPECTED_SIZE,
    "sha256": "$EXPECTED_SHA256",
    "vermagic": "4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT"
  },
  "packages": {
    "edgeos-srv6-kmod": {
      "architecture": "mipsel",
      "file": "$(basename "$KMOD_DEB")",
      "size": $kmod_size,
      "sha256": "$kmod_sha"
    },
    "edgeos-srv6": {
      "architecture": "all",
      "file": "$(basename "$CONFIG_DEB")",
      "size": $config_size,
      "sha256": "$config_sha"
    }
  },
  "source_date_epoch": $SOURCE_DATE_EPOCH
}
EOF

echo "H6_PACKAGE_BUILD_PASS"
echo "H6_PACKAGE_KMOD $KMOD_DEB $kmod_sha"
echo "H6_PACKAGE_CONFIG $CONFIG_DEB $config_sha"
echo "H6_PACKAGE_MANIFEST $MANIFEST"
