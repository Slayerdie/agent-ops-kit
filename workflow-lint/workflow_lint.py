#!/usr/bin/env python3
"""workflow-lint: two cheap, high-value GitHub Actions hygiene checks.

  1. push-allowlist   workflows triggered by `push` must be on an allow-list (default: none).
                      Keeps accidental CI/CD triggers from creeping into a repository.
  2. selfhosted-pr    a job on a self-hosted runner must not run for `pull_request` or
                      `pull_request_target`: a pull request can run arbitrary code on your machine.

Usage:  python3 workflow_lint.py [--dir .github/workflows] [--allow-push a.yml,b.yml]
Exit:   0 clean | 1 violations | 2 usage or parse error.
Requires PyYAML.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("workflow-lint: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(2)


def triggers(doc: dict) -> dict:
    """Normalise the `on:` key. YAML 1.1 parses a bare `on` as boolean True."""
    on = doc.get(True, doc.get("on"))
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {str(k): None for k in on}
    if isinstance(on, dict):
        return {str(k): v for k, v in on.items()}
    return {}


def is_self_hosted(job: dict) -> bool:
    ro = job.get("runs-on")
    items = ro if isinstance(ro, list) else [ro]
    if isinstance(ro, dict):  # runs-on: {group: ..., labels: ...}
        items = [ro.get("group"), *(ro.get("labels") or [])]
    return any("self-hosted" in str(x).lower() for x in items if x is not None)


def lint_file(path: Path, allow_push: set[str]) -> list[str]:
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"{path.name}: cannot parse YAML ({type(exc).__name__})"]
    if not isinstance(doc, dict):
        return [f"{path.name}: not a workflow mapping"]
    out: list[str] = []
    on = triggers(doc)
    if "push" in on and path.name not in allow_push:
        out.append(f"{path.name}: push-allowlist: 'push' trigger on a workflow that is not allow-listed")
    if "pull_request" in on or "pull_request_target" in on:
        for name, job in (doc.get("jobs") or {}).items():
            if isinstance(job, dict) and is_self_hosted(job):
                out.append(f"{path.name}: selfhosted-pr: job '{name}' runs on a self-hosted runner for pull requests")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=".github/workflows")
    ap.add_argument("--allow-push", default="", help="comma-separated workflow file names allowed to use `push`")
    args = ap.parse_args(argv)
    d = Path(args.dir)
    if not d.is_dir():
        print(f"workflow-lint: directory not found: {d}", file=sys.stderr)
        return 2
    allow = {x.strip() for x in args.allow_push.split(",") if x.strip()}
    files = sorted([*d.glob("*.yml"), *d.glob("*.yaml")])
    problems: list[str] = []
    for f in files:
        problems += lint_file(f, allow)
    for p in problems:
        print(p)
    print(f"workflow-lint: {len(files)} workflow(s) checked, {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
