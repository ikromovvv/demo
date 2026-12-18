import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent  # noqa: E402
import autostart  # noqa: E402
import secure_store  # noqa: E402


class FakeWinreg:
    """In-memory stand-in so the test never touches the real registry."""
    HKEY_CURRENT_USER, REG_SZ, KEY_SET_VALUE = object(), 1, 2

    def __init__(self):
        self.values = {}

    class _K:
        def __init__(s, reg): s.reg = reg
        def __enter__(s): return s
        def __exit__(s, *a): return False

    def CreateKey(self, root, path): return self._K(self)
    def OpenKey(self, root, path, res=0, access=0): return self._K(self)
    def SetValueEx(self, k, name, r, t, v): self.values[name] = v
    def DeleteValue(self, k, name):
        if name not in self.values: raise FileNotFoundError
        del self.values[name]
    def QueryValueEx(self, k, name):
        if name not in self.values: raise FileNotFoundError
        return self.values[name], 1


class SecureStoreTests(unittest.TestCase):
    def setUp(self):
        self.p = Path(tempfile.mkdtemp()) / "device.json"
        self.dev = {"access": "A" * 20, "refresh": "SECRET-REFRESH-TOKEN", "expires_at": 123.0}

    def test_round_trip_and_not_readable_as_plain_text(self):
        secure_store.save(self.p, self.dev)
        self.assertEqual(secure_store.load(self.p), self.dev)
        if secure_store.available():
            self.assertNotIn("SECRET-REFRESH-TOKEN", self.p.read_text())
            self.assertIn("dpapi", json.loads(self.p.read_text()))

    def test_missing_corrupt_and_tampered_files_mean_link_again(self):
        self.assertEqual(secure_store.load(self.p), {})
        self.p.write_text("not json")
        self.assertEqual(secure_store.load(self.p), {})
        if secure_store.available():
            secure_store.save(self.p, self.dev)
            doc = json.loads(self.p.read_text())
            doc["dpapi"] = doc["dpapi"][:-8] + "AAAAAAAA"
            self.p.write_text(json.dumps(doc))
            self.assertEqual(secure_store.load(self.p), {})

    def test_legacy_plain_file_still_loads(self):
        self.p.write_text(json.dumps(self.dev))
        self.assertEqual(secure_store.load(self.p), self.dev)


class AutostartTests(unittest.TestCase):
    def test_windows_run_entry_install_status_uninstall(self):
        reg = FakeWinreg()
        script = Path("C:/tools/agent.py")
        self.assertFalse(autostart.installed(platform="win32", winreg=reg))
        autostart.install(script, platform="win32", winreg=reg, python="C:/Py/python.exe")
        self.assertTrue(reg.values["DemoLensAgent"].startswith('"') and "agent.py" in reg.values["DemoLensAgent"])
        self.assertTrue(autostart.installed(platform="win32", winreg=reg))
        self.assertTrue(autostart.uninstall(platform="win32", winreg=reg))
        self.assertFalse(autostart.uninstall(platform="win32", winreg=reg))  # second time: nothing to remove
        self.assertFalse(autostart.installed(platform="win32", winreg=reg))

    def test_linux_and_mac_files_in_the_users_home_only(self):
        home = Path(tempfile.mkdtemp())
        where = autostart.install(Path("/opt/agent.py"), platform="linux", home=home, python="/usr/bin/python3")
        self.assertTrue(Path(where).is_relative_to(home))
        self.assertIn("Exec=", Path(where).read_text())
        self.assertTrue(autostart.installed(platform="linux", home=home))
        self.assertTrue(autostart.uninstall(platform="linux", home=home))
        where = autostart.install(Path("/opt/agent.py"), platform="darwin", home=home, python="/usr/bin/python3")
        self.assertIn("RunAtLoad", Path(where).read_text())
        self.assertTrue(autostart.uninstall(platform="darwin", home=home))


class DownloadImportTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.watch = root / "Downloads"
        self.watch.mkdir()
        self.seen = root / "work" / "imported-demos.json"
        self.match_id = "1-0c204c29-ad13-43ae-bb5f-4e8fe81b96cb"
        self.demo = self.watch / f"{self.match_id}.dem"
        self.demo.write_bytes(b"demo fixture")
        os.utime(self.demo, (1000, 1000))
        self.enterContext(patch.multiple(agent, SEEN=self.seen))
        self.enterContext(patch.object(agent, "log"))
        self.clock = self.enterContext(patch.object(agent.time, "time", return_value=1010))

    def new_api(self, scope="a" * 64):
        api = Mock()
        api.import_scope.return_value = scope
        return api

    def demo_digest(self):
        return agent.hashlib.sha256(self.demo.read_bytes()).hexdigest()

    def history(self):
        return json.loads(self.seen.read_text())["entries"]

    def entry(self):
        return self.history()[f"{self.match_id}:{self.demo_digest()}"]

    @staticmethod
    def quota_error(*_, **__):
        raise HTTPError(
            "https://example.test", 403, "Forbidden", {},
            io.BytesIO(b'{"code":"storage_quota","detail":"Storage full"}'),
        )

    def test_storage_quota_cooldown_survives_restart_then_import_succeeds(self):
        initial = self.new_api()
        initial.send_demo.side_effect = self.quota_error
        agent.import_downloads(initial, self.watch)
        initial.send_demo.assert_called_once_with(self.demo, self.match_id, expected_scope="a" * 64, expected_sha256=self.demo_digest(),
                                                     expected_signature=tuple(agent._watch_signature(self.demo)))
        self.assertFalse(self.entry()["done"])

        # A new API instance reloads the persisted cooldown on its first scan.
        restarted = self.new_api()
        restarted.send_demo.return_value = {"status": "downloaded", "users": 1}
        self.clock.return_value += 5
        agent.import_downloads(restarted, self.watch)
        self.clock.return_value = 1010 + agent.QUOTA_RETRY_SECONDS - 1
        agent.import_downloads(restarted, self.watch)
        restarted.send_demo.assert_not_called()

        self.clock.return_value += 1
        agent.import_downloads(restarted, self.watch)
        restarted.send_demo.assert_called_once_with(self.demo, self.match_id, expected_scope="a" * 64, expected_sha256=self.demo_digest(),
                                                     expected_signature=tuple(agent._watch_signature(self.demo)))
        self.assertTrue(self.entry()["done"])
        agent.import_downloads(restarted, self.watch)
        restarted.send_demo.assert_called_once()

    def test_repeated_quota_backoff_caps_and_resets_on_file_change(self):
        api = self.new_api()
        api.send_demo.side_effect = self.quota_error
        delay = agent.QUOTA_RETRY_SECONDS
        agent.import_downloads(api, self.watch)
        for _ in range(11):
            self.assertEqual(self.entry()["delay"], delay)
            attempts = api.send_demo.call_count
            self.clock.return_value += delay - 1
            agent.import_downloads(api, self.watch)
            self.assertEqual(api.send_demo.call_count, attempts)
            self.clock.return_value += 1
            agent.import_downloads(api, self.watch)
            self.assertEqual(api.send_demo.call_count, attempts + 1)
            delay = min(delay * 2, agent.MAX_QUOTA_RETRY_SECONDS)
        self.assertEqual(delay, agent.MAX_QUOTA_RETRY_SECONDS)

        self.demo.write_bytes(b"updated demo fixture")
        updated_at = self.clock.return_value - 10
        os.utime(self.demo, (updated_at, updated_at))
        attempts = api.send_demo.call_count
        agent.import_downloads(api, self.watch)
        self.assertEqual(api.send_demo.call_count, attempts + 1)
        self.assertEqual(
            self.entry()["delay"], agent.QUOTA_RETRY_SECONDS
        )

    def test_other_403_errors_keep_the_permanent_rejection_behavior(self):
        api = self.new_api()
        api.send_demo.side_effect = HTTPError(
            "https://example.test", 403, "Forbidden", {},
            io.BytesIO(b'{"code":"permission_denied","detail":"Device is not allowed"}'),
        )
        agent.import_downloads(api, self.watch)
        self.assertTrue(self.entry()["done"])
        self.clock.return_value += agent.QUOTA_RETRY_SECONDS
        agent.import_downloads(api, self.watch)
        api.send_demo.assert_called_once_with(self.demo, self.match_id, expected_scope="a" * 64, expected_sha256=self.demo_digest(),
                                                     expected_signature=tuple(agent._watch_signature(self.demo)))


if __name__ == "__main__":
    unittest.main()
