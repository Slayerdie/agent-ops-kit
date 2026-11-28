# agent-ops-kit

Small, tested building blocks for running **autonomous coding agents** and the servers they touch with fewer surprises.
Each tool is standalone (bash or Python, no framework), has its own tests, and states its limits plainly.

| Tool | What it does | Needs |
|---|---|---|
| [`claude-code-guard`](claude-code-guard/) | PreToolUse hook for [Claude Code](https://claude.com/claude-code): blocks secret-file reads, env dumps, ssh/tunnels, force-pushes, branch deletes and risky recursive deletes. | bash, grep, sed, python3 |
| [`offsite-backup`](offsite-backup/) | Encrypted [restic](https://restic.net) backup of a path list to any restic backend (Google Drive via rclone, S3, SFTP), retention, integrity check, and a JSON receipt whose age is a reliable "last good backup" signal. | Linux, bash, restic, python3 |
| [`workflow-lint`](workflow-lint/) | Two GitHub Actions hygiene checks: `push` triggers only on an allow-list; no self-hosted runner jobs on pull requests. | python3, PyYAML |

## Status and honesty

Early (v0.1). Extracted from a real single-maintainer automation setup and rewritten to be generic.
These tools reduce accidents; they are **not** a security boundary or a substitute for least-privilege credentials,
a sandbox, or restore drills. Read each tool's "Limits" section before relying on it.

## Test everything

```bash
pip install pyyaml
python3 -B -m unittest discover -s claude-code-guard/tests -v
python3 -B -m unittest discover -s offsite-backup/tests -v
python3 -B -m unittest discover -s workflow-lint/tests -v
```

No network and no real secrets are needed. CI runs the same commands (`.github/workflows/test.yml`).

## Contributing, security, license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). MIT licensed ([LICENSE](LICENSE)).
