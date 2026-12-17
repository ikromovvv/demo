from email.utils import formatdate
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from urllib.error import HTTPError, URLError

import agent


class WatchRetryTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.watch = root / "Downloads"
        self.watch.mkdir()
        self.seen = root / "work" / "imported-demos.json"
        self.retry = self.seen.with_suffix(".quota-retry.json")
        self.match_id = "1-abcde123-1234-1234-abcd-0123456789ab"
        self.demo = self.watch / f"{self.match_id.upper()}.dem"
        self.demo.write_bytes(b"demo")
        os.utime(self.demo, (1000, 1000))
        self.enterContext(mock.patch.multiple(agent, WATCH_DIR=self.watch, SEEN=self.seen))
        self.clock = self.enterContext(mock.patch.object(agent.time, "time", return_value=1010))
        self.log = self.enterContext(mock.patch.object(agent, "log"))

    @staticmethod
    def fail(status, payload, headers=None):
        return HTTPError("http://localhost", status, "fixture", headers or {}, BytesIO(payload))

    def test_transient_failures_survive_restart_without_logging_server_body(self):
        for error in (
            self.fail(400, b'{"code":"faceit_unavailable","detail":"private-fixture"}'),
            self.fail(400, b'{"detail":"FACEIT is unavailable right now."}'),
            self.fail(401, b"private-fixture"),
            self.fail(403, b'{"code":"authentication_failed","detail":"private-fixture"}'),
            self.fail(429, b"private-fixture"),
            self.fail(503, b"private-fixture"),
            URLError("private-fixture"),
        ):
            with self.subTest(error=error):
                self.retry.unlink(missing_ok=True)
                self.seen.unlink(missing_ok=True)
                api = mock.Mock()
                api.send_demo.side_effect = error
                agent.import_downloads(api)
                api.send_demo.assert_called_once_with(self.demo, self.match_id)
                self.assertFalse(self.seen.exists())
                restarted = mock.Mock()
                self.clock.return_value += agent.QUOTA_RETRY_SECONDS - 1
                agent.import_downloads(restarted)
                restarted.send_demo.assert_not_called()
                self.clock.return_value += 1
                agent.import_downloads(restarted)
                restarted.send_demo.assert_called_once_with(self.demo, self.match_id)
                self.assertEqual(json.loads(self.seen.read_text()), [self.demo.name])
                self.assertNotIn(self.demo.name, json.loads(self.retry.read_text()))
        self.assertNotIn("private-fixture", str(self.log.call_args_list))

    def test_retry_after_seconds_and_date_are_bounded(self):
        for header, delay in (
            ("3600", 3600),
            (formatdate(1010 + 1800, usegmt=True), 1800),
            ("999999999999999", agent.MAX_QUOTA_RETRY_SECONDS),
            ("bogus", agent.QUOTA_RETRY_SECONDS),
        ):
            with self.subTest(header=header):
                self.retry.unlink(missing_ok=True)
                api = mock.Mock()
                api.send_demo.side_effect = self.fail(429, b"", {"Retry-After": header})
                agent.import_downloads(api)
                self.assertEqual(json.loads(self.retry.read_text())[self.demo.name]["delay"], delay)

    def test_source_replaced_during_upload_stays_eligible(self):
        api = mock.Mock()
        candidate = self.watch / "replacement"
        candidate.write_bytes(b"DEMO")
        os.utime(candidate, (1000, 1000))
        api.send_demo.side_effect = lambda path, _: candidate.replace(path)
        agent.import_downloads(api)
        self.assertFalse(self.seen.exists())
        api.send_demo.side_effect = None
        agent.import_downloads(api)
        self.assertEqual(api.send_demo.call_count, 2)
        self.assertEqual(json.loads(self.seen.read_text()), [self.demo.name])

    def test_matching_directory_and_symlink_are_skipped(self):
        self.demo.unlink()
        self.demo.mkdir()
        api = mock.Mock()
        agent.import_downloads(api)
        api.send_demo.assert_not_called()
        self.demo.rmdir()
        try:
            self.demo.symlink_to(self.watch / "fixture")
        except OSError:
            self.skipTest("Symlinks require OS permissions")
        (self.watch / "fixture").write_bytes(b"demo")
        os.utime(self.watch / "fixture", (1000, 1000))
        agent.import_downloads(api)
        api.send_demo.assert_not_called()

    def test_legacy_quota_signature_still_delays_retry(self):
        info = self.demo.stat()
        self.retry.parent.mkdir()
        self.retry.write_text(json.dumps({
            self.demo.name: {"file": [info.st_mtime_ns, info.st_size], "delay": 300, "blocked_at": 1009}
        }))
        api = mock.Mock()
        agent.import_downloads(api)
        api.send_demo.assert_not_called()

    def test_faceit_link_changed_does_not_retry(self):
        api = mock.Mock()
        api.send_demo.side_effect = self.fail(403, b'{"code":"faceit_link_changed"}')
        agent.import_downloads(api)
        self.clock.return_value += agent.QUOTA_RETRY_SECONDS
        agent.import_downloads(api)
        api.send_demo.assert_called_once()

    def test_invalid_seen_records_pause_scan_and_preserve_history(self):
        self.seen.parent.mkdir()
        for contents in (
            b'["private-fixture"',
            b'{"private-fixture": true}',
            b'["private-fixture", 1]',
            b"\xff",
            b"[" * 1500 + b"]" * 1500,
        ):
            with self.subTest(contents=contents[:30]):
                self.seen.write_bytes(contents)
                api = mock.Mock()
                agent.import_downloads(api)
                api.send_demo.assert_not_called()
                self.assertEqual(self.seen.read_bytes(), contents)
                self.assertFalse(self.retry.exists())
        self.assertNotIn("private-fixture", str(self.log.call_args_list))
        self.assertIn("import history", str(self.log.call_args_list))

    def test_unreadable_seen_record_preserves_materialized_history(self):
        self.seen.parent.mkdir()
        previous = b'["already-imported.dem"]'
        self.seen.write_bytes(previous)
        api = mock.Mock()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("private-fixture")):
            agent.import_downloads(api)
        api.send_demo.assert_not_called()
        self.assertEqual(self.seen.read_bytes(), previous)
        self.assertFalse(self.retry.exists())
        self.assertNotIn("private-fixture", str(self.log.call_args_list))

    def test_deeply_nested_http_error_does_not_crash_scan(self):
        api = mock.Mock()
        api.send_demo.side_effect = self.fail(403, b"[" * 1500 + b"]" * 1500)
        agent.import_downloads(api)
        self.assertFalse(self.seen.exists())
        self.assertIn(self.demo.name, json.loads(self.retry.read_text()))
