from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from agent import Api, DeviceRelinkRequired
import secure_store


class DeviceRefreshTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "device.json"
        self.enterContext(patch("agent.DEVICE_FILE", self.path))
        self.legacy = {"access": "first-access", "refresh": "first-refresh", "expires_at": 0}
        with patch.object(Api, "_load_device", return_value=self.legacy):
            self.api = Api("https://example.test/api/v1", "", "worker")
        self.issued = {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 900}

    def test_overlapping_expiry_requests_share_one_refresh(self):
        start = Barrier(2)
        posting = Event()
        finish = Event()

        def refresh(_url, body):
            self.assertEqual(body, {"refresh_token": "first-refresh"})
            posting.set()
            self.assertTrue(finish.wait(3))
            return self.issued

        def authorization():
            start.wait(timeout=3)
            return self.api.headers["Authorization"]

        with patch("agent._post", side_effect=refresh) as post, ThreadPoolExecutor(2) as workers:
            results = [workers.submit(authorization) for _ in range(2)]
            started = posting.wait(3)
            finish.set()
            self.assertTrue(started)
            self.assertEqual([result.result(timeout=3) for result in results], ["Device new-access"] * 2)
            post.assert_called_once()
        self.assertTrue(self.path.exists())

    def test_simultaneous_auth_rejections_retry_with_one_replacement(self):
        self.legacy["expires_at"] = time.time() + 30
        rejected = Barrier(2)

        def open_request(req, *, timeout):
            if req.headers["Authorization"] == "Device first-access":
                rejected.wait(timeout=3)
                status = 401 if req.full_url.endswith("/first") else 403
                raise HTTPError(req.full_url, status, "Rejected", {}, BytesIO())
            self.assertEqual(req.headers["Authorization"], "Device new-access")
            return BytesIO(b"ok")

        def read(path):
            with self.api._open(path) as response:
                return response.read()

        with (patch("agent._post", return_value=self.issued) as post,
              patch("agent.urllib.request.urlopen", side_effect=open_request) as request,
              ThreadPoolExecutor(2) as workers):
            replies = [workers.submit(read, path) for path in ("/first", "/second")]
            self.assertEqual([reply.result(timeout=3) for reply in replies], [b"ok", b"ok"])
        self.assertEqual(request.call_count, 4)
        post.assert_called_once()

    def test_stream_retries_once_after_keep_alive_replaces_its_token(self):
        self.legacy["expires_at"] = time.time() + 30
        mp4 = self.path.with_name("clip.mp4")
        mp4.write_bytes(b"fixture clip")
        sent = Event()
        rotated = Event()
        bodies = []

        def open_request(req, *, timeout):
            old = req.headers["Authorization"] == "Device first-access"
            if req.full_url.endswith("/complete"):
                bodies.append(b"".join(req.data))
                if old:
                    sent.set()
                    self.assertTrue(rotated.wait(3))
            if old:
                raise HTTPError(req.full_url, 403, "Rejected", {}, BytesIO())
            return BytesIO(b"{}")

        with (patch("agent._post", return_value=self.issued) as post,
              patch("agent.urllib.request.urlopen", side_effect=open_request),
              ThreadPoolExecutor(2) as workers):
            clip = workers.submit(self.api.complete, 7, mp4, 1.0)
            try:
                self.assertTrue(sent.wait(3))
                workers.submit(self.api.alive, 7).result(timeout=3)
            finally:
                rotated.set()
            clip.result(timeout=3)
        post.assert_called_once()
        self.assertEqual(len(bodies), 2)
        self.assertIn(mp4.read_bytes(), bodies[0])
        self.assertEqual(*bodies)

    def test_ambiguous_refresh_blocks_waiters_and_does_not_prompt(self):
        self.path.touch()
        start = Barrier(2)

        def authorize():
            start.wait(timeout=3)
            with self.assertRaises(DeviceRelinkRequired):
                _ = self.api.headers

        with (patch("agent._post", side_effect=TimeoutError()) as post,
              patch.object(self.api, "_link_device") as link,
              ThreadPoolExecutor(2) as workers):
            results = [workers.submit(authorize) for _ in range(2)]
            for result in results:
                result.result(timeout=3)
        post.assert_called_once()
        link.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_persistence_failure_preserves_new_generation_in_memory(self):
        self.path.touch()
        with (patch("agent.secure_store.save", side_effect=PermissionError),
              patch("agent._post", return_value=self.issued) as post,
              patch("agent.log") as log):
            self.assertEqual(self.api.headers["Authorization"], "Device new-access")
            self.api._refresh("Device first-access")
            self.assertEqual(self.api.headers["Authorization"], "Device new-access")
        post.assert_called_once()
        log.assert_called_once()
        self.assertFalse(self.path.exists())

    def test_interrupt_during_refresh_save_clears_spent_persisted_credentials(self):
        secure_store.save(self.path, self.legacy)
        with (patch("agent._post", return_value=self.issued) as post,
              patch("secure_store.os.fsync", side_effect=KeyboardInterrupt)):
            with self.assertRaises(KeyboardInterrupt):
                _ = self.api.headers
            self.assertEqual(self.api.headers["Authorization"], "Device new-access")
        post.assert_called_once()
        self.assertEqual(secure_store.load(self.path), {})
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_preconnect_failure_preserves_saved_credentials_for_next_attempt(self):
        for reason in (socket.gaierror(), ConnectionRefusedError()):
            with self.subTest(reason=reason):
                self.api.device = self.legacy
                self.path.write_text("existing credentials")
                with patch("agent._post", side_effect=[URLError(reason), self.issued]) as post:
                    with self.assertRaises(URLError):
                        _ = self.api.headers
                    self.assertEqual(self.path.read_text(), "existing credentials")
                    self.assertEqual(self.api.headers["Authorization"], "Device new-access")
                self.assertEqual(post.call_count, 2)

    def test_throttle_preserves_saved_credentials(self):
        self.path.touch()
        throttled = HTTPError(self.api.base, 429, "Throttled", {}, BytesIO())
        with patch("agent._post", side_effect=[throttled, self.issued]) as post:
            with self.assertRaises(HTTPError) as caught:
                _ = self.api.headers
            caught.exception.close()
            self.assertEqual(caught.exception.code, 429)
            self.assertTrue(self.path.exists())
            self.assertEqual(self.api.headers["Authorization"], "Device new-access")
        self.assertEqual(post.call_count, 2)

    def test_invalid_refresh_payload_never_becomes_active(self):
        for broken in ({"access_token": "header\r\nvalue"}, {"expires_in": float("inf")}, {"expires_in": 10 ** 400}):
            with self.subTest(broken=broken):
                self.api._relink_required = False
                with patch("agent._post", return_value={**self.issued, **broken}):
                    with self.assertRaises(DeviceRelinkRequired):
                        _ = self.api.headers
                self.assertEqual(self.api.device, self.legacy)

    @unittest.skipIf(sys.platform == "win32", "POSIX mode check")
    def test_plain_device_load_fixes_legacy_file_mode(self):
        self.path.write_text("legacy")
        self.path.chmod(0o644)
        with (patch("agent.secure_store.load_with_protection", return_value=(self.legacy, False)),
              patch("agent.secure_store.save") as save):
            self.assertEqual(self.api._load_device(), self.legacy)
        save.assert_called_once_with(self.path, self.legacy)

    def test_valid_legacy_device_upgrades_even_if_a_token_contains_dpapi(self):
        legacy = {**self.legacy, "access": "has-unit-dpapi-in-token"}
        with (patch("agent.secure_store.load_with_protection", return_value=(legacy, False)) as load,
              patch("agent.secure_store.available", return_value=True),
              patch("agent.secure_store.save") as save):
            self.assertEqual(self.api._load_device(), legacy)
        load.assert_called_once_with(self.path)
        save.assert_called_once_with(self.path, legacy)


if __name__ == "__main__":
    unittest.main()
