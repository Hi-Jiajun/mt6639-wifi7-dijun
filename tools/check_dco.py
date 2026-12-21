#!/usr/bin/env python3
"""Verify Developer Certificate of Origin (Signed-off-by) trailers in a git commit range."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys


DCO_RE = re.compile(r"^Signed-off-by:\s+\S[^<\r\n]*<[^@\s>]+@[^@\s>]+>\s*$", re.MULTILINE)
ZERO_SHA = "0" * 40


def check_commit_range(repo: str, rev_range: str) -> list[tuple[str, str]]:
    cmd = [
        "git",
        "-C",
        repo,
        "log",
        "--no-merges",
        "--format=%H%x1f%s%x1f%B%x1e",
        rev_range,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    missing: list[tuple[str, str]] = []
    for record in proc.stdout.split("\x1e"):
        record = record.strip("\n\r")
        if not record:
            continue
        parts = record.split("\x1f", 2)
        if len(parts) != 3:
            continue
        sha, subject, body = parts
        if not DCO_RE.search(body):
            missing.append((sha, subject))
    return missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", default=None, help="Base commit SHA")
    parser.add_argument("--head", default="HEAD", help="Head commit SHA")
    parser.add_argument("--range", dest="rev_range", default=None, help="Explicit git revision range")
    args = parser.parse_args(argv)

    if args.rev_range:
        rev_range = args.rev_range
    elif args.base and args.base != ZERO_SHA:
        rev_range = f"{args.base}..{args.head}"
    else:
        rev_range = f"{args.head}~1..{args.head}"

    try:
        missing = check_commit_range(args.repo, rev_range)
    except subprocess.CalledProcessError as exc:
        print(f"DCO_CHECK_ERROR: {exc.stderr.strip()}", file=sys.stderr)
        return 2

    if missing:
        print("DCO check FAILED. Missing valid 'Signed-off-by: Name <email>' trailer in:", file=sys.stderr)
        for sha, subject in missing:
            print(f"  - {sha[:12]} {subject}", file=sys.stderr)
        print("Fix locally with: git rebase --signoff <base>  (or git commit --amend -s)", file=sys.stderr)
        return 1

    print(f"DCO check PASSED for {rev_range}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
