from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase, mock
from urllib.error import HTTPError

import agent


class TerminalQuotaTests(TestCase):
    def test_only_terminal_upload_refusals_skip_failure_callback(self):
        for status, body, terminal in (
            (409, b'{"code":"mp4_storage_full"}', True),
            (409, b'{"code":"mp4_storage_unknown"}', True),
            (409, b'{"code":"other"}', False),
            (409, b'invalid', False),
            (409, b'[]', False),
            (500, b'{"code":"mp4_storage_full"}', False),
        ):
            with self.subTest(status=status, body=body), TemporaryDirectory() as folder:
                api = mock.Mock()
                api.complete.side_effect = HTTPError("http://localhost", status, "upload", {}, BytesIO(body))
                stopped = Event()
                job = {"id": 7, "player_name": "player", "segments": [[0, 64]]}
                with (mock.patch.object(agent, "OUT_DIR", Path(folder)),
                      mock.patch.object(agent.worker, "record") as record,
                      mock.patch.object(agent, "keep_alive", return_value=stopped),
                      mock.patch.object(agent, "render_clip", return_value=1),
                      mock.patch.object(agent, "validate_rendered_video", return_value=1)):
                    agent.run_job(api, job)
                api.complete.assert_called_once()
                api.release.assert_not_called()
                self.assertTrue(stopped.is_set())
                self.assertEqual(list(Path(folder).iterdir()), [])
                record.assert_called_once()
                self.assertFalse(record.call_args.kwargs["ok"])
                if terminal:
                    api.fail.assert_not_called()
                    self.assertIn(record.call_args.kwargs["error"].encode(), body)
                else:
                    api.fail.assert_called_once()

    def test_locked_windows_file_after_terminal_response_does_not_fail_or_release_retry(self):
        for cleanup, accepted in ((PermissionError("file locked"), False), (KeyboardInterrupt(), False),
                                  (PermissionError("file locked"), True)):
            with self.subTest(cleanup=cleanup), TemporaryDirectory() as folder:
                api = mock.Mock()
                api.complete.side_effect = None if accepted else HTTPError(
                    "http://localhost", 409, "upload", {}, BytesIO(b'{"code":"mp4_storage_full"}'),
                )
                stopped = Event()
                job = {"id": 7, "player_name": "player", "segments": [[0, 64]]}
                with (mock.patch.object(agent, "OUT_DIR", Path(folder)),
                      mock.patch.object(agent, "TemporaryDirectory") as work,
                      mock.patch.object(agent.worker, "record") as record,
                      mock.patch.object(agent, "keep_alive", return_value=stopped),
                      mock.patch.object(agent, "render_clip", return_value=1),
                      mock.patch.object(agent, "validate_rendered_video", return_value=1)):
                    work.return_value.name = folder

                    def locked():
                        self.assertTrue(stopped.is_set())
                        raise cleanup

                    work.return_value.cleanup.side_effect = locked
                    if isinstance(cleanup, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            agent.run_job(api, job)
                    else:
                        agent.run_job(api, job)
                    work.return_value.cleanup.assert_called_once()
                self.assertTrue(stopped.is_set())
                api.complete.assert_called_once()
                api.fail.assert_not_called()
                api.release.assert_not_called()
                record.assert_called_once()
                self.assertEqual(record.call_args.kwargs["ok"], accepted)
