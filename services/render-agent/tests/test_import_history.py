import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless

import agent


class ImportHistoryTests(TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.seen = folder / "state" / "imported-demos.json"
        self.watch = folder / "downloads"
        self.watch.mkdir()
        self.mid = "1-0c204c29-ad13-43ae-bb5f-4e8fe81b96cb"
        self.demo = self.make_demo(f"{self.mid}.dem", b"original")
        self.enterContext(mock.patch.multiple(agent, SEEN=self.seen,
                                              _IMPORT_DIGEST_CACHE={}))
        self.clock = self.enterContext(mock.patch.object(agent.time, "time", return_value=1010))
        self.log = self.enterContext(mock.patch.object(agent, "log"))

    def make_demo(self, name, content):
        path = self.watch / name
        path.write_bytes(content)
        os.utime(path, (1000, 1000))
        return path

    def new_api(self, scope="a" * 64):
        api = mock.Mock()
        api.import_scope.return_value = scope
        return api

    def test_reservation_survives_crash_and_blocks_another_account(self):
        original = self.new_api()
        digest = agent.hashlib.sha256(b"original").hexdigest()

        def interrupted(path, match_id, *, expected_scope, expected_sha256, expected_signature):
            self.assertEqual(expected_signature, tuple(agent._watch_signature(path)))
            self.assertEqual((path, match_id), (self.demo, self.mid))
            self.assertEqual((expected_scope, expected_sha256), ("a" * 64, digest))
            state = json.loads(self.seen.read_text())
            entry = state["entries"][f"{self.mid}:{digest}"]
            self.assertEqual(entry["scope"], expected_scope)
            self.assertFalse(entry["done"])
            raise KeyboardInterrupt

        original.send_demo.side_effect = interrupted
        with self.assertRaises(KeyboardInterrupt):
            agent.import_downloads(original, self.watch)
        self.demo.rename(self.watch / f"{self.mid.upper()} renamed.dem")
        other = self.new_api("b" * 64)
        before = self.seen.read_bytes()
        agent.import_downloads(other, self.watch)
        other.send_demo.assert_not_called()
        self.assertEqual(self.seen.read_bytes(), before)
        restarted = self.new_api()
        agent.import_downloads(restarted, self.watch)
        restarted.send_demo.assert_called_once()

    def test_duplicate_alias_and_hot_scan_do_not_hash_or_contact_api_again(self):
        api = self.new_api()
        self.make_demo(f"{self.mid.upper()} (1).DEM", b"original")
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_called_once()
        with mock.patch.object(agent, "open", side_effect=AssertionError("rehash"), create=True):
            agent.import_downloads(api, self.watch)
        api.import_scope.assert_called_once()
        api.send_demo.assert_called_once()

    def test_large_folder_reuses_hashes_and_prunes_removed_files(self):
        api = self.new_api()
        for index in range(257):
            self.make_demo(f"{self.mid} ({index}).dem", b"original")
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_called_once()
        self.assertEqual(len(agent._IMPORT_DIGEST_CACHE), 258)
        self.demo.unlink()
        with mock.patch.object(agent, "open", side_effect=AssertionError("rehash"), create=True):
            agent.import_downloads(api, self.watch)
        self.assertNotIn(self.demo, agent._IMPORT_DIGEST_CACHE)
        api.import_scope.assert_called_once()

    def test_invalid_v2_candidate_or_deadline_pauses(self):
        self.seen.parent.mkdir()
        digest = agent.hashlib.sha256(b"original").hexdigest()
        for key, blocked_at in (
            (f"{self.mid.upper()}:{digest}", 0),
            (f"{self.mid}:{digest}", True),
            (f"{self.mid}:{digest}", 10 ** 500),
        ):
            previous = {"version": 2, "legacy": [], "entries": {
                key: {"scope": "a" * 64, "done": False, "delay": 0, "blocked_at": blocked_at},
            }}
            self.seen.write_text(json.dumps(previous))
            api = self.new_api()
            agent.import_downloads(api, self.watch)
            api.import_scope.assert_not_called()
            self.assertEqual(json.loads(self.seen.read_text()), previous)

    def test_same_name_and_mtime_replacement_is_imported_as_new_content(self):
        api = self.new_api()
        agent.import_downloads(api, self.watch)
        self.make_demo(self.demo.name, b"replaced")
        agent.import_downloads(api, self.watch)
        self.assertEqual(api.send_demo.call_count, 2)
        entries = json.loads(self.seen.read_text())["entries"]
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(row["done"] for row in entries.values()))

    @skipUnless(os.name == "nt", "Windows filesystem change time")
    def test_windows_change_time_detects_same_size_writes_with_original_mtime(self):
        original = agent._demo_path_signature(self.demo)
        with open(self.demo, "rb", opener=agent._open_demo_file) as source:
            self.assertEqual(agent._demo_handle_signature(source.fileno()), original)
        time.sleep(0.03)
        self.make_demo(self.demo.name, b"replaced")
        updated = agent._demo_path_signature(self.demo)
        self.assertEqual(updated[:4], original[:4])
        self.assertNotEqual(updated[4], original[4])
        with open(self.demo, "rb", opener=agent._open_demo_file) as source:
            self.assertEqual(agent._demo_handle_signature(source.fileno()), updated)

    def test_legacy_completed_and_pending_aliases_are_kept_quarantined(self):
        self.seen.parent.mkdir()
        old_done = [f"{self.mid.upper()} old.dem"]
        pending_id = "1-12345678-abcd-abcd-abcd-1234567890ab"
        self.make_demo(f"{pending_id} changed-name.dem", b"pending")
        self.seen.write_text(json.dumps(old_done))
        sidecar = self.seen.with_suffix(".quota-retry.json")
        sidecar.write_text(json.dumps({f"{pending_id}.dem": {"delay": 300}}))
        api = self.new_api()
        agent.import_downloads(api, self.watch)
        api.import_scope.assert_not_called()
        api.send_demo.assert_not_called()
        self.assertEqual(json.loads(self.seen.read_text()), old_done)

    def test_malformed_v2_entry_pauses_and_keeps_original(self):
        self.seen.parent.mkdir()
        previous = b'{"version":2,"legacy":[],"entries":{},"entries":{"foreign":{}}}'
        self.seen.write_bytes(previous)
        api = self.new_api()
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_not_called()
        self.assertEqual(self.seen.read_bytes(), previous)

    def test_os_lock_prevents_another_scan_from_reserving(self):
        self.seen.parent.mkdir()
        api = self.new_api()
        with self.seen.with_suffix(".lock").open("a+b") as lock:
            agent._lock_import_scan(lock)
            agent.import_downloads(api, self.watch)
        api.import_scope.assert_not_called()
        self.assertFalse(self.seen.exists())

    def test_failed_history_commit_prevents_upload(self):
        api = self.new_api()
        with mock.patch.object(agent, "_save_import_state", side_effect=OSError("disk full")):
            agent.import_downloads(api, self.watch)
        api.send_demo.assert_not_called()
        self.assertFalse(self.seen.exists())
