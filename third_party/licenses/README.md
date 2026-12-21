# Third-Party Licenses & Source Correspondence Index

This directory is the single source of truth for third-party license texts,
copyright notices, and source-correspondence offers shipped inside
`mt6639-wifi7-dijun` Release archives (`mt6639-hotspot-*.zip`,
`mt6639-group-test-pack-*.zip`, and companion LSPosed APKs).

The repository's own source code and documentation are licensed under
**GPL-3.0-only** (`GPL-3.0-only.txt`, identical to repository root `LICENSE`).
Third-party components retain their respective upstream licenses and are not
relicensed under GPL-3.0.

## Shipped / Linked Components

| Component | Typical Version / Anchor | License (SPDX) | Linkage in Release Artifacts | Upstream Source | Included License File |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `mt6639-wifi7-dijun` (own code/scripts/APKs) | Repository HEAD (see `ASSET-PROVENANCE.txt`) | `GPL-3.0-only` | Own scripts, helpers, APK sources | `https://github.com/Hi-Jiajun/mt6639-wifi7-dijun` | `GPL-3.0-only.txt` |
| `hostapd` / `hostapd_cli` | `v2.12` (exact hash in `SOURCE-MANIFEST.txt`) | `BSD-3-Clause` | Static AArch64 executable | `https://w1.fi/hostap/` | `BSD-3-Clause-hostapd.txt` |
| `libnl-tiny` (OpenWrt `nl-tiny-static`) | OpenWrt feed commit (exact hash in `SOURCE-MANIFEST.txt`) | `LGPL-2.1-only` | Statically linked into `hostapd` (relink offer provided) | `https://git.openwrt.org/project/libnl-tiny.git` (`https://github.com/openwrt/libnl-tiny`) | `LGPL-2.1-only.txt`, `LIBNL-TINY-NOTICE.txt`, `WRITTEN-OFFER-AND-RELINK.md` |
| `OpenSSL` (`libssl.a`, `libcrypto.a`) | OpenWrt target staging (exact hash in `SOURCE-MANIFEST.txt`) | `Apache-2.0` (plus embedded Armv8 GCM `BSD-3-Clause`) | Statically linked into `hostapd` | `https://github.com/openssl/openssl` | `Apache-2.0.txt`, `OPENSSL-ARMV8-GCM-BSD-3-Clause.txt` |
| `musl` libc | `1.2.6` | `MIT` | Statically linked into `hostapd` / `hostapd_cli` / `delete_ifindex` | `https://musl.libc.org/` | `MIT-musl.txt` |
| `libgcc` (GCC runtime library) | OpenWrt GCC `14.4.0` | `GPL-3.0-or-later WITH GCC-exception-3.1` | Statically linked runtime support | `https://gcc.gnu.org/` | `GPL-3.0-only.txt`, `GCC-RUNTIME-LIBRARY-EXCEPTION-3.1.txt` |
| `XposedBridge` API stubs (compile-time only) | Public `de.robv.android.xposed.*` signatures | `Apache-2.0` | Compile-time only (not packaged into APK DEX) | `https://github.com/rovo89/XposedBridge` | `Apache-2.0.txt`, `../xposed-api/NOTICE.md` |

## Why `libnl-tiny` Is Statically Linked (Objective Evaluation)

`hostapd` runs as an isolated standalone executable inside Android (HyperOS 3/4)
under KernelSU `u:r:ksu:s0`. Android provides only the Bionic dynamic linker and
does not provide `/lib/ld-musl-aarch64.so.1`, and linker namespaces isolate
non-system shared libraries. Dynamic linking against musl-built `libnl-tiny.so`
and `libssl.so` would either fail to start or require bundling a private musl
loader wrapper with additional SELinux/W^X risk.

To preserve Android compatibility while complying strictly with **LGPL-2.1
Section 4d and Section 6**:

1. Every release bundle ships the complete verbatim licenses above, copyright
   notices, and `WRITTEN-OFFER-AND-RELINK.md` (valid for at least 3 years).
2. `tools/build_standalone_hostapd.sh` automatically exports
   `relink-objects.tar.gz` (containing `hostapd` object files, `config_check.o`,
   `libnl-tiny` source snapshot, `standalone.config`, `SOURCE-MANIFEST.txt`, and
   `relink.sh`) so any recipient can modify `libnl-tiny`, rebuild
   `libnl-tiny.a`, and relink `hostapd` statically.
3. Build-time `-ffile-prefix-map` / `-fdebug-prefix-map` / `-fmacro-prefix-map`
   flags and post-link `strip --strip-unneeded` eliminate both `.debug_*` and
   `.rodata` (`__FILE__`) host absolute paths before packaging.

Longer-term alternative: migrating `hostapd` to Bionic/NDK dynamic linking (or
a dedicated `RUNPATH=$ORIGIN/../lib` private loader layout) or replacing
`libnl-tiny` with a permissively licensed `nl80211` implementation would allow
direct dynamic-library substitution without static relinking.
