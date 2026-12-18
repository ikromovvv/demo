import os
import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import agent


class ImportConsentTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.folder = self.root / "approved"
        self.folder.mkdir()
        self.history = self.root / "state" / "imported-demos.json"
        self.enterContext(patch.object(agent, "SEEN", self.history))
        self.enterContext(patch.dict(os.environ, {
            "DEMO_IMPORT_ENABLED": "1",
            "DEMO_WATCH_DIR": str(self.folder),
        }))

    def test_explicit_folder_and_flag_required_and_worker_never_probes(self):
        self.assertEqual(agent._import_folder(False), (self.folder, "demo_import_on"))
        with patch.object(agent, "_watch_folder_identity") as probe:
            for disabled in (None, "0", "true"):
                with self.subTest(disabled=disabled), patch.dict(os.environ):
                    if disabled is None:
                        del os.environ["DEMO_IMPORT_ENABLED"]
                    else:
                        os.environ["DEMO_IMPORT_ENABLED"] = disabled
                    self.assertEqual(agent._import_folder(False), (None, "demo_import_off"))
            probe.assert_not_called()
        with patch.object(agent, "_watch_folder_identity") as probe:
            self.assertEqual(agent._import_folder(True), (None, "demo_import_off"))
            probe.assert_not_called()

    def test_missing_relative_or_non_directory_fails_closed(self):
        file = self.root / "ordinary"
        file.touch()
        for invalid in ("", "Downloads", str(self.folder.anchor), str(self.folder / ".."),
                        str(self.root / "missing"), str(file)):
            with self.subTest(path=invalid), patch.dict(os.environ, {"DEMO_WATCH_DIR": invalid}):
                self.assertEqual(agent._import_folder(False), (None, "demo_import_invalid"))

    def test_link_in_parent_does_not_create_import_history(self):
        alias = self.root / "alias"
        try:
            alias.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Creating a directory symlink requires OS permission")
        folder = alias / self.folder.name
        api = Mock()
        with patch.dict(os.environ, {"DEMO_WATCH_DIR": str(folder)}):
            self.assertEqual(agent._import_folder(False), (None, "demo_import_invalid"))
        agent.import_downloads(api, folder)
        self.assertFalse(self.history.parent.exists())
        self.assertEqual(api.mock_calls, [])

    def test_windows_reparse_directory_is_rejected(self):
        original_lstat = Path.lstat

        def lstat(path):
            if path == self.folder:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original_lstat(path)

        with patch.object(Path, "lstat", lstat):
            self.assertEqual(agent._import_folder(False), (None, "demo_import_invalid"))

    def test_folder_replaced_during_hashing_never_contacts_server_or_writes_history(self):
        demo = self.folder / "1-0c204c29-ad13-43ae-bb5f-4e8fe81b96cb.dem"
        demo.write_bytes(b"fixture")
        os.utime(demo, (1000, 1000))
        api = Mock()

        def replace_folder(*_args):
            self.folder.rename(self.root / "old")
            self.folder.mkdir()
            return "a" * 64

        with patch.object(agent, "_import_fingerprint", side_effect=replace_folder) as fingerprint:
            agent.import_downloads(api, self.folder)
        fingerprint.assert_called_once()
        self.assertEqual(api.mock_calls, [])
        self.assertFalse(self.history.exists())
