"""Regression tests for tools/check_dco.py and .github/workflows/dco.yml."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest


REPO = Path(__file__).resolve().parents[1]
DCO_CHECK = REPO / "tools/check_dco.py"
DCO_WORKFLOW = REPO / ".github/workflows/dco.yml"
ZERO_SHA = "0" * 40
ORPHAN_SHA = "3c26039c5f0f1234567890abcdef1234567890ab"


def _extract_dco_run_script(workflow_text: str) -> str:
    """Extract the 'Verify Signed-off-by (DCO)' step run block without requiring PyYAML."""
    lines = workflow_text.splitlines()
    in_step = False
    run_indent: int | None = None
    body: list[str] = []
    for line in lines:
        if not in_step:
            if line.strip() == "- name: Verify Signed-off-by (DCO)":
                in_step = True
            continue
        if run_indent is None:
            stripped = line.lstrip(" ")
            if stripped.startswith("- name:") or stripped.startswith("- uses:"):
                break
            if stripped == "run: |":
                run_indent = len(line) - len(stripped)
            continue
        if line.strip() == "":
            body.append("")
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent <= run_indent:
            break
        body.append(line)
    if not body:
        raise AssertionError("Could not locate 'run: |' block in Verify Signed-off-by (DCO) step")
    return textwrap.dedent("\n".join(body)).rstrip() + "\n"


def _git_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "GIT_AUTHOR_NAME": "Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.org",
            "GIT_COMMITTER_NAME": "Tester",
            "GIT_COMMITTER_EMAIL": "tester@example.org",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return env


def _commit(repo: Path, filename: str, content: str, message: str, *, signoff: bool) -> str:
    (repo / filename).write_text(content, encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", filename], check=True, capture_output=True)
    cmd = ["git", "-C", str(repo), "commit"]
    if signoff:
        cmd.append("-s")
    cmd.extend(["-m", message])
    subprocess.run(cmd, check=True, env=_git_env(), capture_output=True)
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()


class CheckDcoTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="mt6639-dco-test-")
        self.repo = Path(self._tmp.name)
        subprocess.run(["git", "init", "-b", "main", str(self.repo)], check=True, capture_output=True)
        tools_dir = self.repo / "tools"
        tools_dir.mkdir()
        shutil.copy2(DCO_CHECK, tools_dir / "check_dco.py")
        self.workflow_text = DCO_WORKFLOW.read_text(encoding="utf-8")
        self.workflow_script = _extract_dco_run_script(self.workflow_text)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_workflow(
        self,
        *,
        event_name: str,
        pr_base: str = "",
        pr_head: str = "",
        push_before: str = "",
        push_after: str = "",
    ) -> subprocess.CompletedProcess[str]:
        env = _git_env()
        env.update(
            {
                "EVENT_NAME": event_name,
                "PR_BASE": pr_base,
                "PR_HEAD": pr_head,
                "PUSH_BEFORE": push_before,
                "PUSH_AFTER": push_after,
            }
        )
        return subprocess.run(
            ["sh", "-c", self.workflow_script],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
        )

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(DCO_CHECK), "--repo", str(self.repo), *args],
            env=_git_env(),
            capture_output=True,
            text=True,
        )

    def test_workflow_structure_and_yaml_alignment(self) -> None:
        self.assertIn("fetch-depth: 0", self.workflow_text)
        self.assertIn("pull_request:", self.workflow_text)
        self.assertIn("push:", self.workflow_text)
        self.assertIn("workflow_dispatch:", self.workflow_text)
        self.assertIn("python3 tools/check_dco.py --event pull_request", self.workflow_script)
        self.assertIn("python3 tools/check_dco.py --event push", self.workflow_script)
        self.assertIn("python3 tools/check_dco.py --event workflow_dispatch", self.workflow_script)
        self.assertIn("unsupported event", self.workflow_script)

        try:
            import yaml  # type: ignore[import-untyped]
        except ModuleNotFoundError:
            return
        parsed = yaml.safe_load(self.workflow_text)
        self.assertIsInstance(parsed, dict)
        steps = parsed["jobs"]["dco"]["steps"]
        dco_steps = [s for s in steps if s.get("name") == "Verify Signed-off-by (DCO)"]
        self.assertEqual(len(dco_steps), 1)
        self.assertEqual(dco_steps[0]["run"], self.workflow_script)
        self.assertEqual(steps[0]["with"]["fetch-depth"], 0)

    def test_push_multi_commit_all_signed_passes(self) -> None:
        base = _commit(self.repo, "a.txt", "base\n", "chore: base", signoff=True)
        _commit(self.repo, "b.txt", "one\n", "feat: one", signoff=True)
        head = _commit(self.repo, "c.txt", "two\n", "feat: two", signoff=True)

        res = self._run_workflow(event_name="push", push_before=base, push_after=head)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn(f"DCO check PASSED for {base}..{head}", res.stdout)
        self.assertNotIn("DCO_CHECK_WARNING", res.stderr)

    def test_push_multi_commit_missing_signoff_in_earlier_commit_fails(self) -> None:
        base = _commit(self.repo, "a.txt", "base\n", "chore: base", signoff=True)
        early = _commit(self.repo, "b.txt", "unsigned\n", "fix: unsigned", signoff=False)
        head = _commit(self.repo, "c.txt", "signed\n", "fix: signed head", signoff=True)

        res = self._run_workflow(event_name="push", push_before=base, push_after=head)
        self.assertEqual(res.returncode, 1)
        self.assertIn(early[:12], res.stderr)
        self.assertIn("fix: unsigned", res.stderr)

    def test_push_zero_base_checks_head_only(self) -> None:
        # Root commit (no parent) signed -> PASS; parent unsigned + signed HEAD -> PASS; unsigned HEAD -> FAIL.
        root_signed = _commit(self.repo, "a.txt", "root\n", "chore: root", signoff=True)
        res_root_ok = self._run_workflow(event_name="push", push_before=ZERO_SHA, push_after=root_signed)
        self.assertEqual(res_root_ok.returncode, 0, res_root_ok.stderr)
        self.assertIn("all-zero SHA", res_root_ok.stderr)
        self.assertIn("falling back", res_root_ok.stderr)

        _commit(self.repo, "b.txt", "unsigned parent\n", "fix: unsigned parent", signoff=False)
        head_signed = _commit(self.repo, "c.txt", "signed head\n", "feat: signed head", signoff=True)
        res_ok = self._run_workflow(event_name="push", push_before=ZERO_SHA, push_after=head_signed)
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
        self.assertIn("all-zero SHA", res_ok.stderr)

        head_unsigned = _commit(self.repo, "d.txt", "unsigned head\n", "feat: unsigned head", signoff=False)
        res_bad = self._run_workflow(event_name="push", push_before=ZERO_SHA, push_after=head_unsigned)
        self.assertEqual(res_bad.returncode, 1)
        self.assertIn("all-zero SHA", res_bad.stderr)
        self.assertIn(head_unsigned[:12], res_bad.stderr)

    def test_push_zero_base_root_commit_unsigned_fails(self) -> None:
        root_unsigned = _commit(self.repo, "a.txt", "root\n", "chore: root unsigned", signoff=False)
        res = self._run_workflow(event_name="push", push_before=ZERO_SHA, push_after=root_unsigned)
        self.assertEqual(res.returncode, 1)
        self.assertIn(root_unsigned[:12], res.stderr)

    def test_push_orphan_sha40_base_fallback_and_warning(self) -> None:
        _commit(self.repo, "a.txt", "unsigned ancestor\n", "chore: unsigned ancestor", signoff=False)
        head_signed = _commit(self.repo, "b.txt", "signed\n", "feat: rewritten signed", signoff=True)

        res_ok = self._run_workflow(event_name="push", push_before=ORPHAN_SHA, push_after=head_signed)
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
        self.assertIn("DCO_CHECK_WARNING", res_ok.stderr)
        self.assertIn(ORPHAN_SHA, res_ok.stderr)
        self.assertIn("falling back", res_ok.stderr)
        self.assertIn("DCO check PASSED", res_ok.stdout)

        head_unsigned = _commit(self.repo, "c.txt", "unsigned\n", "feat: rewritten unsigned", signoff=False)
        res_bad = self._run_workflow(event_name="push", push_before=ORPHAN_SHA, push_after=head_unsigned)
        self.assertEqual(res_bad.returncode, 1)
        self.assertIn("DCO_CHECK_WARNING", res_bad.stderr)
        self.assertIn(head_unsigned[:12], res_bad.stderr)

    def test_push_orphan_base_with_missing_or_zero_head_fails(self) -> None:
        _commit(self.repo, "a.txt", "base\n", "chore: base", signoff=True)
        missing_head = "deadbeef" * 5
        for bad_head in ("", ZERO_SHA, missing_head):
            res = self._run_workflow(event_name="push", push_before=ORPHAN_SHA, push_after=bad_head)
            self.assertEqual(res.returncode, 2, (bad_head, res.stdout, res.stderr))

    def test_push_invalid_base_format_fails_without_fallback(self) -> None:
        head = _commit(self.repo, "a.txt", "signed\n", "chore: signed", signoff=True)
        blob_sha = subprocess.check_output(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD:a.txt"], text=True
        ).strip()
        invalid_bases = [
            "",
            "not-a-sha",
            ORPHAN_SHA[:12],
            ORPHAN_SHA + "a",
            ORPHAN_SHA.upper(),
            ORPHAN_SHA + "\n",
            f" {ORPHAN_SHA}",
            "HEAD",
            "--all",
            blob_sha,
        ]
        for bad_base in invalid_bases:
            with self.subTest(bad_base=bad_base):
                res = self._run_workflow(event_name="push", push_before=bad_base, push_after=head)
                self.assertEqual(res.returncode, 2, (bad_base, res.stdout, res.stderr))
                self.assertNotIn("DCO_CHECK_WARNING", res.stderr)
                self.assertNotIn("DCO check PASSED", res.stdout)

    def test_pull_request_never_relaxes_invalid_or_orphan_base(self) -> None:
        base = _commit(self.repo, "a.txt", "base\n", "chore: base", signoff=True)
        head = _commit(self.repo, "b.txt", "signed\n", "feat: signed", signoff=True)

        res_ok = self._run_workflow(event_name="pull_request", pr_base=base, pr_head=head)
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

        for bad_base in (ORPHAN_SHA, ZERO_SHA, "", "not-a-sha"):
            with self.subTest(bad_base=bad_base):
                res = self._run_workflow(event_name="pull_request", pr_base=bad_base, pr_head=head)
                self.assertEqual(res.returncode, 2, (bad_base, res.stdout, res.stderr))
                self.assertNotIn("DCO_CHECK_WARNING", res.stderr)

    def test_default_cli_contract_never_silently_downgrades_base(self) -> None:
        base = _commit(self.repo, "a.txt", "base\n", "chore: base", signoff=True)
        head = _commit(self.repo, "b.txt", "signed\n", "feat: signed", signoff=True)

        res_ok = self._run_cli("--base", base, "--head", head)
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

        res_head_only = self._run_cli("--head", head)
        self.assertEqual(res_head_only.returncode, 0, res_head_only.stderr)

        for bad_base in (ORPHAN_SHA, ZERO_SHA, "", "not-a-sha"):
            with self.subTest(bad_base=bad_base):
                res = self._run_cli(f"--base={bad_base}", "--head", head)
                self.assertEqual(res.returncode, 2, (bad_base, res.stdout, res.stderr))
                self.assertNotIn("DCO_CHECK_WARNING", res.stderr)

        res_mix = self._run_cli("--event", "push", "--range", f"{base}..{head}", "--base", ORPHAN_SHA, "--head", head)
        self.assertEqual(res_mix.returncode, 2)

    def test_workflow_dispatch_and_unsupported_event(self) -> None:
        head_signed = _commit(self.repo, "a.txt", "signed\n", "chore: signed", signoff=True)
        res_ok = self._run_workflow(event_name="workflow_dispatch", push_after=head_signed)
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

        res_bad_event = self._run_workflow(event_name="schedule", push_after=head_signed)
        self.assertEqual(res_bad_event.returncode, 2)
        self.assertIn("unsupported event", res_bad_event.stderr)

        res_dispatch_with_base = self._run_cli("--event", "workflow_dispatch", "--base", ORPHAN_SHA, "--head", head_signed)
        self.assertEqual(res_dispatch_with_base.returncode, 2)

    def test_missing_repo_does_not_trigger_orphan_fallback(self) -> None:
        head = _commit(self.repo, "a.txt", "signed\n", "chore: signed", signoff=True)
        missing_repo = self.repo / "nonexistent-repo"
        res = subprocess.run(
            [
                sys.executable,
                "-B",
                str(DCO_CHECK),
                "--repo",
                str(missing_repo),
                "--event",
                "push",
                "--base",
                ORPHAN_SHA,
                "--head",
                head,
            ],
            env=_git_env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 2)
        self.assertNotIn("DCO_CHECK_WARNING", res.stderr)


if __name__ == "__main__":
    unittest.main()
