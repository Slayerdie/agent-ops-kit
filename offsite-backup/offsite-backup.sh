#!/usr/bin/env bash
# offsite-backup: encrypted restic backup of a list of paths, with a machine-readable receipt.
#
# Works with any restic backend (rclone remotes such as Google Drive, S3-compatible, SFTP...).
# Run it from cron or a systemd timer. It never prints secret values.
#
# Config file (shell syntax, owner-only; default /etc/offsite-backup/offsite-backup.env):
#   RESTIC_REPOSITORY=...            required, e.g. rclone:gdrive:backups or s3:https://host/bucket
#   RESTIC_PASSWORD_FILE=...         required, file holding the repository password
#   OFFSITE_BACKUP_PATHS=...         required, newline-separated list of paths to back up
#   RCLONE_CONFIG / AWS_*            optional, passed through to restic
#   OFFSITE_BACKUP_KEEP_DAILY=7      optional retention (defaults 7 / 4 / 6)
#   OFFSITE_BACKUP_KEEP_WEEKLY=4
#   OFFSITE_BACKUP_KEEP_MONTHLY=6
#   OFFSITE_BACKUP_RECEIPT=...       optional path of the JSON receipt written after a fully successful run
#
# Environment overrides: OFFSITE_BACKUP_CONF, OFFSITE_BACKUP_LOCK, OFFSITE_BACKUP_RESTIC (restic binary).
#
# Exit codes: 0 ok (or already running) | 3 not configured | 4 restic missing | 5 bad password file
#             6 a backup path is missing | 7 config file writable by others | restic's own code otherwise
set -euo pipefail

CONF="${OFFSITE_BACKUP_CONF:-/etc/offsite-backup/offsite-backup.env}"
LOCK="${OFFSITE_BACKUP_LOCK:-/run/lock/offsite-backup.lock}"   # root-owned dir; never default to /tmp (symlink attacks)
RESTIC="${OFFSITE_BACKUP_RESTIC:-restic}"

exec 9>"$LOCK"
flock -n 9 || { echo "OFFSITE_BACKUP_ALREADY_RUNNING"; exit 0; }

[ -f "$CONF" ] || { echo "OFFSITE_BACKUP_NOT_CONFIGURED"; exit 3; }
# The config is sourced as shell code: refuse it if anyone but the owner can write to it.
mode="$(stat -c '%a' "$CONF")"
if [ $(( 8#$mode & 8#022 )) -ne 0 ]; then
  echo "OFFSITE_BACKUP_CONFIG_WRITABLE_BY_OTHERS"; exit 7
fi
# shellcheck disable=SC1090
source "$CONF"

: "${RESTIC_REPOSITORY:?RESTIC_REPOSITORY missing}"
: "${RESTIC_PASSWORD_FILE:?RESTIC_PASSWORD_FILE missing}"
: "${OFFSITE_BACKUP_PATHS:?OFFSITE_BACKUP_PATHS missing}"

command -v "$RESTIC" >/dev/null 2>&1 || { echo "RESTIC_NOT_INSTALLED"; exit 4; }
[ -s "$RESTIC_PASSWORD_FILE" ] || { echo "RESTIC_PASSWORD_FILE_INVALID"; exit 5; }

export RESTIC_REPOSITORY RESTIC_PASSWORD_FILE
[ -n "${RCLONE_CONFIG:-}" ] && export RCLONE_CONFIG
[ -n "${AWS_ACCESS_KEY_ID:-}" ] && export AWS_ACCESS_KEY_ID
[ -n "${AWS_SECRET_ACCESS_KEY:-}" ] && export AWS_SECRET_ACCESS_KEY
[ -n "${AWS_DEFAULT_REGION:-}" ] && export AWS_DEFAULT_REGION

paths=()
while IFS= read -r p; do
  [ -z "$p" ] && continue
  [ -e "$p" ] || { echo "OFFSITE_BACKUP_PATH_MISSING"; exit 6; }
  paths+=("$p")
done <<< "$OFFSITE_BACKUP_PATHS"
[ "${#paths[@]}" -gt 0 ] || { echo "OFFSITE_BACKUP_PATHS missing"; exit 3; }

if ! "$RESTIC" snapshots >/dev/null 2>&1; then
  "$RESTIC" init
fi

"$RESTIC" backup "${paths[@]}" --exclude '*.key' --exclude '*.pem' --exclude '*.env'

"$RESTIC" forget \
  --keep-daily "${OFFSITE_BACKUP_KEEP_DAILY:-7}" \
  --keep-weekly "${OFFSITE_BACKUP_KEEP_WEEKLY:-4}" \
  --keep-monthly "${OFFSITE_BACKUP_KEEP_MONTHLY:-6}" \
  --prune
"$RESTIC" check

# Receipt: written only after backup, retention and integrity check all succeeded,
# so its age is a reliable "last good backup" signal for monitoring.
if [ -n "${OFFSITE_BACKUP_RECEIPT:-}" ]; then
  snap_json="$("$RESTIC" snapshots --latest 1 --json 2>/dev/null || echo '[]')"
  tmp="${OFFSITE_BACKUP_RECEIPT}.tmp.$$"
  SNAP_JSON="$snap_json" python3 - > "$tmp" <<'PY'
import json, os, datetime
try:
    snaps = json.loads(os.environ.get("SNAP_JSON") or "[]")
except ValueError:
    snaps = []
last = snaps[-1] if snaps else {}
sid = last.get("short_id") or (last.get("id") or "")[:8]
print(json.dumps({
    "last_success": {
        "completed_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "snapshot_id": sid,
    },
    "integrity": "ok",
}))
PY
  mv "$tmp" "$OFFSITE_BACKUP_RECEIPT"
fi

echo "OFFSITE_BACKUP_OK"
