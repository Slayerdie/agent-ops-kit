# workflow-lint

Two cheap GitHub Actions hygiene checks in one Python file (needs PyYAML).

| Rule | Why |
|---|---|
| `push-allowlist` | A `push` trigger on a workflow that is not allow-listed is usually an accident that later runs unwanted jobs or deploys. Default allow-list is empty; pass `--allow-push ci.yml,release.yml`. |
| `selfhosted-pr` | A job on a self-hosted runner that runs for `pull_request` or `pull_request_target` lets a pull request execute code on your machine. |

```bash
python3 workflow_lint.py --dir .github/workflows --allow-push ci.yml
```

Exit 0 = clean, 1 = violations, 2 = usage/parse error. Handles YAML's `on:` → `True` quirk and the string, list and
mapping forms of `on`.

## Test

```bash
python3 -B -m unittest discover -s tests -v
```

## Limits

It checks triggers and runner labels only. It does not analyse the steps, permissions, third-party action pinning
or secrets use; combine it with a full linter such as `actionlint` and with GitHub's own security settings.
`workflow_call` and runner groups chosen at runtime by expression are not resolved.
