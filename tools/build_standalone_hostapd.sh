#!/bin/sh
# Build in a new source copy only. Never installs/restarts any device service.
# Enforces prefix-map path sanitization, strip --strip-unneeded, LGPL-2.1 relink archive export,
# third-party license bundling, and automated zero-debug / zero-host-path hygiene gates.
set -eu
[ "$#" = 5 ] || { echo 'usage: build_standalone_hostapd.sh HOSTAPD_SOURCE LIBNL_SOURCE STAGING TOOLCHAIN NEW_OUTPUT' >&2; exit 64; }
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SRC=$(CDPATH= cd -- "$1" && pwd)
NL_SRC=$(CDPATH= cd -- "$2" && pwd)
STAGING=$(CDPATH= cd -- "$3" && pwd)
TC=$(CDPATH= cd -- "$4" && pwd)
OUT=$5
[ -f "$SRC/hostapd/Makefile" ] && [ -f "$SRC/src/ap/ieee802_11_eht.c" ] || exit 66
[ ! -e "$OUT" ] || { echo 'REJECT output_exists' >&2; exit 73; }
CC="$TC/bin/aarch64-openwrt-linux-musl-gcc"
if [ ! -x "$CC" ]; then
    set -- "$TC"/bin/aarch64-*-gcc
    [ "$#" = 1 ] && [ -x "$1" ] || { echo 'REJECT ambiguous_or_missing_compiler' >&2; exit 69; }
    CC=$1
fi
PREFIX=${CC%-gcc}
STRIP_BIN=${MT6639_STRIP:-}
if [ -z "$STRIP_BIN" ]; then
    if [ -x "$PREFIX-strip" ]; then
        STRIP_BIN="$PREFIX-strip"
    elif command -v llvm-strip >/dev/null 2>&1; then
        STRIP_BIN=$(command -v llvm-strip)
    elif command -v strip >/dev/null 2>&1; then
        STRIP_BIN=$(command -v strip)
    else
        echo 'REJECT strip_tool_missing' >&2
        exit 69
    fi
fi
READELF_BIN=${MT6639_READELF:-}
if [ -z "$READELF_BIN" ]; then
    if [ -x "$PREFIX-readelf" ]; then
        READELF_BIN="$PREFIX-readelf"
    elif command -v readelf >/dev/null 2>&1; then
        READELF_BIN=$(command -v readelf)
    else
        echo 'REJECT readelf_tool_missing' >&2
        exit 69
    fi
fi
[ -f "$NL_SRC/CMakeLists.txt" ] && [ -f "$STAGING/usr/lib/libcrypto.a" ] &&
    [ -f "$STAGING/usr/lib/libssl.a" ] || { echo 'REJECT static_libraries_missing' >&2; exit 66; }
mkdir -p "$OUT"
OUT=$(CDPATH= cd -- "$OUT" && pwd)
for p in "$ROOT" "$SRC" "$NL_SRC" "$STAGING" "$TC" "$OUT"; do
    case "$p" in
        *[[:space:]]*) echo "REJECT whitespace_in_build_path=$p" >&2; exit 64 ;;
    esac
done

# Strip build-host absolute prefixes from DWARF, __FILE__, and macro expansions (including CMake libnl-tiny).
# GCC applies -f*-prefix-map with last-match-wins semantics: broad $HOME must precede specific paths ($OUT last).
add_prefix_maps() {
    printf -- '-ffile-prefix-map=%s=%s -fdebug-prefix-map=%s=%s -fmacro-prefix-map=%s=%s' \
        "$1" "$2" "$1" "$2" "$1" "$2"
}
PREFIX_MAP_FLAGS=""
if [ -n "${HOME:-}" ] && [ "$HOME" != "/" ]; then
    case "$HOME" in
        *[[:space:]]*) ;;
        *) PREFIX_MAP_FLAGS="$(add_prefix_maps "$HOME" 'build-home') " ;;
    esac
fi
PREFIX_MAP_FLAGS="${PREFIX_MAP_FLAGS}$(add_prefix_maps "$ROOT" repo) $(add_prefix_maps "$TC" toolchain) $(add_prefix_maps "$STAGING" staging) $(add_prefix_maps "$NL_SRC" libnl-tiny-src) $(add_prefix_maps "$SRC" hostapd-src) $(add_prefix_maps "$OUT" .)"

# Explicitly dereference only inside our fresh output; shared build trees stay read-only.
cp -RL "$SRC" "$OUT/src"
cp -RL "$NL_SRC" "$OUT/libnl-src"
cp "$ROOT/native/hostapd/standalone.config" "$OUT/src/hostapd/.config"

sha_only() { sha256sum "$1" | awk '{print $1}'; }
sanitize_text() {
    python3 -c '
import os, sys
repls = [
    (sys.argv[1], "<BUILD_OUT>"),
    (sys.argv[2], "<HOSTAPD_SOURCE>"),
    (sys.argv[3], "<LIBNL_TINY_SOURCE>"),
    (sys.argv[4], "<STAGING>"),
    (sys.argv[5], "<TOOLCHAIN>"),
    (sys.argv[6], "<REPO_ROOT>"),
]
home = os.environ.get("HOME", "").strip()
if len(home) >= 3 and home != "/":
    repls.append((home, "<HOME>"))
text = sys.stdin.read()
for src, dst in sorted(repls, key=lambda pair: -len(pair[0])):
    text = text.replace(src, dst)
sys.stdout.write(text)
' "$OUT" "$SRC" "$NL_SRC" "$STAGING" "$TC" "$ROOT"
}

{
    echo "source=<HOSTAPD_SOURCE>"
    echo "libnl_tiny_source=<LIBNL_TINY_SOURCE>"
    echo "staging=<STAGING>"
    echo "toolchain=<TOOLCHAIN>"
    echo "prefix_map_enabled=1"
    "$CC" --version | sanitize_text
    printf '%s  standalone.config\n' "$(sha_only "$ROOT/native/hostapd/standalone.config")"
    printf '%s  config_check.c\n' "$(sha_only "$ROOT/native/hostapd/config_check.c")"
    printf '%s  build_standalone_hostapd.sh\n' "$(sha_only "$0")"
    printf '%s  libcrypto.a\n' "$(sha_only "$STAGING/usr/lib/libcrypto.a")"
    printf '%s  libssl.a\n' "$(sha_only "$STAGING/usr/lib/libssl.a")"
} > "$OUT/build-inputs.txt"

find "$OUT/src" -type f \( -name '*.c' -o -name '*.h' -o -name Makefile \) -print0 |
    sort -z | xargs -0 sha256sum | sed "s#$OUT/src/#hostapd-src/#g" > "$OUT/source-before.sha256"
make -C "$OUT/src/hostapd" clean > "$OUT/clean.log" 2>&1
export STAGING_DIR="$STAGING"
PKG_CONFIG_BIN="$(dirname "$STAGING")/host/bin/pkg-config"
[ -x "$PKG_CONFIG_BIN" ] || { echo 'REJECT target_pkg_config_missing' >&2; exit 69; }
cmake -S "$OUT/libnl-src" -B "$OUT/libnl-build" \
    -DCMAKE_C_COMPILER="$CC" -DCMAKE_SYSTEM_NAME=Linux \
    -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_FLAGS="$PREFIX_MAP_FLAGS" \
    -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG $PREFIX_MAP_FLAGS" > "$OUT/libnl-configure.log" 2>&1
cmake --build "$OUT/libnl-build" --target nl-tiny-static -j"$(nproc 2>/dev/null || echo 2)" > "$OUT/libnl-build.log" 2>&1
cat > "$OUT/target-pkg-config" <<EOF
#!/bin/sh
export PKG_CONFIG_SYSROOT_DIR='$STAGING'
export PKG_CONFIG_LIBDIR='$STAGING/usr/lib/pkgconfig'
unset PKG_CONFIG_PATH
exec '$PKG_CONFIG_BIN' "\$@"
EOF
chmod 700 "$OUT/target-pkg-config"
# shellcheck disable=SC2086
"$CC" -O2 -Wall -Wextra -Werror $PREFIX_MAP_FLAGS -c "$ROOT/native/hostapd/config_check.c" -o "$OUT/config_check.o"

# libnl-tiny and OpenSSL come from the same existing musl target sysroot.
# Static linking avoids Android linker namespaces and unavailable musl loaders.
# LGPL-2.1 Section 4d/6 compliance is satisfied by bundling full licenses, written offer,
# SOURCE-MANIFEST.txt, and exporting relink-objects.tar.gz before stripping.
JOBS=$(nproc 2>/dev/null || echo 2)
if ! make -C "$OUT/src/hostapd" -j"$JOBS" \
    CC="$CC" AR="$PREFIX-ar" \
    EXTRA_CFLAGS="-O2 -D_GNU_SOURCE $PREFIX_MAP_FLAGS -I$STAGING/usr/include -I$STAGING/usr/include/libnl-tiny" \
    PKG_CONFIG="$OUT/target-pkg-config" V=1 \
    LDFLAGS="-static -Wl,--wrap=main $OUT/config_check.o -L$OUT/libnl-build -L$STAGING/usr/lib" \
    hostapd > "$OUT/build.log" 2>&1; then
    echo "BUILD_FAILED log=$OUT/build.log" >&2
    exit 70
fi
# Snapshot hostapd-only object files BEFORE building hostapd_cli so hostapd_cli.o
# never enters relink-objects.tar.gz and cannot cause duplicate main() symbols.
# Support both out-of-tree build/hostapd/ (OpenWrt Makefile) and in-tree hostapd/ src/.
mkdir -p "$OUT/relink-stage/hostapd-objects"
(
    cd "$OUT/src"
    if [ -d build/hostapd ] && [ -n "$(find build/hostapd -type f -name '*.o' ! -name 'hostapd_cli.o' -print -quit)" ]; then
        obj_roots="build/hostapd"
    else
        obj_roots="hostapd src"
    fi
    # shellcheck disable=SC2086
    find $obj_roots -type f -name '*.o' ! -name 'hostapd_cli.o' -print | LC_ALL=C sort | while IFS= read -r obj; do
        mkdir -p "$OUT/relink-stage/hostapd-objects/$(dirname -- "$obj")"
        cp "$obj" "$OUT/relink-stage/hostapd-objects/$obj"
    done
)
if [ -z "$(find "$OUT/relink-stage/hostapd-objects" -type f -name '*.o' -print -quit)" ]; then
    echo 'REJECT no_hostapd_objects_captured' >&2
    exit 69
fi
if find "$OUT/relink-stage/hostapd-objects" -type f -name 'hostapd_cli.o' | grep -q .; then
    echo 'REJECT hostapd_cli_object_leaked' >&2
    exit 69
fi
make -C "$OUT/src/hostapd" -j"$JOBS" CC="$CC" AR="$PREFIX-ar" \
    EXTRA_CFLAGS="-O2 -D_GNU_SOURCE $PREFIX_MAP_FLAGS -I$STAGING/usr/include -I$STAGING/usr/include/libnl-tiny" \
    PKG_CONFIG="$OUT/target-pkg-config" V=1 \
    LDFLAGS="-static -L$OUT/libnl-build -L$STAGING/usr/lib" \
    hostapd_cli >> "$OUT/build.log" 2>&1

HOSTAPD_VER=${MT6639_HOSTAPD_VERSION:-$(sed -n 's/^#define VERSION_STR "\([^"]*\)".*/\1/p' "$OUT/src/src/common/version.h" 2>/dev/null | head -n 1 || true)}
[ -n "$HOSTAPD_VER" ] || HOSTAPD_VER=unknown
LIBNL_REF=${MT6639_LIBNL_TINY_REF:-$(git -C "$NL_SRC" rev-parse HEAD 2>/dev/null || echo unknown)}
OPENSSL_VER=${MT6639_OPENSSL_VERSION:-$(sed -n 's/^# define OPENSSL_VERSION_STR "\([^"]*\)".*/\1/p' "$STAGING/usr/include/openssl/opensslv.h" 2>/dev/null | head -n 1 || true)}
[ -n "$OPENSSL_VER" ] || OPENSSL_VER=unknown
MUSL_VER=${MT6639_MUSL_VERSION:-unknown}
GCC_VER=$("$CC" --version 2>/dev/null | head -n 1 | sanitize_text || echo unknown)
LIBNL_SRC_TREE_SHA=$(cd "$OUT/libnl-src" && find . -type f -print | LC_ALL=C sort | xargs sha256sum | sha256sum | awk '{print $1}')

cat > "$OUT/SOURCE-MANIFEST.txt" <<EOF
schema=mt6639-hostapd-source-manifest-v1
repo_commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)
hostapd_version=$HOSTAPD_VER
hostapd_license=BSD-3-Clause
hostapd_upstream=https://w1.fi/hostap/
hostapd_config_sha256=$(sha_only "$ROOT/native/hostapd/standalone.config")
config_check_sha256=$(sha_only "$ROOT/native/hostapd/config_check.c")
libnl_tiny_ref=$LIBNL_REF
libnl_tiny_source_tree_sha256=$LIBNL_SRC_TREE_SHA
libnl_tiny_license=LGPL-2.1-only
libnl_tiny_upstream=https://git.openwrt.org/project/libnl-tiny.git
libnl_tiny_linkage=static_with_relink_objects_and_written_offer
openssl_version=$OPENSSL_VER
openssl_license=Apache-2.0 (plus embedded Armv8 GCM BSD-3-Clause)
openssl_upstream=https://github.com/openssl/openssl
libcrypto_a_sha256=$(sha_only "$STAGING/usr/lib/libcrypto.a")
libssl_a_sha256=$(sha_only "$STAGING/usr/lib/libssl.a")
musl_version=$MUSL_VER
musl_license=MIT
musl_upstream=https://musl.libc.org/
libgcc_toolchain=$GCC_VER
libgcc_license=GPL-3.0-or-later WITH GCC-exception-3.1
prefix_map_flags=ffile-prefix-map+fdebug-prefix-map+fmacro-prefix-map
strip_mode=--strip-unneeded
relink_archive=relink-objects.tar.gz
EOF

sh "$ROOT/tools/copy_license_bundle.sh" "$OUT" "$OUT/SOURCE-MANIFEST.txt"

# Keep unstripped copies locally for offline symbolication ONLY (never ship in Releases).
mkdir "$OUT/unstripped" "$OUT/bin"
cp "$OUT/src/hostapd/hostapd" "$OUT/src/hostapd/hostapd_cli" "$OUT/unstripped/"

# Export LGPL-2.1 Section 4d/6 relinkable object archive before stripping.
cp "$OUT/config_check.o" "$OUT/relink-stage/config_check.o"
cp "$ROOT/native/hostapd/standalone.config" "$OUT/relink-stage/standalone.config"
cp "$OUT/SOURCE-MANIFEST.txt" "$OUT/relink-stage/SOURCE-MANIFEST.txt"
cp "$OUT/LICENSE" "$OUT/relink-stage/LICENSE"
cp -R "$OUT/THIRD_PARTY_LICENSES" "$OUT/relink-stage/THIRD_PARTY_LICENSES"
cp -R "$OUT/libnl-src" "$OUT/relink-stage/libnl-tiny-src"
cat > "$OUT/relink-stage/relink.sh" <<'EOF'
#!/bin/sh
# Relink hostapd against a user-modified static libnl-tiny.a (LGPL-2.1 Section 4d/6).
set -eu
if [ "$#" -lt 3 ] || [ "$#" -gt 4 ]; then
    echo 'usage: relink.sh /path/to/libnl-tiny.a /path/to/staging/usr/lib /path/to/aarch64-gcc [OUT_BIN]' >&2
    exit 64
fi
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
LIBNL_A=$1
STAGING_LIB=$2
CC=$3
OUT_BIN=${4:-"$PWD/hostapd.relinked"}
[ -f "$LIBNL_A" ] && [ -d "$STAGING_LIB" ] && [ -x "$CC" ] || exit 66
if find "$DIR/hostapd-objects" -type f -name 'hostapd_cli.o' | grep -q .; then
    echo 'REJECT hostapd_cli_object_leaked' >&2
    exit 69
fi
OBJS=$(find "$DIR/hostapd-objects" -type f -name '*.o' ! -name 'hostapd_cli.o' | LC_ALL=C sort)
[ -n "$OBJS" ] || { echo 'REJECT no_hostapd_objects' >&2; exit 66; }
# shellcheck disable=SC2086
"$CC" -static -Wl,--wrap=main "$DIR/config_check.o" $OBJS "$LIBNL_A" \
    -L"$STAGING_LIB" -lssl -lcrypto -lm -lpthread -o "$OUT_BIN"
echo "RELINKED $OUT_BIN"
EOF
chmod 0755 "$OUT/relink-stage/relink.sh"
# Scan the entire relink staging tree for symlinks and leaked host paths before archiving.
python3 "$ROOT/tools/verify_binary_hygiene.py" --scan-text "$OUT/relink-stage"
python3 - "$OUT/relink-stage" "$OUT/relink-objects.tar.gz" <<'PY'
import gzip, os, tarfile, sys
from pathlib import Path
src_root = Path(sys.argv[1])
dst_tar = Path(sys.argv[2])
with dst_tar.open("wb") as raw:
    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf:
            for path in sorted(src_root.rglob("*")):
                if path.is_symlink():
                    raise SystemExit(f"REJECT symlink in relink archive: {path}")
                rel = path.relative_to(src_root).as_posix()
                info = tf.gettarinfo(str(path), arcname=rel)
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mtime = 315532800
                if path.is_file():
                    with path.open("rb") as fh:
                        tf.addfile(info, fh)
                elif path.is_dir():
                    tf.addfile(info)
PY
printf '%s  relink-objects.tar.gz\n' "$(sha_only "$OUT/relink-objects.tar.gz")" > "$OUT/relink-objects.tar.gz.sha256"

# Strip deliverables and enforce strict zero-debug / zero-host-path hygiene gates.
cp "$OUT/unstripped/hostapd" "$OUT/unstripped/hostapd_cli" "$OUT/bin/"
"$STRIP_BIN" --strip-unneeded "$OUT/bin/hostapd" "$OUT/bin/hostapd_cli"
"$READELF_BIN" -h -l -d "$OUT/bin/hostapd" > "$OUT/hostapd.elf.txt"
grep -q 'AArch64' "$OUT/hostapd.elf.txt" || exit 69
if grep -Eq 'INTERP|\(NEEDED\)' "$OUT/hostapd.elf.txt"; then
    echo 'REJECT dynamically_linked_candidate' >&2
    exit 69
fi
python3 "$ROOT/tools/verify_binary_hygiene.py" \
    --readelf "$READELF_BIN" \
    --scan-elf "$OUT/bin/hostapd" \
    --scan-elf "$OUT/bin/hostapd_cli" \
    --scan-text "$OUT/build-inputs.txt" \
    --scan-text "$OUT/SOURCE-MANIFEST.txt" \
    --scan-text "$OUT/relink-stage/relink.sh"
(cd "$OUT/bin" && sha256sum hostapd hostapd_cli > SHA256SUMS)
echo "BUILT $OUT/bin static_aarch64=1 stripped=1 relink_archive=1 device_install=0 Binder_integration=0"
