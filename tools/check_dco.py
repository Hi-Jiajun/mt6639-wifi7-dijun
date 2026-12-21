#!/usr/bin/env python3
"""Verify Developer Certificate of Origin (Signed-off-by) trailers in a git commit range."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys


DCO_RE = re.compile(r"^Signed-off-by:\s+\S[^<\r\n]*<[^@\s>]+@[^@\s>]+>\s*$", re.MULTILINE)
SHA40_RE = re.compile(r"^[0-9a-f]{40}\Z")
ZERO_SHA = "0" * 40
SUPPORTED_EVENTS = ("pull_request", "push", "workflow_dispatch")


def _git_cat_file_exists(repo: str, spec: str) -> bool:
    if not spec or spec.startswith("-"):
        return False
    proc = subprocess.run(
        ["git", "-C", repo, "cat-file", "-e", spec],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def commit_exists(repo: str, rev: str) -> bool:
    if not rev or rev.startswith("-"):
        return False
    return _git_cat_file_exists(repo, f"{rev}^{{commit}}")


def object_exists(repo: str, rev: str) -> bool:
    return _git_cat_file_exists(repo, rev)


def single_head_rev_range(repo: str, head: str) -> str:
    if commit_exists(repo, f"{head}~1"):
        return f"{head}~1..{head}"
    return head


def resolve_rev_range(
    repo: str,
    *,
    base: str | None,
    head: str,
    rev_range: str | None,
    event: str | None = None,
) -> tuple[str, str | None]:
    if rev_range is not None:
        if event is not None:
            raise ValueError("--range cannot be combined with --event")
        if not rev_range or rev_range.startswith("-"):
            raise ValueError(f"invalid revision range: {rev_range!r}")
        return rev_range, None

    if not head or head.startswith("-") or head == ZERO_SHA:
        raise ValueError(f"invalid head commit SHA: {head!r}")
    if not commit_exists(repo, head):
        raise ValueError(f"head commit does not exist in repository: {head}")

    if event == "pull_request":
        if base is None or base == "":
            raise ValueError("pull_request requires a non-empty --base commit SHA")
        if base.startswith("-") or base == ZERO_SHA:
            raise ValueError(f"invalid pull_request --base commit SHA: {base!r}")
        if not commit_exists(repo, base):
            raise ValueError(f"pull_request --base commit does not exist in repository: {base}")
        return f"{base}..{head}", None

    if event == "push":
        if base is None or base == "":
            raise ValueError("push requires a non-empty 40-hex --base commit SHA")
        if not SHA40_RE.match(base):
            raise ValueError(
                f"invalid push --base commit SHA (expected 40 lowercase hex chars): {base!r}"
            )
        if base == ZERO_SHA:
            warning = (
                f"push base is all-zero SHA ({base}); "
                f"falling back to HEAD-only DCO check for {head}"
            )
            return single_head_rev_range(repo, head), warning
        if commit_exists(repo, base):
            return f"{base}..{head}", None
        if object_exists(repo, base):
            raise ValueError(f"push --base {base} exists in repository but is not a commit object")
        warning = (
            f"push base {base} is missing from repository (orphan/rewritten history); "
            f"falling back to HEAD-only DCO check for {head}"
        )
        return single_head_rev_range(repo, head), warning

    if event == "workflow_dispatch":
        if base is not None:
            raise ValueError("workflow_dispatch does not accept --base")
        return single_head_rev_range(repo, head), None

    if event is not None:
        raise ValueError(f"unsupported --event value: {event!r}")

    if base is None:
        return single_head_rev_range(repo, head), None
    if base == "":
        raise ValueError("--base commit SHA must not be empty")
    if base.startswith("-"):
        raise ValueError(f"invalid --base commit SHA: {base!r}")
    if base == ZERO_SHA:
        raise ValueError("all-zero --base requires explicit --event push")
    if not commit_exists(repo, base):
        raise ValueError(f"base commit does not exist in repository: {base}")
    return f"{base}..{head}", None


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
    parser.add_argument(
        "--event",
        choices=SUPPORTED_EVENTS,
        default=None,
        help="GitHub event name; only 'push' allows zero/orphan 40-hex --base fallback to --head",
    )
    args = parser.parse_args(argv)

    try:
        rev_range, warning = resolve_rev_range(
            args.repo,
            base=args.base,
            head=args.head,
            rev_range=args.rev_range,
            event=args.event,
        )
    except ValueError as exc:
        print(f"DCO_CHECK_ERROR: {exc}", file=sys.stderr)
        return 2

    if warning:
        print(f"::warning::DCO_CHECK_WARNING: {warning}", file=sys.stderr)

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
