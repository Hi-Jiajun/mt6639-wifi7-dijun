#!/usr/bin/env python3
"""Verify ELF binaries are stripped of DWARF debug info and free of host path leaks."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys


FORBIDDEN_DEBUG_SECTIONS = frozenset({
    ".debug_info",
    ".debug_line",
    ".debug_str",
    ".debug_abbrev",
    ".debug_aranges",
    ".debug_ranges",
    ".debug_loc",
    ".debug_loclists",
    ".debug_rnglists",
    ".debug_types",
    ".debug_line_str",
    ".debug_macro",
    ".debug_macinfo",
    ".debug_pubnames",
    ".debug_pubtypes",
})

PATH_PATTERNS = (
    re.compile(rb"/(?:home|Users)/[A-Za-z0-9._-]+/"),
    re.compile(rb"/root/[A-Za-z0-9._-]+/"),
)

SECTION_RE = re.compile(r"^\s*\[\s*\d+\]\s+(\S+)\s+")


def forbidden_home_bytes() -> list[bytes]:
    home = os.environ.get("HOME", "").strip()
    if len(home) >= 3 and home != "/":
        return [home.encode("utf-8", errors="ignore")]
    return []


def check_elf_binary(path: Path, readelf_bin: str = "readelf") -> list[str]:
    errors: list[str] = []
    if not path.is_file() or path.is_symlink():
        return [f"{path}: missing or symlink"]
    proc = subprocess.run(
        [readelf_bin, "-S", "-W", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return [f"{path}: readelf failed (rc={proc.returncode}): {proc.stderr.strip()}"]
    found_debug = []
    for line in proc.stdout.splitlines():
        match = SECTION_RE.match(line)
        if match and match.group(1) in FORBIDDEN_DEBUG_SECTIONS:
            found_debug.append(match.group(1))
    if found_debug:
        errors.append(f"{path}: unstripped DWARF sections present: {', '.join(sorted(set(found_debug)))}")

    data = path.read_bytes()
    for pattern in PATH_PATTERNS:
        hits = pattern.findall(data)
        if hits:
            sample = sorted({h.decode("utf-8", errors="replace") for h in hits})[:3]
            errors.append(f"{path}: host path leak matched {pattern.pattern.decode()}: {', '.join(sample)}")
    for home_b in forbidden_home_bytes():
        if home_b in data:
            errors.append(f"{path}: active $HOME prefix leaked into binary")
    return errors


def check_text_target(target: Path) -> list[str]:
    errors: list[str] = []
    if target.is_symlink():
        return [f"{target}: symlink not allowed"]
    paths = [target] if target.is_file() else sorted(target.rglob("*"))
    home_list = forbidden_home_bytes()
    for path in paths:
        if path.is_symlink():
            errors.append(f"{path}: symlink not allowed")
            continue
        if not path.is_file():
            continue
        data = path.read_bytes()
        for pattern in PATH_PATTERNS:
            hits = pattern.findall(data)
            if hits:
                sample = sorted({h.decode("utf-8", errors="replace") for h in hits})[:3]
                errors.append(f"{path}: host path leak matched {pattern.pattern.decode()}: {', '.join(sample)}")
        for home_b in home_list:
            if home_b in data:
                errors.append(f"{path}: active $HOME prefix leaked into text")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readelf", default=os.environ.get("READELF", "readelf"))
    parser.add_argument("--scan-elf", action="append", default=[], help="ELF file to inspect")
    parser.add_argument("--scan-text", action="append", default=[], help="Text file or directory to inspect")
    args = parser.parse_args(argv)
    if not args.scan_elf and not args.scan_text:
        parser.error("at least one --scan-elf or --scan-text target is required")

    all_errors: list[str] = []
    for elf_path in args.scan_elf:
        all_errors.extend(check_elf_binary(Path(elf_path), readelf_bin=args.readelf))
    for text_path in args.scan_text:
        all_errors.extend(check_text_target(Path(text_path)))

    if all_errors:
        for err in all_errors:
            print(f"REJECT {err}", file=sys.stderr)
        return 69
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
