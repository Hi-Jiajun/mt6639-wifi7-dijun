#!/bin/sh
# Copy GPL-3.0 LICENSE, THIRD_PARTY_LICENSES/, and xposed-api/NOTICE.md into a target directory.
# Verifies zero symlinks and zero host absolute path leaks (/home/, /Users/, /root/).
set -eu

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    echo 'usage: copy_license_bundle.sh TARGET_DIR [SOURCE_MANIFEST]' >&2
    exit 64
fi

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DEST=$1
MANIFEST=${2:-}

[ -f "$ROOT/LICENSE" ] && [ ! -L "$ROOT/LICENSE" ] || { echo 'REJECT missing_root_license' >&2; exit 66; }
[ -d "$ROOT/third_party/licenses" ] && [ ! -L "$ROOT/third_party/licenses" ] || {
    echo 'REJECT missing_third_party_licenses' >&2
    exit 66
}
XPOSED_NOTICE="$ROOT/modules/mt6639-ui-lsposed/build-support/xposed-api/NOTICE.md"
[ -f "$XPOSED_NOTICE" ] && [ ! -L "$XPOSED_NOTICE" ] || { echo 'REJECT missing_xposed_notice' >&2; exit 66; }

mkdir -p "$DEST/THIRD_PARTY_LICENSES" "$DEST/xposed-api"
cp "$ROOT/LICENSE" "$DEST/LICENSE"
chmod 0644 "$DEST/LICENSE"

for src in "$ROOT/third_party/licenses"/*; do
    [ -f "$src" ] && [ ! -L "$src" ] || { echo "REJECT invalid_license_entry path=$src" >&2; exit 69; }
    name=$(basename -- "$src")
    cp "$src" "$DEST/THIRD_PARTY_LICENSES/$name"
    chmod 0644 "$DEST/THIRD_PARTY_LICENSES/$name"
done

if [ -n "$MANIFEST" ]; then
    [ -f "$MANIFEST" ] && [ ! -L "$MANIFEST" ] || { echo "REJECT invalid_source_manifest path=$MANIFEST" >&2; exit 66; }
    cp "$MANIFEST" "$DEST/THIRD_PARTY_LICENSES/SOURCE-MANIFEST.txt"
    chmod 0644 "$DEST/THIRD_PARTY_LICENSES/SOURCE-MANIFEST.txt"
fi

cp "$XPOSED_NOTICE" "$DEST/xposed-api/NOTICE.md"
chmod 0644 "$DEST/xposed-api/NOTICE.md"

if find "$DEST/THIRD_PARTY_LICENSES" "$DEST/xposed-api" -type l | grep -q .; then
    echo 'REJECT symlink_in_license_bundle' >&2
    exit 69
fi

python3 "$ROOT/tools/verify_binary_hygiene.py" --scan-text "$DEST/LICENSE" \
    --scan-text "$DEST/THIRD_PARTY_LICENSES" \
    --scan-text "$DEST/xposed-api/NOTICE.md"
