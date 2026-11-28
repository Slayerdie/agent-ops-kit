"""Tests for offsite-backup.sh using a fake restic binary. No network, no real restic needed.

Run: python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "offsite-backup.sh"

FAKE_RESTIC = r"""#!/usr/bin/env bash
# fake restic: logs every call; "snapshots" fails until "init" has run (unless FAKE_HAS_REPO=1)
echo "$*" >> "$FAKE_LOG"
case "$1" in
  snapshots)
    if [ "${2:-}" = "--latest" ]; then echo '[{"id":"abcdef0123456789","short_id":"abcdef01"}]'; exit 0; fi
    [ -f "$FAKE_STATE" ] || [ "${FAKE_HAS_REPO:-0}" = "1" ] || exit 1
    exit 0 ;;
  init) touch "$FAKE_STATE"; exit 0 ;;
  check) [ "${FAKE_CHECK_FAIL:-0}" = "1" ] && exit 9; exit 0 ;;
  *) exit 0 ;;
esac
"""


class Env:
    def __init__(self, td: Path, paths: str | None = None, extra: str = "", mode: int = 0o600):
        self.td = td
        self.data = td / "data"
        self.data.mkdir()
        (self.data / "a.txt").write_text("x")
        self.log = td / "restic.log"
        self.state = td / "state"
        self.receipt = td / "receipt.json"
        fake = td / "restic"
        fake.write_text(FAKE_RESTIC)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        pw = td / "pw"
        pw.write_text("not-a-real-password")
        paths = paths if paths is not None else str(self.data)
        self.conf = td / "backup.env"
        self.conf.write_text(
            f"RESTIC_REPOSITORY=rclone:remote:repo\nRESTIC_PASSWORD_FILE={pw}\n"
            f"OFFSITE_BACKUP_PATHS='{paths}'\nOFFSITE_BACKUP_RECEIPT={self.receipt}\n{extra}"
        )
        self.conf.chmod(mode)

    def run(self, **env) -> subprocess.CompletedProcess:
        e = {
            **os.environ,
            "OFFSITE_BACKUP_CONF": str(self.conf),
            "OFFSITE_BACKUP_LOCK": str(self.td / "lock"),
            "OFFSITE_BACKUP_RESTIC": str(self.td / "restic"),
            "FAKE_LOG": str(self.log),
            "FAKE_STATE": str(self.state),
            **env,
        }
        return subprocess.run(["bash", str(SCRIPT)], text=True, capture_output=True, timeout=30, env=e)

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []


class BackupTest(unittest.TestCase):
    def test_success_flow_and_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            p = e.run()
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("OFFSITE_BACKUP_OK", p.stdout)
            calls = e.calls()
            self.assertTrue(any(c.startswith("init") for c in calls))       # new repo is initialised
            backup = next(c for c in calls if c.startswith("backup"))
            self.assertIn(str(e.data), backup)
            for pat in ("*.key", "*.pem", "*.env"):
                self.assertIn(pat, backup)
            forget = next(c for c in calls if c.startswith("forget"))
            self.assertIn("--keep-daily 7", forget)
            self.assertIn("--keep-weekly 4", forget)
            self.assertIn("--keep-monthly 6", forget)
            self.assertIn("--prune", forget)
            self.assertTrue(any(c.startswith("check") for c in calls))
            r = json.loads(e.receipt.read_text())
            self.assertEqual(r["last_success"]["snapshot_id"], "abcdef01")
            self.assertEqual(r["integrity"], "ok")
            self.assertRegex(r["last_success"]["completed_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_existing_repo_is_not_reinitialised(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            p = e.run(FAKE_HAS_REPO="1")
            self.assertEqual(p.returncode, 0)
            self.assertFalse(any(c.startswith("init") for c in e.calls()))

    def test_retention_is_configurable(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d), extra="OFFSITE_BACKUP_KEEP_DAILY=3\nOFFSITE_BACKUP_KEEP_MONTHLY=12\n")
            self.assertEqual(e.run().returncode, 0)
            forget = next(c for c in e.calls() if c.startswith("forget"))
            self.assertIn("--keep-daily 3", forget)
            self.assertIn("--keep-monthly 12", forget)

    def test_multiple_paths(self):
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            (td / "second").mkdir()
            e = Env(td, paths=f"{td / 'data'}\n{td / 'second'}")
            self.assertEqual(e.run().returncode, 0)
            backup = next(c for c in e.calls() if c.startswith("backup"))
            self.assertIn(str(td / "second"), backup)

    def test_path_with_spaces(self):
        with tempfile.TemporaryDirectory() as d:
            td = Path(d)
            (td / "my data").mkdir()
            e = Env(td, paths=str(td / "my data"))
            self.assertEqual(e.run().returncode, 0)
            backup = next(c for c in e.calls() if c.startswith("backup"))
            self.assertIn(str(td / "my data"), backup)

    def test_default_lock_is_not_in_tmp(self):
        self.assertNotIn("/tmp/", [l for l in SCRIPT.read_text().splitlines() if l.startswith("LOCK=")][0].split(":-")[1])

    def test_not_configured(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            e.conf.unlink()
            p = e.run()
            self.assertEqual(p.returncode, 3)
            self.assertIn("NOT_CONFIGURED", p.stdout)

    def test_missing_path_fails_loudly_and_writes_no_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d), paths="/nonexistent/path/xyz")
            p = e.run()
            self.assertEqual(p.returncode, 6)
            self.assertFalse(e.receipt.exists())
            self.assertFalse(any(c.startswith("backup") for c in e.calls()))

    def test_failed_check_means_no_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            p = e.run(FAKE_CHECK_FAIL="1")
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(e.receipt.exists())
            self.assertNotIn("OFFSITE_BACKUP_OK", p.stdout)

    def test_config_writable_by_others_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d), mode=0o666)
            p = e.run()
            self.assertEqual(p.returncode, 7)
            self.assertEqual(e.calls(), [])

    def test_missing_restic_binary(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            p = e.run(OFFSITE_BACKUP_RESTIC="/nonexistent/restic")
            self.assertEqual(p.returncode, 4)

    def test_empty_password_file(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            (Path(d) / "pw").write_text("")
            self.assertEqual(e.run().returncode, 5)

    def test_second_run_while_locked_exits_zero(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            holder = subprocess.Popen(["bash", "-c", f"exec 9>'{Path(d) / 'lock'}'; flock -n 9; sleep 5"])
            try:
                import time
                time.sleep(0.5)
                p = e.run()
                self.assertEqual(p.returncode, 0)
                self.assertIn("ALREADY_RUNNING", p.stdout)
                self.assertEqual(e.calls(), [])
            finally:
                holder.kill()
                holder.wait()

    def test_password_never_printed(self):
        with tempfile.TemporaryDirectory() as d:
            e = Env(Path(d))
            p = e.run()
            self.assertNotIn("not-a-real-password", p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
