import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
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


if __name__ == "__main__":
    unittest.main()
