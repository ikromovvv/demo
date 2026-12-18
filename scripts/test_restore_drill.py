from contextlib import redirect_stderr
from io import StringIO
import os
import stat
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import restore_drill as drill


class RestoreDrillTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)

    def test_supported_postgres_versions_with_packaging_suffix(self):
        self.assertEqual(drill.server_version("postgres (PostgreSQL) 16.4 (Ubuntu 16.4-1)"), "16.4")
        self.assertEqual(drill.server_version("postgres (PostgreSQL) 18.1"), "18.1")
        for text in ("postgres (PostgreSQL) 15.8", "postgres (PostgreSQL) 16.1beta", ""):
            with self.assertRaises(RuntimeError):
                drill.server_version(text)

    def test_child_environment_discards_external_service_settings(self):
        with patch.dict(os.environ, {
            "DATABASE_URL": "postgresql://outside/db", "PGHOST": "outside",
            "S3_BUCKET": "outside", "REDIS_URL": "redis://outside",
            "DJANGO_SETTINGS_MODULE": "outside", "PYTHONPATH": "outside", "DJANGO_LOAD_DOTENV": "1",
        }):
            self.assertEqual(drill.clean_env(self.workspace), {
                "HOME": str(self.workspace), "TMPDIR": str(self.workspace), "LC_ALL": "C",
                "DJANGO_LOAD_DOTENV": "0",
            })

    def test_restore_detects_missing_unexpected_and_corrupted_media(self):
        backup = self.workspace / "backup"
        backup.mkdir()
        clip = backup / "clip.mp4"
        clip.write_bytes(b"clip")
        checksums = drill.digest_tree(backup)
        target = self.workspace / "restored"
        clip.write_bytes(b"bad!")
        with self.assertRaisesRegex(RuntimeError, "Backup media checksums"):
            drill.restore_media(backup, target, checksums)
        clip.unlink()
        with self.assertRaisesRegex(RuntimeError, "Backup media checksums"):
            drill.restore_media(backup, target, checksums)
        clip.write_bytes(b"clip")
        extra = backup / "extra"
        extra.touch()
        with self.assertRaisesRegex(RuntimeError, "Backup media checksums"):
            drill.restore_media(backup, target, checksums)
        self.assertFalse(target.exists())
        extra.unlink()
        drill.restore_media(backup, target, checksums)
        self.assertEqual((target / "clip.mp4").read_bytes(), b"clip")

    def test_media_symlink_aborts_before_restore(self):
        backup = self.workspace / "backup"
        backup.mkdir()
        outside = self.workspace / "private"
        outside.write_bytes(b"outside the backup")
        try:
            (backup / "clip.mp4").symlink_to(outside)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows requires permission to create symbolic links")
            raise
        target = self.workspace / "restored"
        with self.assertRaisesRegex(RuntimeError, "Media symlink"):
            drill.restore_media(backup, target, {})
        self.assertFalse(target.exists())

    def test_media_reparse_points_rejected_before_traversal(self):
        root = self.workspace / "backup"
        root.mkdir()
        child = root / "nested"
        child.mkdir()
        original = Path.lstat
        for link in (root, child):
            def metadata(path):
                if path == link:
                    return Mock(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return original(path)

            with self.subTest(link=link), patch.object(Path, "lstat", metadata):
                with self.assertRaisesRegex(RuntimeError, "reparse point"):
                    drill.restore_media(root, self.workspace / "target", {})
                self.assertFalse((self.workspace / "target").exists())

    def test_tampered_archive_aborts_before_database_commands(self):
        archive = self.workspace / "source.dump"
        archive.write_bytes(b"custom dump")
        checksum = drill.sha256(archive)
        archive.write_bytes(b"changed dump")
        with patch.object(drill, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "Database archive checksum"):
                drill.restore_database(Path("/pg18"), {}, archive, checksum)
        run.assert_not_called()

    def test_database_guard_rejects_wrong_database_or_cluster(self):
        data = self.workspace / "pg"
        cursor = Mock()
        cursor.fetchone.return_value = (drill.TARGET, str(data))
        drill.verify_connection(cursor, drill.TARGET, data)
        for wrong_connection in (
            (drill.SOURCE, str(data)), (drill.TARGET, str(self.workspace / "outside")),
        ):
            with self.subTest(connection=wrong_connection):
                cursor.fetchone.return_value = wrong_connection
                with self.assertRaisesRegex(RuntimeError, "outside the expected drill"):
                    drill.verify_connection(cursor, drill.TARGET, data)

    def test_interrupt_reports_failure_reason(self):
        error = StringIO()
        with (
            patch.object(drill.sys, "argv", ["restore_drill.py"]),
            patch.object(drill.signal, "signal"),
            patch.object(drill, "find_tools", return_value=Path("/pg18")),
            patch.object(drill, "drill", side_effect=KeyboardInterrupt),
            redirect_stderr(error),
        ):
            with self.assertRaises(SystemExit) as result:
                drill.main()
        self.assertEqual(result.exception.code, 1)
        self.assertEqual(error.getvalue(), "Restore drill failed: interrupted\n")

    def test_cluster_stops_and_cleans_up_after_a_drill_failure(self):
        commands = []

        def run(binary, *args, env):
            commands.append((binary.name, args))
            data = self.workspace / "pg"
            if binary.name == "postgres":
                return "postgres (PostgreSQL) 18.1"
            if binary.name == "initdb":
                data.mkdir()
            if args[-1] == "start":
                self.assertIn("listen_addresses = ''", (data / "postgresql.conf").read_text())
                (data / "postmaster.pid").touch()
            if args[-1] == "stop":
                self.assertTrue((data / "postmaster.pid").exists())
                (data / "postmaster.pid").unlink()

        with patch.object(drill.tempfile, "mkdtemp", return_value=str(self.workspace)):
            with patch.object(drill, "run", side_effect=run):
                with self.assertRaises(subprocess.CalledProcessError):
                    with drill.cluster(Path("/pg18")) as (_, socket, env):
                        self.assertEqual(env["PGHOST"], str(socket))
                        self.assertTrue(socket.is_dir())
                        if os.name == "posix":
                            self.assertEqual(socket.stat().st_mode & 0o777, 0o700)
                        raise subprocess.CalledProcessError(1, "pg_restore")
        self.assertEqual(commands[-1][0], "pg_ctl")
        self.assertEqual(commands[-1][1][-1], "stop")
        self.assertFalse(self.workspace.exists())


if __name__ == "__main__":
    unittest.main()
