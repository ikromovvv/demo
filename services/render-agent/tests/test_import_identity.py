import hashlib
import io
import json
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.error
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from agent import Api, _demo_path_signature

MATCH = "1-01234567-89ab-cdef-0123-456789abcdef"
DATA = b"private synthetic demo bytes"
DIGEST = hashlib.sha256(DATA).hexdigest()
RESULT = b'{"demo_id":42,"status":"ready","users":1}'


class ImportIdentityTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "example.dem"
        self.path.write_bytes(DATA)
        with patch.object(Api, "_load_device", return_value={"access": "original", "expires_at": float("inf")}):
            self.api = Api("https://EXAMPLE.test:443/api/v1/", "", "test")

    def test_scope_is_account_and_server_bound_and_uses_exact_token_cache(self):
        with patch.object(self.api, "_open_import", side_effect=[
            io.BytesIO(b'{"account_id":8,"device_id":9,"username":"unused"}'),
            io.BytesIO(b'{"account_id":8,"device_id":10}'),
            io.BytesIO(b'{"account_id":8,"device_id":10}'),
        ]) as call:
            scope = self.api.import_scope()
            self.assertEqual(len(scope), 64)
            self.assertEqual(scope, self.api.import_scope())
            self.assertEqual(call.call_count, 1)
            self.api.device["access"] = "rotated"
            self.assertEqual(scope, self.api.import_scope())
            self.assertEqual(call.call_args.args[1], {"Authorization": "Device rotated"})
            self.api.base = "https://other.example.test/api/v1"
            self.assertNotEqual(scope, self.api.import_scope())
            self.assertEqual(call.call_count, 3)
        with patch.object(Api, "_open_import") as call:
            one = Api("https://example.TEST:443/api/v1/", "operator-key", "test")
            two = Api("https://example.test/api/v1", "operator-key", "test")
            self.assertEqual(one.import_scope(), two.import_scope())
            self.assertNotEqual(scope, one.import_scope())
            call.assert_not_called()

    def test_invalid_device_identity_cannot_be_used_for_upload(self):
        for payload in (
            b"invalid", b"[]", b"{}", b'{"account_id":true,"device_id":1}',
            b'{"account_id":1,"device_id":0}', b'{"account_id":"1","device_id":2}',
            b'{"account_id":-1,"device_id":2}',
        ):
            with self.subTest(payload=payload), patch.object(
                self.api, "_open_import", return_value=io.BytesIO(payload)
            ) as call, self.assertRaisesRegex(OSError, "Invalid demo import device identity"):
                self.api.send_demo(self.path, MATCH, expected_scope="a" * 64, expected_sha256=DIGEST)
            self.assertTrue(call.call_args.args[0].endswith("/auth/device/self"))
            self.assertNotIn("data", call.call_args.kwargs)

    def test_refresh_after_partial_upload_reuses_only_same_account(self):
        for account_id in (8, 11):
            with self.subTest(account_id=account_id):
                self.api.device["access"] = "original"
                uploads = []

                def open_import(url, headers, *, data=None, timeout=60):
                    credential = headers["Authorization"]
                    if url.endswith("/auth/device/self"):
                        account = 8 if credential == "Device original" else account_id
                        return io.BytesIO(json.dumps({"account_id": account, "device_id": 9}).encode())
                    self.assertTrue(url.endswith("/render/demos"))
                    uploads.append(credential)
                    if len(uploads) == 1:
                        self.assertIn(MATCH.encode(), next(data))
                        self.assertEqual(next(data), DATA)
                        raise urllib.error.HTTPError(url, 401, "Retry", {}, io.BytesIO(b"{}"))
                    self.assertIn(DATA, b"".join(data))
                    return io.BytesIO(RESULT)

                def refresh(_rejected=None):
                    self.api.device["access"] = "refreshed"

                with patch.object(self.api, "_open_import", side_effect=open_import), patch.object(
                    self.api, "_refresh", side_effect=refresh
                ):
                    scope = self.api.import_scope()
                    if account_id == 8:
                        result = self.api.send_demo(self.path, MATCH, expected_scope=scope, expected_sha256=DIGEST)
                        self.assertEqual(result["demo_id"], 42)
                        self.assertEqual(uploads, ["Device original", "Device refreshed"])
                    else:
                        with self.assertRaisesRegex(OSError, "account changed"):
                            self.api.send_demo(self.path, MATCH, expected_scope=scope, expected_sha256=DIGEST)
                        self.assertEqual(uploads, ["Device original"])

    def test_expiration_before_request_cannot_upload_with_relinked_device(self):
        with patch.object(self.api, "_open_import", side_effect=[
            io.BytesIO(b'{"account_id":8,"device_id":9}'),
            io.BytesIO(b'{"account_id":11,"device_id":12}'),
        ]) as call:
            scope = self.api.import_scope()
            self.api.device["expires_at"] = 0

            def relink():
                self.api.device = {"access": "relinked", "expires_at": float("inf")}

            with patch.object(self.api, "_refresh", side_effect=relink), self.assertRaisesRegex(OSError, "account changed"):
                self.api.send_demo(self.path, MATCH, expected_scope=scope, expected_sha256=DIGEST)
            self.assertEqual(call.call_count, 2)
            self.assertTrue(all(invocation.args[0].endswith("/auth/device/self")
                                for invocation in call.call_args_list))

    def test_wrong_reserved_digest_never_emits_multipart_tail(self):
        api = Api("https://example.test/api/v1", "operator-key", "test")
        sent = []

        def open_import(url, headers, *, data, timeout):
            self.assertEqual(headers["Authorization"], "Agent operator-key")
            for chunk in data:
                sent.append(chunk)
            self.fail("Wrong digest produced a complete multipart upload")

        with patch.object(api, "_open_import", side_effect=open_import), self.assertRaisesRegex(
            OSError, "content no longer matches"
        ):
            api.send_demo(self.path, MATCH, expected_scope=api.import_scope(), expected_sha256="a" * 64)
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[-1], DATA)

    def test_checked_credential_requests_do_not_follow_redirects(self):
        paths = []

        class Receiver(BaseHTTPRequestHandler):
            def do_GET(self):
                paths.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/other-account")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = self.enterContext(HTTPServer(("127.0.0.1", 0), Receiver))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.api.base = f"http://127.0.0.1:{server.server_port}/api/v1"
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.api.import_scope()
        with caught.exception as failure:
            self.assertEqual(failure.code, 302)
        self.assertEqual(paths, ["/api/v1/auth/device/self"])

    def test_identity_and_upload_use_identical_credentials(self):
        api = self.api
        calls = []

        def open_import(url, headers, *, data=None, timeout=60):
            calls.append(headers["Authorization"])
            if url.endswith("/auth/device/self"):
                api.device["access"] = "changed-during-resolution"
                return io.BytesIO(b'{"account_id":8,"device_id":9}')
            self.assertIn(DATA, b"".join(data))
            return io.BytesIO(RESULT)

        expected = hashlib.sha256(b"https://example.test/api/v1\0account:8").hexdigest()
        with patch.object(api, "_open_import", side_effect=open_import):
            api.send_demo(self.path, MATCH, expected_scope=expected, expected_sha256=DIGEST)
        self.assertEqual(calls, ["Device original", "Device original"])

    def test_replacement_after_fingerprinting_stops_before_any_request(self):
        signature = _demo_path_signature(self.path)
        previous = self.path.with_name("original.dem")
        self.path.rename(previous)
        self.path.write_bytes(DATA)
        with patch.object(self.api, "_open_import") as network, self.assertRaisesRegex(
            OSError, "file no longer matches"
        ):
            self.api.send_demo(self.path, MATCH, expected_scope="a" * 64,
                               expected_sha256=DIGEST, expected_signature=signature)
        network.assert_not_called()

    def test_source_change_during_identity_lookup_stops_before_upload(self):
        signature = _demo_path_signature(self.path)

        def open_import(url, headers, *, data=None, timeout=60):
            self.assertTrue(url.endswith("/auth/device/self"))
            self.assertIsNone(data)
            self.path.write_bytes(DATA + b"changed")
            return io.BytesIO(b'{"account_id":8,"device_id":9}')

        scope = hashlib.sha256(b"https://example.test/api/v1\0account:8").hexdigest()
        with patch.object(self.api, "_open_import", side_effect=open_import) as network, self.assertRaisesRegex(
            OSError, "Demo changed during upload"
        ):
            self.api.send_demo(self.path, MATCH, expected_scope=scope, expected_sha256=DIGEST,
                               expected_signature=signature)
        network.assert_called_once()

    def test_source_change_during_connection_never_yields_demo_bytes(self):
        api = Api("https://example.test/api/v1", "operator-key", "test")
        signature = _demo_path_signature(self.path)
        received = []

        def open_import(url, headers, *, data, timeout):
            self.path.write_bytes(b"replacement private data with different length")
            for chunk in data:
                received.append(chunk)
            self.fail("Changed source produced a complete upload")

        with patch.object(api, "_open_import", side_effect=open_import), self.assertRaisesRegex(
            OSError, "Demo changed during upload"
        ):
            api.send_demo(self.path, MATCH, expected_scope=api.import_scope(), expected_sha256=DIGEST,
                          expected_signature=signature)
        [head] = received
        self.assertIn(MATCH.encode(), head)
