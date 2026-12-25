"""Automated compliance tests for licensing, binary stripping, path sanitization, and DCO."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
import zipfile


REPO = Path(__file__).resolve().parents[1]
LICENSE_DIR = REPO / "third_party/licenses"
XPOSED_NOTICE = REPO / "modules/mt6639-ui-lsposed/build-support/xposed-api/NOTICE.md"
HOSTAPD_BUILDER = REPO / "tools/build_standalone_hostapd.sh"
HOTSPOT_BUILDER = REPO / "tools/build_hotspot_module.sh"
SIXG_BUILDER = REPO / "tools/build_6g_module.sh"
BT_BUILDER = REPO / "tools/build_bt_module.sh"
REMOTE_KIT_BUILDER = REPO / "tools/build_remote_kit.py"
COLLECTOR_BUILDER = REPO / "tools/build_debug_collector.py"
COPY_LICENSES = REPO / "tools/copy_license_bundle.sh"
HYGIENE = REPO / "tools/verify_binary_hygiene.py"
DCO_CHECK = REPO / "tools/check_dco.py"
DCO_WORKFLOW = REPO / ".github/workflows/dco.yml"
_AUDIT_ENV = os.environ.get("MT6639_AUDIT_HOSTAPD", "").strip()
AUDIT_HOSTAPD = Path(_AUDIT_ENV) if _AUDIT_ENV else None

EXPECTED_LICENSE_FILES = {
    "README.md",
    "GPL-3.0-only.txt",
    "LGPL-2.1-only.txt",
    "BSD-3-Clause-hostapd.txt",
    "Apache-2.0.txt",
    "MIT-musl.txt",
    "GCC-RUNTIME-LIBRARY-EXCEPTION-3.1.txt",
    "LIBNL-TINY-NOTICE.txt",
    "OPENSSL-ARMV8-GCM-BSD-3-Clause.txt",
    "WRITTEN-OFFER-AND-RELINK.md",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReleaseComplianceTests(unittest.TestCase):
    def test_third_party_license_bundle_complete_and_clean(self):
        self.assertTrue(LICENSE_DIR.is_dir())
        actual = {p.name for p in LICENSE_DIR.iterdir()}
        self.assertTrue(EXPECTED_LICENSE_FILES.issubset(actual), actual)
        for name in EXPECTED_LICENSE_FILES:
            p = LICENSE_DIR / name
            self.assertTrue(p.is_file() and not p.is_symlink(), name)
            self.assertGreater(p.stat().st_size, 200, name)

        # Confirm verbatim core license texts and key attributions exist.
        self.assertIn("GNU GENERAL PUBLIC LICENSE", (LICENSE_DIR / "GPL-3.0-only.txt").read_text(encoding="utf-8"))
        self.assertEqual(sha256_file(LICENSE_DIR / "GPL-3.0-only.txt"), sha256_file(REPO / "LICENSE"))
        self.assertIn("GNU LESSER GENERAL PUBLIC LICENSE", (LICENSE_DIR / "LGPL-2.1-only.txt").read_text(encoding="utf-8"))
        self.assertIn("Jouni Malinen", (LICENSE_DIR / "BSD-3-Clause-hostapd.txt").read_text(encoding="utf-8"))
        self.assertIn("Apache License", (LICENSE_DIR / "Apache-2.0.txt").read_text(encoding="utf-8"))
        self.assertIn("Rich Felker", (LICENSE_DIR / "MIT-musl.txt").read_text(encoding="utf-8"))
        self.assertIn("GCC RUNTIME LIBRARY EXCEPTION", (LICENSE_DIR / "GCC-RUNTIME-LIBRARY-EXCEPTION-3.1.txt").read_text(encoding="utf-8"))
        self.assertIn("Thomas Graf", (LICENSE_DIR / "LIBNL-TINY-NOTICE.txt").read_text(encoding="utf-8"))
        self.assertIn("xiaokang.qian@arm.com", (LICENSE_DIR / "OPENSSL-ARMV8-GCM-BSD-3-Clause.txt").read_text(encoding="utf-8"))
        offer = (LICENSE_DIR / "WRITTEN-OFFER-AND-RELINK.md").read_text(encoding="utf-8")
        self.assertIn("Section 6", offer)
        self.assertIn("relink-objects.tar.gz", offer)
        self.assertIn("three (3) years", offer)
        self.assertIn("Apache License 2.0", XPOSED_NOTICE.read_text(encoding="utf-8"))

        chk = subprocess.run(
            ["python3", str(HYGIENE), "--scan-text", str(LICENSE_DIR), "--scan-text", str(XPOSED_NOTICE)],
            capture_output=True, text=True,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_copy_license_bundle_helper_and_negative_leak_check(self):
        with tempfile.TemporaryDirectory(prefix="mt6639-lic-copy-") as td:
            root = Path(td)
            out = root / "bundle"
            manifest = root / "SOURCE-MANIFEST.txt"
            manifest.write_text("schema=mt6639-hostapd-source-manifest-v1\nlibnl_tiny_license=LGPL-2.1-only\n", encoding="utf-8")
            res = subprocess.run(["sh", str(COPY_LICENSES), str(out), str(manifest)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((out / "LICENSE").is_file())
            self.assertTrue((out / "xposed-api/NOTICE.md").is_file())
            self.assertTrue((out / "THIRD_PARTY_LICENSES/SOURCE-MANIFEST.txt").is_file())
            for name in EXPECTED_LICENSE_FILES:
                self.assertTrue((out / "THIRD_PARTY_LICENSES" / name).is_file(), name)

            leaky = root / "leaky"
            leaky.mkdir()
            (leaky / "bad.txt").write_text("path=/home/exampleuser/secret/src.c\n", encoding="utf-8")
            bad = subprocess.run(["python3", str(HYGIENE), "--scan-text", str(leaky)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 69)
            self.assertIn("host path leak", bad.stderr)

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in ("gcc", "strip", "readelf")),
        "host gcc/strip/readelf unavailable",
    )
    def test_prefix_map_plus_strip_eliminates_dwarf_and_rodata_paths(self):
        # Reproduce the exact dual-leak class found in hostapd v0.3.1-pre:
        #   1) DWARF .debug_* paths (removed by strip --strip-unneeded)
        #   2) .rodata __FILE__ strings from absolute compiler args (removed only by prefix-map)
        with tempfile.TemporaryDirectory(prefix="mt6639-hygiene-c-") as td:
            home_dir = Path(td) / "home/alice/build"
            home_dir.mkdir(parents=True)
            src = home_dir / "sample.c"
            src.write_text(
                '#include <stdio.h>\n'
                'int main(void) { puts(__FILE__); return 0; }\n',
                encoding="utf-8",
            )
            raw_bin = Path(td) / "raw"
            strip_only = Path(td) / "strip_only"
            clean_bin = Path(td) / "clean"

            subprocess.run(["gcc", "-g", "-O2", str(src), "-o", str(raw_bin)], check=True)
            raw_chk = subprocess.run(["python3", str(HYGIENE), "--scan-elf", str(raw_bin)], capture_output=True, text=True)
            self.assertEqual(raw_chk.returncode, 69)
            self.assertIn("unstripped DWARF", raw_chk.stderr)
            self.assertIn("host path leak", raw_chk.stderr)

            shutil.copyfile(raw_bin, strip_only)
            subprocess.run(["strip", "--strip-unneeded", str(strip_only)], check=True)
            strip_chk = subprocess.run(["python3", str(HYGIENE), "--scan-elf", str(strip_only)], capture_output=True, text=True)
            self.assertEqual(strip_chk.returncode, 69)
            self.assertNotIn("unstripped DWARF", strip_chk.stderr)
            self.assertIn("host path leak", strip_chk.stderr)

            pmap = f"{home_dir}=libnl-tiny-src"
            subprocess.run(
                [
                    "gcc", "-g", "-O2",
                    f"-ffile-prefix-map={pmap}",
                    f"-fdebug-prefix-map={pmap}",
                    f"-fmacro-prefix-map={pmap}",
                    str(src), "-o", str(clean_bin),
                ],
                check=True,
            )
            subprocess.run(["strip", "--strip-unneeded", str(clean_bin)], check=True)
            clean_chk = subprocess.run(["python3", str(HYGIENE), "--scan-elf", str(clean_bin)], capture_output=True, text=True)
            self.assertEqual(clean_chk.returncode, 0, clean_chk.stderr)

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in ("gcc", "strip", "readelf")),
        "host gcc/strip/readelf unavailable",
    )
    def test_prefix_map_order_prefers_specific_over_home(self):
        script = HOSTAPD_BUILDER.read_text(encoding="utf-8")
        start = script.index("add_prefix_maps() {")
        end = script.index("\n# Explicitly dereference", start)
        snippet = script[start:end]
        with tempfile.TemporaryDirectory(prefix="mt6639-pmap-order-") as td:
            fake_home = Path(td) / "home/alice"
            out_dir = fake_home / "work/out"
            src_dir = fake_home / "work/hostapd-src"
            nl_dir = fake_home / "work/libnl-src"
            staging = fake_home / "work/staging"
            tc = fake_home / "work/tc"
            repo = fake_home / "work/repo"
            for d in (out_dir, src_dir, nl_dir, staging, tc, repo):
                d.mkdir(parents=True)
            c_file = out_dir / "sample.c"
            c_file.write_text('#include <stdio.h>\nint main(void){puts(__FILE__);return 0;}\n', encoding="utf-8")

            env = dict(os.environ, HOME=str(fake_home))
            shell = (
                f'ROOT="{repo}"; SRC="{src_dir}"; NL_SRC="{nl_dir}"; '
                f'STAGING="{staging}"; TC="{tc}"; OUT="{out_dir}"\n'
                + snippet
                + '\nprintf "%s" "$PREFIX_MAP_FLAGS"\n'
            )
            flags = subprocess.check_output(["sh", "-c", shell], env=env, text=True).split()
            self.assertIn("build-home", flags[0])
            self.assertTrue(flags[-1].endswith("=."), flags)

            good_bin = Path(td) / "good"
            subprocess.run(["gcc", "-O2", *flags, str(c_file), "-o", str(good_bin)], check=True)
            good_out = subprocess.check_output([str(good_bin)], text=True).strip()
            self.assertEqual(good_out, "./sample.c")
            self.assertNotIn("build-home", good_out)

            # Negative control: putting $HOME=build-home last (the old bug) clobbers $OUT=.
            wrong_flags = flags[3:] + flags[:3]
            bad_bin = Path(td) / "bad"
            subprocess.run(["gcc", "-O2", *wrong_flags, str(c_file), "-o", str(bad_bin)], check=True)
            bad_out = subprocess.check_output([str(bad_bin)], text=True).strip()
            self.assertTrue(bad_out.startswith("build-home/"), bad_out)

    def test_build_standalone_hostapd_enforces_flags_and_runs_with_fake_toolchain(self):
        script = HOSTAPD_BUILDER.read_text(encoding="utf-8")
        for required in (
            "-ffile-prefix-map=",
            "-fdebug-prefix-map=",
            "-fmacro-prefix-map=",
            "-DCMAKE_C_FLAGS=",
            "-DCMAKE_C_FLAGS_RELEASE=",
            "--strip-unneeded",
            "llvm-strip",
            "relink-objects.tar.gz",
            "SOURCE-MANIFEST.txt",
            "copy_license_bundle.sh",
            "verify_binary_hygiene.py",
            "hostapd_cli_object_leaked",
            '--scan-text "$OUT/relink-stage"',
        ):
            self.assertIn(required, script)

        if not all(shutil.which(tool) for tool in ("gcc", "ar", "strip", "readelf")):
            self.skipTest("host gcc/ar/strip/readelf unavailable")

        with tempfile.TemporaryDirectory(prefix="mt6639-hostapd-e2e-") as td:
            root = Path(td)
            fake_home = root / "home/builder"
            fake_home.mkdir(parents=True)
            src = fake_home / "hostapd-src"
            (src / "hostapd").mkdir(parents=True)
            (src / "src/ap").mkdir(parents=True)
            (src / "src/common").mkdir(parents=True)
            (src / "hostapd/Makefile").write_text("all:\n", encoding="utf-8")
            (src / "hostapd/main.c").write_text(
                '#include <stdio.h>\n'
                'int helper_fn(void);\n'
                'int nl_ping(void);\n'
                'int main(int argc, char **argv) {\n'
                '    (void)argc; (void)argv;\n'
                '    printf("%s:%d:%d\\n", __FILE__, helper_fn(), nl_ping());\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            (src / "hostapd/hostapd_cli.c").write_text(
                '#include <stdio.h>\n'
                'int main(void) { puts("cli"); return 0; }\n',
                encoding="utf-8",
            )
            (src / "src/ap/ieee802_11_eht.c").write_text("int helper_fn(void){return 42;}\n", encoding="utf-8")
            (src / "src/common/version.h").write_text('#define VERSION_STR "2.12-test"\n', encoding="utf-8")

            nl_src = fake_home / "libnl-tiny-src"
            nl_src.mkdir()
            (nl_src / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.10)\n", encoding="utf-8")
            (nl_src / "nl.c").write_text("int nl_ping(void){return 7;}\n", encoding="utf-8")

            staging_parent = fake_home / "stage-root"
            staging = staging_parent / "target"
            (staging / "usr/lib").mkdir(parents=True)
            (staging / "usr/include/openssl").mkdir(parents=True)
            # Create real empty static archives so relink.sh links with real gcc -static.
            subprocess.run(["ar", "rcs", str(staging / "usr/lib/libcrypto.a")], check=True)
            subprocess.run(["ar", "rcs", str(staging / "usr/lib/libssl.a")], check=True)
            (staging / "usr/include/openssl/opensslv.h").write_text('# define OPENSSL_VERSION_STR "3.0.15-test"\n', encoding="utf-8")
            pkg_cfg = staging_parent / "host/bin/pkg-config"
            pkg_cfg.parent.mkdir(parents=True)
            pkg_cfg.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            pkg_cfg.chmod(0o755)

            tc = fake_home / "tc"
            (tc / "bin").mkdir(parents=True)
            fake_cc = tc / "bin/aarch64-openwrt-linux-musl-gcc"
            fake_cc.write_text(
                "#!/bin/sh\n"
                'if [ "${1:-}" = "--version" ]; then echo "aarch64-openwrt-linux-musl-gcc (OpenWrt GCC 14.4.0) 14.4.0"; exit 0; fi\n'
                'out=""\nprev=""\npmap=""\nfor a in "$@"; do\n'
                '  if [ "$prev" = "-o" ]; then out="$a"; fi\n'
                '  case "$a" in -ffile-prefix-map=*|-fdebug-prefix-map=*|-fmacro-prefix-map=*) pmap="$pmap $a" ;; esac\n'
                '  prev="$a"\n'
                'done\n'
                'case "$pmap" in *"-fdebug-prefix-map="*);; *) echo "MISSING_PREFIX_MAP" >&2; exit 42;; esac\n'
                'td=$(mktemp -d)\n'
                'printf "int __real_main(int argc, char **argv);\\nint __wrap_main(int argc, char **argv){return __real_main(argc, argv);}\\n" > "$td/config_check.c"\n'
                'gcc -O2 $pmap -c "$td/config_check.c" -o "$out"\n'
                'rm -r "$td"\n',
                encoding="utf-8",
            )
            fake_cc.chmod(0o755)
            fake_readelf = tc / "bin/aarch64-openwrt-linux-musl-readelf"
            fake_readelf.write_text(
                "#!/bin/sh\n"
                'if [ "${1:-}" = "-h" ]; then echo "  Machine:                           AArch64"; exit 0; fi\n'
                'exec /usr/bin/readelf "$@"\n',
                encoding="utf-8",
            )
            fake_readelf.chmod(0o755)
            fake_strip = tc / "bin/aarch64-openwrt-linux-musl-strip"
            fake_strip.write_text('#!/bin/sh\nexec /usr/bin/strip "$@"\n', encoding="utf-8")
            fake_strip.chmod(0o755)

            shim = root / "shim"
            shim.mkdir()
            (shim / "cmake").write_text(
                "#!/bin/sh\n"
                'case "$*" in\n'
                '  *"-S "*)\n'
                '    case "$*" in *"-DCMAKE_C_FLAGS="*);; *) echo "MISSING_CMAKE_PREFIX_MAP" >&2; exit 43;; esac\n'
                '    case "$*" in *"-DCMAKE_C_FLAGS_RELEASE="*);; *) echo "MISSING_CMAKE_REL_PREFIX_MAP" >&2; exit 44;; esac\n'
                '    bdir=""; prev=""\n'
                '    for a in "$@"; do if [ "$prev" = "-B" ]; then bdir="$a"; fi; prev="$a"; done\n'
                '    mkdir -p "$bdir"\n'
                '    ;;\n'
                '  *"--build "*)\n'
                '    bdir=""; prev=""\n'
                '    for a in "$@"; do if [ "$prev" = "--build" ]; then bdir="$a"; fi; prev="$a"; done\n'
                '    gcc -O2 -c "$(dirname "$bdir")/libnl-src/nl.c" -o "$bdir/nl.o"\n'
                '    ar rcs "$bdir/libnl-tiny.a" "$bdir/nl.o"\n'
                '    ;;\n'
                'esac\n'
                'exit 0\n',
                encoding="utf-8",
            )
            (shim / "cmake").chmod(0o755)
            (shim / "make").write_text(
                "#!/bin/sh\nset -eu\n"
                'dir=""\nprev=""\nextra=""\ntarget=""\nfor a in "$@"; do\n'
                '  if [ "$prev" = "-C" ]; then dir="$a"; fi\n'
                '  case "$a" in EXTRA_CFLAGS=*) extra="${a#EXTRA_CFLAGS=}" ;; esac\n'
                '  prev="$a"\n'
                '  target="$a"\n'
                'done\n'
                'case "$target" in clean) exit 0 ;; esac\n'
                'pmap=""\nfor tok in $extra; do\n'
                '  case "$tok" in -ffile-prefix-map=*|-fdebug-prefix-map=*|-fmacro-prefix-map=*) pmap="$pmap $tok" ;; esac\n'
                'done\n'
                'case "$pmap" in *"-ffile-prefix-map="*);; *) echo "MISSING_MAKE_PREFIX_MAP" >&2; exit 45;; esac\n'
                'out_root=$(CDPATH= cd -- "$dir/../.." && pwd)\n'
                'if [ "$target" = "hostapd" ]; then\n'
                '  gcc -g -O2 $pmap -c "$dir/main.c" -o "$dir/main.o"\n'
                '  gcc -g -O2 $pmap -c "$out_root/src/src/ap/ieee802_11_eht.c" -o "$out_root/src/src/ap/ieee802_11_eht.o"\n'
                '  gcc -static -Wl,--wrap=main "$out_root/config_check.o" "$dir/main.o" "$out_root/src/src/ap/ieee802_11_eht.o" "$out_root/libnl-build/libnl-tiny.a" -o "$dir/hostapd"\n'
                'elif [ "$target" = "hostapd_cli" ]; then\n'
                '  gcc -g -O2 $pmap -c "$dir/hostapd_cli.c" -o "$dir/hostapd_cli.o"\n'
                '  gcc -static "$dir/hostapd_cli.o" -o "$dir/hostapd_cli"\n'
                'fi\n',
                encoding="utf-8",
            )
            (shim / "make").chmod(0o755)

            out = fake_home / "out"
            env = dict(os.environ, HOME=str(fake_home), PATH=f"{shim}:/usr/bin:/bin")
            res = subprocess.run(
                ["sh", str(HOSTAPD_BUILDER), str(src), str(nl_src), str(staging), str(tc), str(out)],
                env=env, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stdout + "\n" + res.stderr)
            self.assertIn("stripped=1 relink_archive=1", res.stdout)
            self.assertTrue((out / "bin/hostapd").is_file())
            self.assertTrue((out / "bin/hostapd_cli").is_file())
            self.assertTrue((out / "LICENSE").is_file())
            self.assertTrue((out / "xposed-api/NOTICE.md").is_file())
            self.assertTrue((out / "THIRD_PARTY_LICENSES/SOURCE-MANIFEST.txt").is_file())
            self.assertTrue((out / "relink-objects.tar.gz").is_file())
            self.assertTrue((out / "relink-objects.tar.gz.sha256").is_file())
            inputs = (out / "build-inputs.txt").read_text(encoding="utf-8")
            self.assertNotIn("/home/", inputs)
            manifest_txt = (out / "SOURCE-MANIFEST.txt").read_text(encoding="utf-8")
            self.assertIn("hostapd_version=2.12-test", manifest_txt)
            self.assertIn("libnl_tiny_license=LGPL-2.1-only", manifest_txt)
            self.assertIn("openssl_version=3.0.15-test", manifest_txt)
            # Verify shipped hostapd prints relative ./src/hostapd/main.c (not <HOME>/... or /home/...).
            run_orig = subprocess.check_output([str(out / "bin/hostapd")], text=True).strip()
            self.assertEqual(run_orig, "./src/hostapd/main.c:42:7")

            relink_dir = root / "relink-ext"
            relink_dir.mkdir()
            with tarfile.open(out / "relink-objects.tar.gz", "r:gz") as tf:
                names = set(tf.getnames())
                tf.extractall(relink_dir)
            for req in (
                "config_check.o",
                "relink.sh",
                "standalone.config",
                "SOURCE-MANIFEST.txt",
                "LICENSE",
                "THIRD_PARTY_LICENSES/LGPL-2.1-only.txt",
                "libnl-tiny-src/nl.c",
                "hostapd-objects/hostapd/main.o",
                "hostapd-objects/src/ap/ieee802_11_eht.o",
            ):
                self.assertIn(req, names, names)
            self.assertFalse(any(n.endswith("hostapd_cli.o") for n in names), names)

            # Actually relink using real gcc -static -Wl,--wrap=main and a rebuilt libnl-tiny.a.
            alt_nl_c = root / "alt_nl.c"
            alt_nl_o = root / "alt_nl.o"
            alt_nl_a = root / "libnl-tiny-alt.a"
            alt_nl_c.write_text("int nl_ping(void){return 99;}\n", encoding="utf-8")
            subprocess.run(["gcc", "-O2", "-c", str(alt_nl_c), "-o", str(alt_nl_o)], check=True)
            subprocess.run(["ar", "rcs", str(alt_nl_a), str(alt_nl_o)], check=True)
            relinked_bin = root / "hostapd.relinked"
            rl_res = subprocess.run(
                ["sh", str(relink_dir / "relink.sh"), str(alt_nl_a), str(staging / "usr/lib"), shutil.which("gcc"), str(relinked_bin)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(rl_res.returncode, 0, rl_res.stdout + "\n" + rl_res.stderr)
            subprocess.run(["strip", "--strip-unneeded", str(relinked_bin)], check=True)
            hyg = subprocess.run(["python3", str(HYGIENE), "--scan-elf", str(relinked_bin)], env=env, capture_output=True, text=True)
            self.assertEqual(hyg.returncode, 0, hyg.stderr)
            self.assertEqual(subprocess.check_output([str(relinked_bin)], text=True).strip(), "./src/hostapd/main.c:42:99")

            # Negative controls:
            # 1) Direct link with both main.o and hostapd_cli.o genuinely fails with multiple definition of 'main'.
            dup_link = subprocess.run(
                [
                    "gcc", "-static", "-Wl,--wrap=main",
                    str(relink_dir / "config_check.o"),
                    str(relink_dir / "hostapd-objects/hostapd/main.o"),
                    str(out / "src/hostapd/hostapd_cli.o"),
                    str(relink_dir / "hostapd-objects/src/ap/ieee802_11_eht.o"),
                    str(alt_nl_a),
                    "-o", str(root / "dup.bin"),
                ],
                capture_output=True, text=True,
            )
            self.assertNotEqual(dup_link.returncode, 0)
            self.assertIn("multiple definition of `main`", dup_link.stderr.replace("'", "`"))

            # 2) relink.sh rejects a polluted hostapd-objects/ containing hostapd_cli.o.
            shutil.copyfile(out / "src/hostapd/hostapd_cli.o", relink_dir / "hostapd-objects/hostapd/hostapd_cli.o")
            rl_bad = subprocess.run(
                ["sh", str(relink_dir / "relink.sh"), str(alt_nl_a), str(staging / "usr/lib"), shutil.which("gcc"), str(root / "bad.relinked")],
                capture_output=True, text=True,
            )
            self.assertEqual(rl_bad.returncode, 69)
            self.assertIn("hostapd_cli_object_leaked", rl_bad.stderr)

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in ("gcc", "strip", "readelf", "zip")),
        "host gcc/strip/readelf/zip unavailable",
    )
    def test_build_hotspot_module_ships_licenses_and_rejects_unstripped_binary(self):
        with tempfile.TemporaryDirectory(prefix="mt6639-hs-compliance-") as td:
            root = Path(td)
            hostdir = root / "hostdir/bin"
            hostdir.mkdir(parents=True)
            src = root / "tiny.c"
            src.write_text('#include <stdio.h>\nint main(void){puts("ok");return 0;}\n', encoding="utf-8")
            hostapd_raw = hostdir / "hostapd"
            hostapd_cli = hostdir / "hostapd_cli"
            del_if = root / "delete_ifindex"
            subprocess.run(["gcc", "-g", "-O2", str(src), "-o", str(hostapd_raw)], check=True)
            subprocess.run(["gcc", "-O2", str(src), "-o", str(hostapd_cli)], check=True)
            subprocess.run(["strip", "--strip-unneeded", str(hostapd_cli)], check=True)
            shutil.copyfile(hostapd_cli, del_if)
            nat_dex = root / "native-tether.dex"
            prof_dex = root / "softap-profile.dex"
            nat_dex.write_bytes(b"dex1")
            prof_dex.write_bytes(b"dex2")

            def patched_builder(h_sha: str, c_sha: str, d_sha: str) -> Path:
                txt = HOTSPOT_BUILDER.read_text(encoding="utf-8")
                txt = (
                    txt.replace('ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)', f'ROOT={REPO}')
                    .replace("80c41469c9d6086aeeb89aa48e0ccec70092ceb8cef156357b2a8c1a8a1836d5", h_sha)
                    .replace("2284fbcf0f8313dfb24d485723af6c8b9ab5d41d2a2c9e8079f1041acdee1c28", c_sha)
                    .replace("de826266991f4715b57274575c3244e3a0d43d8697cf260979569c0ab04d322c", sha256_file(nat_dex))
                    .replace("d20169f8733dc3bd2813806b3deda79e84b497e40e4a0f82bb97cd585844d655", d_sha)
                    .replace("7ff17f05008e77535dacac13c5c2f216c664bc26403d6cbfe7da7fb9b7c04017", sha256_file(prof_dex))
                )
                p = root / "build_hotspot_test.sh"
                p.write_text(txt, encoding="utf-8")
                p.chmod(0o755)
                return p

            # 1) Unstripped hostapd must be rejected (rc=69).
            b_bad = patched_builder(sha256_file(hostapd_raw), sha256_file(hostapd_cli), sha256_file(del_if))
            r_bad = subprocess.run(
                ["sh", str(b_bad), str(hostdir), str(nat_dex), str(prof_dex), str(del_if), str(root / "bad.zip")],
                capture_output=True, text=True,
            )
            self.assertEqual(r_bad.returncode, 69)
            self.assertIn("unstripped DWARF", r_bad.stderr)
            self.assertFalse((root / "bad.zip").exists())

            # 2) Stripped, clean hostapd succeeds and bundles LICENSE + THIRD_PARTY_LICENSES + xposed-api/NOTICE.md.
            subprocess.run(["strip", "--strip-unneeded", str(hostapd_raw)], check=True)
            (root / "hostdir/SOURCE-MANIFEST.txt").write_text("schema=mt6639-hostapd-source-manifest-v1\n", encoding="utf-8")
            b_ok = patched_builder(sha256_file(hostapd_raw), sha256_file(hostapd_cli), sha256_file(del_if))
            out_zip = root / "ok.zip"
            r_ok = subprocess.run(
                ["sh", str(b_ok), str(hostdir), str(nat_dex), str(prof_dex), str(del_if), str(out_zip)],
                capture_output=True, text=True,
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            with zipfile.ZipFile(out_zip) as zf:
                names = set(zf.namelist())
                self.assertIn("LICENSE", names)
                self.assertIn("xposed-api/NOTICE.md", names)
                self.assertIn("THIRD_PARTY_LICENSES/SOURCE-MANIFEST.txt", names)
                for lic in EXPECTED_LICENSE_FILES:
                    self.assertIn(f"THIRD_PARTY_LICENSES/{lic}", names)
                ext = root / "ext"
                zf.extractall(ext)
            chk = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=ext, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_group_test_pack_includes_licenses_and_xposed_notice(self):
        with tempfile.TemporaryDirectory(prefix="mt6639-pack-compliance-") as td:
            root = Path(td)
            fake_repo = root / "repo"
            (fake_repo / "release/artifacts").mkdir(parents=True)
            artifacts = []
            for aid, fname in (
                ("mt6639-6g", "mt6639-6g-v0.4.3.zip"),
                ("mt6639-bt", "mt6639-bt-v0.2.1.zip"),
                ("mt6639-hotspot", "mt6639-hotspot-v0.3.2.zip"),
                ("mt6639-ui-lsposed", "mt6639-ui-lsposed-0.3.0.apk"),
            ):
                p = fake_repo / "release/artifacts" / fname
                p.write_bytes(f"fixture-{aid}".encode("utf-8"))
                artifacts.append({
                    "id": aid,
                    "path": f"release/artifacts/{fname}",
                    "sha256": sha256_file(p),
                    "version": "test",
                })
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"artifacts": artifacts}), encoding="utf-8")
            pack_dir = root / "pack"
            res = subprocess.run(
                [
                    "python3", str(COLLECTOR_BUILDER),
                    "--manifest", str(manifest),
                    "--pack-dir", str(pack_dir),
                    "--repo", str(fake_repo),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            summary = json.loads(res.stdout)
            self.assertEqual(len(summary["packages"]), 5)
            self.assertIn("LICENSE", summary["compliance_files"])
            self.assertIn("xposed-api/NOTICE.md", summary["compliance_files"])
            self.assertTrue((pack_dir / "LICENSE").is_file())
            self.assertTrue((pack_dir / "xposed-api/NOTICE.md").is_file())
            for lic in EXPECTED_LICENSE_FILES:
                self.assertTrue((pack_dir / "THIRD_PARTY_LICENSES" / lic).is_file(), lic)
            chk = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=pack_dir, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in ("gcc", "strip", "readelf", "zip")),
        "host gcc/strip/readelf/zip unavailable",
    )
    def test_build_6g_module_ships_license_and_rejects_unstripped_mount_txn(self):
        with tempfile.TemporaryDirectory(prefix="mt6639-6g-compliance-") as td:
            root = Path(td)
            c_src = root / "mount.c"
            c_src.write_text("int main(void){return 0;}\n", encoding="utf-8")
            mount_bin = root / "mount-txn"
            subprocess.run(["gcc", "-g", "-O2", str(c_src), "-o", str(mount_bin)], check=True)

            def patched_6g(sha: str) -> Path:
                txt = SIXG_BUILDER.read_text(encoding="utf-8")
                txt = (
                    txt.replace('ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)', f'ROOT={REPO}')
                    .replace("03c28e58841a67c99625d98d13a28906937eb6bf808bc634eb1c47698ad38c68", sha)
                )
                p = root / "build_6g_test.sh"
                p.write_text(txt, encoding="utf-8")
                p.chmod(0o755)
                return p

            bad_zip = root / "bad.zip"
            b_bad = patched_6g(sha256_file(mount_bin))
            r_bad = subprocess.run(
                ["sh", str(b_bad), str(bad_zip)],
                env=dict(os.environ, MT6639_MOUNT_TXN=str(mount_bin)),
                capture_output=True, text=True,
            )
            self.assertEqual(r_bad.returncode, 69)
            self.assertIn("unstripped DWARF", r_bad.stderr)
            self.assertFalse(bad_zip.exists())

            subprocess.run(["strip", "--strip-unneeded", str(mount_bin)], check=True)
            ok_zip = root / "ok.zip"
            b_ok = patched_6g(sha256_file(mount_bin))
            r_ok = subprocess.run(
                ["sh", str(b_ok), str(ok_zip)],
                env=dict(os.environ, MT6639_MOUNT_TXN=str(mount_bin)),
                capture_output=True, text=True,
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            ext = root / "ext"
            with zipfile.ZipFile(ok_zip) as zf:
                names = set(zf.namelist())
                self.assertIn("LICENSE", names)
                zf.extractall(ext)
            self.assertEqual(sha256_file(ext / "LICENSE"), sha256_file(REPO / "LICENSE"))
            chk = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=ext, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    @unittest.skipUnless(shutil.which("zip") is not None, "zip unavailable")
    def test_build_bt_module_ships_license(self):
        with tempfile.TemporaryDirectory(prefix="mt6639-bt-compliance-") as td:
            root = Path(td)
            out_zip = root / "bt.zip"
            res = subprocess.run(["sh", str(BT_BUILDER), str(out_zip)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            ext = root / "ext"
            with zipfile.ZipFile(out_zip) as zf:
                names = set(zf.namelist())
                self.assertIn("LICENSE", names)
                zf.extractall(ext)
            self.assertEqual(sha256_file(ext / "LICENSE"), sha256_file(REPO / "LICENSE"))
            chk = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=ext, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_build_remote_kit_ships_licenses_and_xposed_notice(self):
        with tempfile.TemporaryDirectory(prefix="mt6639-kit-compliance-") as td:
            root = Path(td)
            fake_repo = root / "repo"
            (fake_repo / "release/artifacts").mkdir(parents=True)
            (fake_repo / "tools").mkdir(parents=True)
            shutil.copyfile(REPO / "tools/device_tablet_session.sh", fake_repo / "tools/device_tablet_session.sh")
            artifacts = []
            for aid, fname in (
                ("mt6639-6g", "mt6639-6g-v0.4.3.zip"),
                ("mt6639-bt", "mt6639-bt-v0.2.1.zip"),
                ("mt6639-hotspot", "mt6639-hotspot-v0.3.2.zip"),
                ("mt6639-ui-lsposed", "mt6639-ui-lsposed-0.3.0.apk"),
            ):
                p = fake_repo / "release/artifacts" / fname
                p.write_bytes(f"fixture-{aid}".encode("utf-8"))
                artifacts.append({
                    "id": aid,
                    "path": f"release/artifacts/{fname}",
                    "sha256": sha256_file(p),
                    "version": "test",
                })
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"artifacts": artifacts}), encoding="utf-8")
            kit_dir = root / "kit"
            res = subprocess.run(
                [
                    "python3", str(REMOTE_KIT_BUILDER),
                    "--manifest", str(manifest),
                    "--out", str(kit_dir),
                    "--repo", str(fake_repo),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            summary = json.loads(res.stdout)
            self.assertEqual(len(summary["artifacts"]), 4)
            self.assertIn("LICENSE", summary["compliance_files"])
            self.assertIn("xposed-api/NOTICE.md", summary["compliance_files"])
            self.assertTrue((kit_dir / "LICENSE").is_file())
            self.assertTrue((kit_dir / "xposed-api/NOTICE.md").is_file())
            for lic in EXPECTED_LICENSE_FILES:
                self.assertTrue((kit_dir / "THIRD_PARTY_LICENSES" / lic).is_file(), lic)
            chk = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=kit_dir, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    def test_apk_build_scripts_stage_licenses_and_notice(self):
        for rel in (
            "modules/mt6639-ui-lsposed/build.sh",
            "modules/mt6639-aware-lsposed/build.sh",
            "modules/mt6639-concurrency-lsposed/build.sh",
        ):
            txt = (REPO / rel).read_text(encoding="utf-8")
            self.assertIn("copy_license_bundle.sh", txt, rel)
            self.assertIn('"$ASSETS_MERGED"', txt, rel)
            self.assertIn('-A "$ASSETS_MERGED"', txt, rel)
            self.assertIn('copy_license_bundle.sh" "$OUT"', txt, rel)

    def test_dco_workflow_and_script_validation(self):
        self.assertTrue(DCO_WORKFLOW.is_file())
        wf = DCO_WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("pull_request:", wf)
        self.assertIn("python3 tools/check_dco.py", wf)
        self.assertIn("fetch-depth: 0", wf)

        with tempfile.TemporaryDirectory(prefix="mt6639-dco-") as td:
            repo = Path(td)
            env = dict(
                os.environ,
                GIT_AUTHOR_NAME="Tester",
                GIT_AUTHOR_EMAIL="tester@example.org",
                GIT_COMMITTER_NAME="Tester",
                GIT_COMMITTER_EMAIL="tester@example.org",
            )
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            (repo / "a.txt").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "a.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-s", "-m", "chore: base"], check=True, env=env, capture_output=True)
            base_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

            (repo / "b.txt").write_text("missing dco\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "b.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat: no signoff"], check=True, env=env, capture_output=True)
            bad_head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            r_bad = subprocess.run(["python3", str(DCO_CHECK), "--repo", str(repo), "--base", base_sha, "--head", bad_head], capture_output=True, text=True)
            self.assertEqual(r_bad.returncode, 1)
            self.assertIn("Missing valid 'Signed-off-by", r_bad.stderr)

            subprocess.run(["git", "-C", str(repo), "commit", "--amend", "-s", "-m", "feat: signed"], check=True, env=env, capture_output=True)
            ok_head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            r_ok = subprocess.run(["python3", str(DCO_CHECK), "--repo", str(repo), "--base", base_sha, "--head", ok_head], capture_output=True, text=True)
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)

            # Multi-commit PR: earlier commit misses Signed-off-by while HEAD is signed -> MUST fail.
            subprocess.run(["git", "-C", str(repo), "checkout", "-b", "pr-multi", base_sha], check=True, capture_output=True)
            (repo / "c1.txt").write_text("unsigned earlier\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "c1.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "fix: unsigned earlier commit"], check=True, env=env, capture_output=True)
            early_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--short=12", "HEAD"], text=True).strip()
            (repo / "c2.txt").write_text("signed tip\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "c2.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-s", "-m", "fix: signed head commit"], check=True, env=env, capture_output=True)
            multi_head = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
            r_multi = subprocess.run(
                ["python3", str(DCO_CHECK), "--repo", str(repo), "--base", base_sha, "--head", multi_head],
                capture_output=True, text=True,
            )
            self.assertEqual(r_multi.returncode, 1)
            self.assertIn(early_sha, r_multi.stderr)
            self.assertIn("fix: unsigned earlier commit", r_multi.stderr)

    @unittest.skipUnless(
        AUDIT_HOSTAPD is not None and AUDIT_HOSTAPD.is_file() and shutil.which("readelf"),
        "MT6639_AUDIT_HOSTAPD sample not configured",
    )
    def test_audit_v031_hostapd_is_caught_by_hygiene_gate(self):
        assert AUDIT_HOSTAPD is not None
        res = subprocess.run(["python3", str(HYGIENE), "--scan-elf", str(AUDIT_HOSTAPD)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 69)
        self.assertIn("unstripped DWARF", res.stderr)
        self.assertIn("host path leak", res.stderr)


if __name__ == "__main__":
    unittest.main()
