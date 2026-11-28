#!/usr/bin/env bash
# claude-code-guard: a PreToolUse hook for Claude Code.
#
# Input : the hook JSON on stdin ({"tool_name": ..., "tool_input": {...}}).
# Output: exit 0 = allow; exit 2 = BLOCK (the message on stderr goes back to the model).
#
# It is a pattern-matching safety net, NOT a sandbox. See README.md "Limits".
# It never prints secret values; it only matches command/path text.
#
# Configuration (all optional):
#   GUARD_PROTECTED_BRANCHES  ERE alternation of branches nobody may push to directly
#                             (default: main|master)
#   GUARD_ALLOW_DESTRUCTIVE   set to 1 to switch off the destructive git/rm group
#   GUARD_RULES_FILE          extra rules file; default: $CLAUDE_PROJECT_DIR/.claude/guard.rules
#                             one rule per line:  <ERE on lower-cased Bash text> ::: <message>
#                             lines starting with # and blank lines are ignored
set -u

payload="$(cat)"
[ -z "$payload" ] && exit 0

parsed="$(printf '%s' "$payload" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    print("__PARSE_ERROR__"); sys.exit(0)
if not isinstance(d, dict):
    print("__PARSE_ERROR__"); sys.exit(0)
ti = d.get("tool_input") or {}
if not isinstance(ti, dict):
    ti = {}
parts = [str(d.get("tool_name", ""))]
for k in ("command", "file_path", "path", "pattern", "url", "notebook_path", "glob"):
    v = ti.get(k)
    if v:
        parts.append(str(v))
print("\x1f".join(parts))
' 2>/dev/null)"

if [ "$parsed" = "__PARSE_ERROR__" ] || [ -z "$parsed" ]; then
  echo "guard: could not parse hook input; blocked to stay on the safe side." >&2
  exit 2
fi

tool="${parsed%%$'\x1f'*}"
rest=""
[ "$parsed" != "$tool" ] && rest="${parsed#*$'\x1f'}"
text="$(printf '%s' "$rest" | tr '\037' ' ')"

block() { echo "guard: BLOCKED - $1. If this is intended, run it yourself outside the agent." >&2; exit 2; }

[ -z "$text" ] && exit 0
lc="$(printf '%s' "$text" | tr '[:upper:]' '[:lower:]')"

# 1) Secret files: .env*, secrets/, key material. Templates (.env.example) are fine.
envtoks="$(printf '%s' "$lc" | grep -oE '(^|[[:space:]/"'"'"'=:<>])\.env(\.[a-z0-9_-]+)*([[:space:]"'"'"';|&)<>*]|$)' | sed -E 's/^[^.]*//; s/[^a-z0-9_.-]+$//')"
if [ -n "$envtoks" ]; then
  while IFS= read -r t; do
    case "$t" in
      .env.example|.env.sample|.env.template) ;;
      *) block "access to an .env file" ;;
    esac
  done <<< "$envtoks"
fi
printf '%s' "$lc" | grep -Eq '(^|[[:space:]/"'"'"'])secrets/' && block "access to a secrets/ directory"
printf '%s' "$lc" | grep -Eq '\.(pem|key|p12|pfx)([[:space:]"'"'"']|$)|id_(rsa|ed25519|ecdsa)|/\.ssh/' && block "access to a key file"
printf '%s' "$lc" | grep -Eq '/\.aws/credentials|/\.config/gcloud/|/\.kube/config|/\.docker/config\.json|/\.npmrc|/\.netrc|/\.config/gh/hosts\.yml|/proc/[a-z0-9]+/environ|/etc/shadow' && block "access to a cloud/registry credential file"

if [ "$tool" = "Bash" ]; then
  # 2) Printing secret values.
  printf '%s' "$lc" | grep -Eq '(^|[;&|[:space:]])(printenv|env|set)([[:space:]]*($|[|;&>]))' && block "environment dump"
  printf '%s' "$text" | grep -Eq '(echo|printf|cat|print)[^|;&]*\$\{?[A-Z0-9_]*(TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|PRIVATE_KEY|WEBHOOK)' && block "printing a secret variable"
  printf '%s' "$lc" | grep -Eq 'gh[[:space:]]+secret|gh[[:space:]]+auth[[:space:]]+token|git[[:space:]]+config[^|;&]*credential|git[[:space:]]+credential' && block "reading stored credentials"

  # 3) Remote access and tunnels.
  printf '%s' "$lc" | grep -Eq '(^|[;&|[:space:](`"'"'"'])(ssh|scp|sftp|ssh-keyscan|sshpass|mosh)([[:space:]]|$)' && block "remote access over ssh/scp"
  printf '%s' "$lc" | grep -Eq 'rsync[^|;&]*[a-z0-9_.-]+@[a-z0-9_.-]+:|rsync[^|;&]*-e[[:space:]]*["'"'"']?ssh' && block "rsync to a remote host"
  printf '%s' "$lc" | grep -Eq '(^|[;&|[:space:]/])(cloudflared|ngrok|localtunnel|bore)([[:space:]]|$)' && block "public tunnel"
  printf '%s' "$lc" | grep -Eq '(curl|wget)[^;&]*\|[[:space:]]*(sudo[[:space:]]+)?(ba|z|da|k)?sh([[:space:]]|$)' && block "piping a download into a shell"

  if [ "${GUARD_ALLOW_DESTRUCTIVE:-0}" != "1" ]; then
    protected="${GUARD_PROTECTED_BRANCHES:-main|master}"
    # 4) Destructive git.
    printf '%s' "$lc" | grep -Eq 'git[[:space:]]+push[^|;&]*(--force|--force-with-lease|--mirror|-f([[:space:]]|$)|--delete|[[:space:]]:[a-z0-9]|[[:space:]]\+[a-z0-9])' && block "force or deleting git push"
    printf '%s' "$lc" | grep -Eq "git[[:space:]]+push[^|;&]*[[:space:]](origin[[:space:]]+)?(head:)?(refs/heads/)?(${protected})([[:space:]]|\$)" && block "direct push to a protected branch (use a branch and a pull request)"
    printf '%s' "$lc" | grep -Eq 'git[[:space:]]+(branch[[:space:]]+-d|tag[[:space:]]+-d|reset[[:space:]]+--hard[[:space:]]+origin|clean[[:space:]]+-[a-z]*f)' && block "branch/tag deletion or forced clean"
    printf '%s' "$lc" | grep -Eq 'git[[:space:]]+stash[[:space:]]+(drop|clear)|(^|[;&|[:space:]])find[[:space:]][^|;&]*(-delete|-exec[[:space:]]+rm)' && block "stash drop or find-based delete"
    printf '%s' "$lc" | grep -Eq 'gh[[:space:]]+(pr[[:space:]]+merge|repo[[:space:]]+delete|release[[:space:]]+delete)' && block "merge or delete through gh (needs a human)"
    # 5) Recursive delete: only temp dirs and caches are allowed.
    if printf '%s' "$lc" | grep -Eq '(^|[;&|[:space:]])rm[[:space:]]+-[a-z]*r'; then
      # shellcheck disable=SC2016
      printf '%s' "$lc" | grep -Eq 'rm[[:space:]]+-[a-z]*r[a-z]*[[:space:]]+("|'"'"')?(/tmp/|\$tmpdir|\$\{?tmp|\./?__pycache__|\.pytest_cache|\./?node_modules/\.cache)' || block "recursive delete (only /tmp, caches allowed)"
    fi
  fi

  # 6) Project-specific extra rules.
  rules="${GUARD_RULES_FILE:-${CLAUDE_PROJECT_DIR:-.}/.claude/guard.rules}"
  if [ -f "$rules" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      case "$line" in ''|'#'*) continue ;; esac
      case "$line" in *' ::: '*) ;; *) continue ;; esac
      pat="${line%% ::: *}"
      msg="${line#* ::: }"
      printf '%s' "$lc" | grep -Eq -- "$pat" && block "$msg"
    done < "$rules"
  fi
fi

exit 0
