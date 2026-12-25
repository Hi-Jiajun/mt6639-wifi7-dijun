#!/bin/sh
# Build a new module ZIP from pinned candidate artifacts. No installation/restart.
set -eu
[ "$#" = 5 ] || {
    echo 'usage: build_hotspot_module.sh HOSTAPD_BIN_DIR NATIVE_TETHER_DEX SOFTAP_PROFILE_DEX DELETE_IFINDEX_BIN OUTPUT_ZIP' >&2
    exit 64
}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
HOSTDIR=$(CDPATH= cd -- "$1" && pwd)
NATIVE_DEX=$2
PROFILE_DEX=$3
DELETE_IFINDEX=$4
OUT=$5
SOURCE=$ROOT/modules/mt6639-hotspot

[ -f "$HOSTDIR/hostapd" ] && [ -f "$HOSTDIR/hostapd_cli" ] || exit 66
[ -f "$NATIVE_DEX" ] && [ -f "$PROFILE_DEX" ] && [ -f "$DELETE_IFINDEX" ] || exit 66
[ ! -e "$OUT" ] || { echo 'REJECT output_exists' >&2; exit 73; }
file_sha() { sha256sum "$1" | awk '{print $1}'; }
expect() {
    actual=$(file_sha "$2")
    [ "$actual" = "$1" ] || {
        echo "REJECT sha256_mismatch path=$2 expected=$1 actual=$actual" >&2
        exit 69
    }
}
expect 80c41469c9d6086aeeb89aa48e0ccec70092ceb8cef156357b2a8c1a8a1836d5 "$HOSTDIR/hostapd"
expect 2284fbcf0f8313dfb24d485723af6c8b9ab5d41d2a2c9e8079f1041acdee1c28 "$HOSTDIR/hostapd_cli"
expect de826266991f4715b57274575c3244e3a0d43d8697cf260979569c0ab04d322c "$NATIVE_DEX"
expect d20169f8733dc3bd2813806b3deda79e84b497e40e4a0f82bb97cd585844d655 "$DELETE_IFINDEX"
expect 7ff17f05008e77535dacac13c5c2f216c664bc26403d6cbfe7da7fb9b7c04017 "$PROFILE_DEX"
expect 7488253f5f93718f196033aed6ed8b6ead27b300fd2b0a07c6318b64cb73dfca "$ROOT/tools/softap_native_config.sh"
expect baaec1e35a868bfc5993191c0e391283b20c2f0fc3f6b269ec718ca5b3dab573 "$ROOT/tools/twt_recover.sh"

PARENT=$(dirname -- "$OUT")
mkdir -p "$PARENT"
PARENT=$(CDPATH= cd -- "$PARENT" && pwd)
OUT=$PARENT/$(basename -- "$OUT")
TMP=$(mktemp -d "$PARENT/.hotspot-module.XXXXXX")
trap 'chmod -R u+w "$TMP" 2>/dev/null; rm -r "$TMP"' EXIT HUP INT TERM
mkdir "$TMP/module"
cp -R "$SOURCE"/. "$TMP/module/"
mkdir -p "$TMP/module/bin"
cp "$HOSTDIR/hostapd" "$HOSTDIR/hostapd_cli" "$TMP/module/bin/"
cp "$DELETE_IFINDEX" "$TMP/module/bin/delete_ifindex"
cp "$ROOT/tools/softap_native_once.sh" "$ROOT/tools/softap_native_config.sh" \
    "$ROOT/tools/twt_recover.sh" "$TMP/module/bin/"
cp "$ROOT/tools/softap_once.sh" "$ROOT/tools/softap_profile.sh" "$TMP/module/bin/"
cp "$NATIVE_DEX" "$TMP/module/bin/native-tether.dex"
cp "$PROFILE_DEX" "$TMP/module/bin/softap-profile.dex"
chmod 0755 "$TMP/module/customize.sh" "$TMP/module/action.sh" "$TMP/module/service.sh" \
    "$TMP/module/uninstall.sh" "$TMP/module/bin/control.sh" "$TMP/module/bin/status_snapshot.sh" \
    "$TMP/module/bin/request_worker.sh" "$TMP/module/bin/android-env.sh" \
    "$TMP/module/bin/softap_native_once.sh" "$TMP/module/bin/softap_native_config.sh" \
    "$TMP/module/bin/softap_once.sh" "$TMP/module/bin/softap_profile.sh" \
    "$TMP/module/bin/softap_24g_once.sh" \
    "$TMP/module/bin/twt_recover.sh" "$TMP/module/bin/hostapd" "$TMP/module/bin/hostapd_cli"
chmod 0755 "$TMP/module/bin/delete_ifindex"
chmod 0644 "$TMP/module/compatibility.conf" "$TMP/module/bin/native-tether.dex" "$TMP/module/bin/softap-profile.dex"

SOURCE_MANIFEST=""
if [ -f "$HOSTDIR/../SOURCE-MANIFEST.txt" ] && [ ! -L "$HOSTDIR/../SOURCE-MANIFEST.txt" ]; then
    SOURCE_MANIFEST="$HOSTDIR/../SOURCE-MANIFEST.txt"
fi
if [ -n "$SOURCE_MANIFEST" ]; then
    sh "$ROOT/tools/copy_license_bundle.sh" "$TMP/module" "$SOURCE_MANIFEST"
else
    sh "$ROOT/tools/copy_license_bundle.sh" "$TMP/module"
fi

python3 "$ROOT/tools/verify_binary_hygiene.py" \
    --scan-elf "$TMP/module/bin/hostapd" \
    --scan-elf "$TMP/module/bin/hostapd_cli" \
    --scan-elf "$TMP/module/bin/delete_ifindex"

if find "$TMP/module" -type l | grep -q .; then
    echo 'REJECT symlink_in_module' >&2
    exit 69
fi
if grep -R -n -E 'BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY|(gh[pousr]_|github_pat_)[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{24,}' \
    "$TMP/module" >/dev/null 2>&1; then
    echo 'REJECT credential_pattern_in_module' >&2
    exit 69
fi

(
    cd "$TMP/module"
    find compatibility.conf bin LICENSE THIRD_PARTY_LICENSES xposed-api -type f -print | LC_ALL=C sort | xargs sha256sum > SHA256SUMS
)
{
    echo "source_commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "hostapd=$(file_sha "$HOSTDIR/hostapd")"
    echo "hostapd_cli=$(file_sha "$HOSTDIR/hostapd_cli")"
    echo "native_tether_dex=$(file_sha "$NATIVE_DEX")"
    echo "delete_ifindex=$(file_sha "$DELETE_IFINDEX")"
    echo "softap_profile_dex=$(file_sha "$PROFILE_DEX")"
    echo "default_autostart=0"
} > "$TMP/module/ASSET-PROVENANCE.txt"

# File mtimes are part of the ZIP records. Pin them and feed a C-sorted explicit
# file list so two clean builds of the same source tree are byte-identical.
find "$TMP/module" -type f -exec touch -t 198001010000.00 {} +
(
    cd "$TMP/module"
    find . -type f -print | sed 's|^\./||' | LC_ALL=C sort |
        zip -q -X "$TMP/module.zip" -@
)
mv "$TMP/module.zip" "$OUT"
trap - EXIT HUP INT TERM
chmod -R u+w "$TMP"
rm -r "$TMP"
echo "BUILT $OUT size=$(stat -f%z "$OUT" 2>/dev/null || stat -c%s "$OUT")"
sha256sum "$OUT"
