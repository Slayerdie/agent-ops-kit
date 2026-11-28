# offsite-backup

One bash script that backs up a list of paths with [restic](https://restic.net) to any restic backend, applies
retention, verifies the repository, and writes a small JSON **receipt** only when everything succeeded.

Why the receipt: "the cron job ran" is not "a good backup exists". A monitor only has to check that the receipt
is recent (for example under 26 hours old for a nightly job) and that `integrity` is `ok`.

## Setup

1. Install restic (and rclone if you use a rclone remote such as Google Drive).
2. Create the password file once and keep a copy somewhere else. **Without it the backup cannot be restored.**
   ```bash
   install -d -m 700 /etc/offsite-backup
   head -c 48 /dev/urandom | base64 > /etc/offsite-backup/restic_password && chmod 600 /etc/offsite-backup/restic_password
   ```
3. Create `/etc/offsite-backup/offsite-backup.env` (mode 600 or stricter, see `offsite-backup.env.example`).
4. Run `sudo ./offsite-backup.sh` once by hand, then schedule it (`examples/` has a systemd service and timer).

## Requirements

Linux (GNU `stat`, `flock`), bash 4+, restic, python3. Not tested on macOS or BSD.

## Behavior

- Initialises the repository on first run, then `backup` → `forget --prune` (default keep 7 daily / 4 weekly / 6 monthly)
  → `check`.
- Always excludes `*.key`, `*.pem` and `*.env` files.
- A missing backup path **fails the run** (exit 6) instead of silently backing up less.
- The config file is shell-sourced, so a config writable by group/others is refused (exit 7).
- A second run while one is active exits 0 with `OFFSITE_BACKUP_ALREADY_RUNNING`.
- No receipt is written on any failure, so a stale receipt is itself the alarm.
- Secret values are never printed.

Exit codes: 0 ok · 3 not configured · 4 restic missing · 5 bad password file · 6 path missing · 7 unsafe config ·
otherwise restic's own code.

## Test

```bash
python3 -B -m unittest discover -s tests -v
```

The tests use a fake `restic` binary, so they need no network and no real repository.

## Limits

- It does not test restores. Schedule a periodic `restic restore` of a sample into a temp dir; an untested backup is a hope.
- It does not back up databases consistently by itself: dump first (for example `pg_dump`) and list the dump directory.
- A compromised host that can write the repository can also delete it. Use a backend or credentials with append-only
  or versioning where you can.
