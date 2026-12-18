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
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.watch = root / "Downloads"
        self.watch.mkdir()
        self.seen = root / "work" / "imported-demos.json"
        self.retry = self.seen.with_suffix(".quota-retry.json")
        self.match_id = "1-abcde123-1234-1234-abcd-0123456789ab"
        self.demo = self.watch / f"{self.match_id.upper()}.dem"
        self.demo.write_bytes(b"demo")
        os.utime(self.demo, (1000, 1000))
        self.enterContext(mock.patch.multiple(agent, SEEN=self.seen))
        self.clock = self.enterContext(mock.patch.object(agent.time, "time", return_value=1010))
        self.log = self.enterContext(mock.patch.object(agent, "log"))

    def new_api(self, scope="a" * 64):
        api = mock.Mock()
        api.import_scope.return_value = scope
        return api

    def demo_digest(self):
        return agent.hashlib.sha256(self.demo.read_bytes()).hexdigest()

    def history(self):
        return json.loads(self.seen.read_text())["entries"]

    def entry(self):
        return self.history()[f"{self.match_id}:{self.demo_digest()}"]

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
                api = self.new_api()
                api.send_demo.side_effect = error
                agent.import_downloads(api, self.watch)
                api.send_demo.assert_called_once_with(self.demo, self.match_id, expected_scope="a" * 64, expected_sha256=self.demo_digest(),
                                                     expected_signature=tuple(agent._watch_signature(self.demo)))
                self.assertFalse(self.entry()["done"])
                restarted = self.new_api()
                self.clock.return_value += agent.QUOTA_RETRY_SECONDS - 1
                agent.import_downloads(restarted, self.watch)
                restarted.send_demo.assert_not_called()
                self.clock.return_value += 1
                agent.import_downloads(restarted, self.watch)
                restarted.send_demo.assert_called_once_with(self.demo, self.match_id, expected_scope="a" * 64, expected_sha256=self.demo_digest(),
                                                     expected_signature=tuple(agent._watch_signature(self.demo)))
                self.assertTrue(self.entry()["done"])
        self.assertNotIn("private-fixture", str(self.log.call_args_list))

    def test_retry_after_seconds_and_date_are_bounded(self):
        for header, delay in (
            ("3600", 3600),
            (formatdate(1010 + 1800, usegmt=True), 1800),
            ("999999999999999", agent.MAX_QUOTA_RETRY_SECONDS),
            ("bogus", agent.QUOTA_RETRY_SECONDS),
        ):
            with self.subTest(header=header):
                self.seen.unlink(missing_ok=True)
                api = self.new_api()
                api.send_demo.side_effect = self.fail(429, b"", {"Retry-After": header})
                agent.import_downloads(api, self.watch)
                self.assertEqual(self.entry()["delay"], delay)

    def test_source_replaced_during_upload_stays_eligible(self):
        api = self.new_api()
        candidate = self.watch / "replacement"
        candidate.write_bytes(b"DEMO")
        os.utime(candidate, (1000, 1000))
        api.send_demo.side_effect = lambda path, *_, **__: candidate.replace(path)
        agent.import_downloads(api, self.watch)
        self.assertFalse(next(iter(self.history().values()))["done"])
        api.send_demo.side_effect = None
        agent.import_downloads(api, self.watch)
        self.assertEqual(api.send_demo.call_count, 2)
        self.assertTrue(self.entry()["done"])

    def test_matching_directory_and_symlink_are_skipped(self):
        self.demo.unlink()
        self.demo.mkdir()
        api = self.new_api()
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_not_called()
        self.demo.rmdir()
        try:
            self.demo.symlink_to(self.watch / "fixture")
        except OSError:
            self.skipTest("Symlinks require OS permissions")
        (self.watch / "fixture").write_bytes(b"demo")
        os.utime(self.watch / "fixture", (1000, 1000))
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_not_called()

    def test_legacy_pending_retry_remains_blocked_after_deadline(self):
        info = self.demo.stat()
        self.retry.parent.mkdir()
        self.retry.write_text(json.dumps({
            self.demo.name: {"file": [info.st_mtime_ns, info.st_size], "delay": 300, "blocked_at": 1009}
        }))
        api = self.new_api()
        agent.import_downloads(api, self.watch)
        self.clock.return_value += agent.MAX_QUOTA_RETRY_SECONDS
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_not_called()

    def test_faceit_link_changed_does_not_retry(self):
        api = self.new_api()
        api.send_demo.side_effect = self.fail(403, b'{"code":"faceit_link_changed"}')
        agent.import_downloads(api, self.watch)
        self.clock.return_value += agent.QUOTA_RETRY_SECONDS
        agent.import_downloads(api, self.watch)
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
                api = self.new_api()
                agent.import_downloads(api, self.watch)
                api.send_demo.assert_not_called()
                self.assertEqual(self.seen.read_bytes(), contents)
                self.assertFalse(self.retry.exists())
        self.assertNotIn("private-fixture", str(self.log.call_args_list))
        self.assertIn("import history", str(self.log.call_args_list))

    def test_unreadable_seen_record_preserves_materialized_history(self):
        self.seen.parent.mkdir()
        previous = b'["already-imported.dem"]'
        self.seen.write_bytes(previous)
        api = self.new_api()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("private-fixture")):
            agent.import_downloads(api, self.watch)
        api.send_demo.assert_not_called()
        self.assertEqual(self.seen.read_bytes(), previous)
        self.assertFalse(self.retry.exists())
        self.assertNotIn("private-fixture", str(self.log.call_args_list))

    def test_deeply_nested_http_error_does_not_crash_scan(self):
        api = self.new_api()
        api.send_demo.side_effect = self.fail(403, b"[" * 1500 + b"]" * 1500)
        agent.import_downloads(api, self.watch)
        self.assertFalse(self.entry()["done"])
        self.assertEqual(self.entry()["delay"], agent.QUOTA_RETRY_SECONDS)
