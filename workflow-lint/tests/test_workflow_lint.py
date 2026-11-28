"""Tests for workflow_lint.py. Run: python3 -m unittest discover -s tests -v"""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workflow_lint as wl  # noqa: E402


def run(files: dict[str, str], *extra: str) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as d:
        for name, body in files.items():
            (Path(d) / name).write_text(body, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = wl.main(["--dir", d, *extra])
        return rc, buf.getvalue()


PUSH = "on:\n  push:\n    branches: [main]\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps: [{run: echo}]\n"
DISPATCH = "on: workflow_dispatch\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps: [{run: echo}]\n"
SH_PR = "on: pull_request\njobs:\n  a:\n    runs-on: [self-hosted, linux]\n    steps: [{run: echo}]\n"
SH_PRT = "on:\n  pull_request_target:\njobs:\n  b:\n    runs-on: self-hosted\n    steps: [{run: echo}]\n"
SH_DISPATCH = "on: workflow_dispatch\njobs:\n  a:\n    runs-on: [self-hosted]\n    steps: [{run: echo}]\n"
HOSTED_PR = "on: [push, pull_request]\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps: [{run: echo}]\n"


class LintTest(unittest.TestCase):
    def test_clean(self):
        rc, out = run({"a.yml": DISPATCH, "b.yml": SH_DISPATCH})
        self.assertEqual(rc, 0)
        self.assertIn("0 problem", out)

    def test_push_not_allowed(self):
        rc, out = run({"ci.yml": PUSH})
        self.assertEqual(rc, 1)
        self.assertIn("push-allowlist", out)

    def test_push_allowed(self):
        rc, _ = run({"ci.yml": PUSH}, "--allow-push", "ci.yml")
        self.assertEqual(rc, 0)

    def test_list_form_push_detected(self):
        rc, out = run({"x.yml": HOSTED_PR})
        self.assertEqual(rc, 1)
        self.assertIn("push-allowlist", out)

    def test_selfhosted_on_pull_request(self):
        rc, out = run({"a.yml": SH_PR})
        self.assertEqual(rc, 1)
        self.assertIn("selfhosted-pr", out)

    def test_selfhosted_on_pull_request_target(self):
        rc, out = run({"a.yml": SH_PRT})
        self.assertEqual(rc, 1)
        self.assertIn("job 'b'", out)

    def test_hosted_runner_on_pull_request_is_fine(self):
        rc, _ = run({"a.yml": HOSTED_PR}, "--allow-push", "a.yml")
        self.assertEqual(rc, 0)

    def test_bad_yaml_reported(self):
        rc, out = run({"a.yml": "on: [unclosed\n"})
        self.assertEqual(rc, 1)
        self.assertIn("cannot parse", out)

    def test_missing_dir(self):
        self.assertEqual(wl.main(["--dir", "/nonexistent/dir/xyz"]), 2)

    def test_yaml_extension_and_empty_dir(self):
        rc, out = run({"a.yaml": PUSH})
        self.assertEqual(rc, 1)
        rc, out = run({})
        self.assertEqual(rc, 0)
        self.assertIn("0 workflow", out)


if __name__ == "__main__":
    unittest.main()
