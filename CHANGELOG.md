# Changelog

## 0.1.0 - 2026-11-28

First public release.

- `claude-code-guard`: PreToolUse hook for Claude Code (secret files, env dumps, ssh/tunnels, force-push, curl|sh, risky deletes).
- `offsite-backup`: encrypted restic backup with retention, integrity check and a JSON receipt.
- `workflow-lint`: push-trigger allow-list and self-hosted-runner-on-pull-request checks.
- 36 offline tests and CI; outside-in review fixes included (protected-branch refspec bypass, `+refspec` force push,
  `--mirror`, quoted `ssh`, `/run/lock` lock default).
