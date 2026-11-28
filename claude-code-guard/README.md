# claude-code-guard

A small, dependency-light **PreToolUse hook for [Claude Code](https://claude.com/claude-code)** that blocks the
tool calls you almost never want an autonomous agent to make: reading secret files, dumping environment
variables, SSH/tunnels, force-pushing, deleting branches, merging from the CLI, or recursive deletes outside temp
directories.

It is one bash script (`hooks/guard.sh`), a sample `settings.json`, and a test suite. It needs `bash`, `grep`,
`sed` and `python3` (only to parse the hook JSON).

> **This is a safety net, not a sandbox.** It matches text patterns in the command or path the agent is about to
> use. A determined or obfuscated command can get around it. Use it together with Claude Code permissions
> (`allow` / `ask` / `deny`), least-privilege credentials and, for anything serious, a real sandbox or container.

## What it blocks

| Group | Examples |
|---|---|
| Secret files | `.env`, `.env.local`, `secrets/`, `*.pem`, `*.key`, `id_rsa`, `~/.ssh/`, `~/.aws/credentials`, `~/.kube/config`, `.npmrc`, `.netrc`, `gh` token file, `/proc/*/environ` (`.env.example` is allowed) |
| Printing secrets | `printenv`, bare `env`/`set`, `echo $API_TOKEN`, `gh secret ...`, `gh auth token`, `git credential` |
| Remote access | `ssh`, `scp`, `sftp`, `mosh`, `rsync` to a host, `ngrok`, `cloudflared`, `localtunnel`, `curl ... \| sh` |
| Destructive git | force push (`--force`, `+branch`), `--mirror`, `--delete`, push to protected branches (also via `HEAD:refs/heads/main`), `stash drop`, `find -delete`, `branch -D`, `tag -d`, `reset --hard origin/...`, `clean -f`, `gh pr merge`, `gh repo delete` |
| Deletes | `rm -r...` anywhere except `/tmp`, `__pycache__`, `.pytest_cache` |
| Bad input | unparsable hook JSON is blocked (fail closed) |

Block messages go to stderr and never contain the matched value's content, only the rule name.

## Install

```bash
mkdir -p .claude/hooks
cp hooks/guard.sh .claude/hooks/guard.sh
chmod +x .claude/hooks/guard.sh
# merge the "hooks" section of examples/settings.json into .claude/settings.json
```

Exit code `2` tells Claude Code to block the call and feed the message back to the model.

## Configure

| Variable | Default | Purpose |
|---|---|---|
| `GUARD_PROTECTED_BRANCHES` | `main\|master` | branches nobody may push to directly (ERE alternation) |
| `GUARD_ALLOW_DESTRUCTIVE` | `0` | `1` switches off the destructive git / `rm -r` group (secrets stay blocked) |
| `GUARD_RULES_FILE` | `$CLAUDE_PROJECT_DIR/.claude/guard.rules` | extra project rules, one per line: `<ERE> ::: <message>` |

See `examples/guard.rules.example` for deploy-command rules (`terraform apply`, `kubectl delete`, `npm publish`).

## Test

```bash
python3 -m unittest discover -s tests -v
```

The suite runs the script against 40+ blocked and 20+ allowed tool calls, the configuration switches, the rules
file and malformed input. No network, no real secrets.

## Limits (please read)

- Pattern matching on lower-cased text: `e""nv`, base64-decoded commands, `$(...)` indirection, scripts that
  contain the forbidden command, or a tool the hook's `matcher` does not cover are **not** caught.
- It does not read file contents. A script the agent writes and then runs can do what the agent may not type.
- `env`/`set` detection is for bare dumps; `env VAR=x cmd` is allowed.
- Rules are conservative English-language shell patterns. Windows shells are not covered.
- Known false positives (blocked although harmless): the word `ssh` inside a quoted string (`echo "avoid ssh"`), and any path
  under a directory named `secrets/` (even documentation). Blocking is the safe side; use `GUARD_RULES_FILE` or run it yourself.
- A container started with a host mount (`docker run -v /:/host ...`) or reading `/proc` through other tools is not covered.

If you find a bypass that matters, please open an issue (see `../SECURITY.md`).

## License

MIT, see `../LICENSE`.
