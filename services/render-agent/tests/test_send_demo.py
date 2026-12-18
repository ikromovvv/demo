from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest import TestCase, mock
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from agent import Api, _demo_file_signature

MATCH_ID = "1-01234567-89ab-cdef-0123-456789abcdef"
RESULT = b'{"demo_id":7,"status":"ready","users":1}'


class DemoUploadTests(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "untrusted-name.DEM.ZST"
        self.payload = bytes(range(256)) * 2050
        self.path.write_bytes(self.payload)
        self.api = Api("http://localhost.test/api/v1", "operator", "test")

    def device_api(self):
        with mock.patch.object(Api, "_load_device", return_value={"access": "old", "expires_at": float("inf")}):
            return Api(self.api.base, "", "test")

    def test_read_only_directory_and_existing_sibling_are_untouched(self):
        received = []

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                self.connection.settimeout(5)
                size = int(self.headers["Content-Length"])
                received.append((self.path, self.headers, self.rfile.read(size)))
                self.send_response(201)
                self.end_headers()
                self.wfile.write(RESULT)

            def log_message(self, *args):
                pass

        sibling = self.path.with_suffix(self.path.suffix + ".upload")
        sibling.write_bytes(b"existing user file")
        self.path.parent.chmod(0o555)
        self.addCleanup(self.path.parent.chmod, 0o755)
        server = self.enterContext(HTTPServer(("127.0.0.1", 0), Receiver))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        api = Api(f"http://127.0.0.1:{server.server_port}/api/v1", "operator", "test")
        opener = build_opener(ProxyHandler({}))

        with mock.patch("agent.urllib.request.urlopen", side_effect=opener.open):
            self.assertEqual(api.send_demo(self.path, MATCH_ID.upper()), {"demo_id": 7, "status": "ready", "users": 1})
        [(path, headers, body)] = received
        self.assertEqual(path, "/api/v1/render/demos")
        self.assertEqual(headers["Authorization"], "Agent operator")
        self.assertEqual(int(headers["Content-Length"]), len(body))
        self.assertIsNone(headers["Transfer-Encoding"])
        message = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {headers['Content-Type']}\r\n\r\n".encode() + body,
        )
        match, demo = list(message.iter_parts())
        self.assertEqual(match.get_content(), MATCH_ID)
        self.assertEqual(demo.get_filename(), "demo.dem.zst")
        self.assertEqual(demo.get_payload(decode=True), self.payload)
        self.assertEqual(sibling.read_bytes(), b"existing user file")
        self.assertEqual(set(self.path.parent.iterdir()), {self.path, sibling})

    def test_invalid_match_and_nonregular_sources_are_rejected_before_request(self):
        directory = self.path.parent / "dir.dem"
        directory.mkdir()
        with mock.patch.object(self.api, "_open") as send:
            with self.assertRaises(ValueError):
                self.api.send_demo(self.path, MATCH_ID + "\r\n")
            with self.assertRaises(OSError):
                self.api.send_demo(directory, MATCH_ID)
            if hasattr(os, "mkfifo"):
                fifo = self.path.parent / "fifo.dem"
                os.mkfifo(fifo)
                with self.assertRaises(OSError):
                    self.api.send_demo(fifo, MATCH_ID)
            link = self.path.parent / "link.dem"
            try:
                link.symlink_to(self.path)
            except OSError:
                pass  # A Windows account may lack symlink creation permission.
            else:
                with self.assertRaises(OSError):
                    self.api.send_demo(link, MATCH_ID)
            send.assert_not_called()

    def test_windows_reparse_file_is_rejected(self):
        source = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with self.assertRaisesRegex(OSError, "regular demo file"):
            _demo_file_signature(source)

    def test_source_replaced_between_lstat_and_open_is_rejected_before_request(self):
        replacement = self.path.with_name("replacement.dem")
        replacement.write_bytes(self.payload)
        open_file = os.open

        def substitute(path, flags):
            replacement.replace(path)
            return open_file(path, flags)

        with (mock.patch("agent._open_demo_file", side_effect=substitute),
              mock.patch.object(self.api, "_open") as send,
              self.assertRaisesRegex(OSError, "changed during upload")):
            self.api.send_demo(self.path, MATCH_ID)
        send.assert_not_called()

    def test_source_changes_stop_before_multipart_tail(self):
        for change in ("truncate", "replace", "grow", "rewrite"):
            with self.subTest(change=change):
                self.path.write_bytes(self.payload)
                seen = []

                def send(_path, data, _headers, timeout):
                    seen.append(next(data))
                    seen.append(next(data))
                    self.assertLessEqual(len(seen[-1]), 256 * 1024)
                    if change == "truncate":
                        self.path.write_bytes(b"shorter")
                    elif change == "replace":
                        alternate = self.path.with_name("alternate.dem")
                        alternate.write_bytes(self.payload)
                        alternate.replace(self.path)
                    elif change == "grow":
                        with self.path.open("ab") as stream:
                            stream.write(b"more")
                    else:
                        self.path.write_bytes(b"A" * len(self.payload))
                    for part in data:
                        seen.append(part)
                    self.fail("The changed source was sent as a complete multipart request")

                with mock.patch.object(self.api, "_open", side_effect=send), self.assertRaises(OSError):
                    self.api.send_demo(self.path, MATCH_ID)
                self.assertFalse(seen[-1].endswith(b"--\r\n"))

    def test_device_auth_retries_from_start_after_partial_first_attempt(self):
        for status in (401, 403):
            with self.subTest(status=status):
                api = self.device_api()
                seen = []

                def send(path, data, headers, timeout):
                    self.assertEqual(path, "/render/demos")
                    self.assertEqual(timeout, 900)
                    if not seen:
                        seen.append(next(data) + next(data))
                        raise HTTPError(api.base, status, "Auth", {}, BytesIO(b"{}"))
                    body = b"".join(data)
                    self.assertEqual(len(body), int(headers["Content-Length"]))
                    self.assertTrue(body.startswith(seen[0]))
                    self.assertIn(self.payload, body)
                    return BytesIO(RESULT)

                with (mock.patch.object(api, "_open", side_effect=send) as request,
                      mock.patch.object(api, "_refresh") as refresh):
                    self.assertEqual(api.send_demo(self.path, MATCH_ID)["status"], "ready")
                self.assertEqual(request.call_count, 2)
                refresh.assert_called_once_with("Device old")

    def test_api_rejecting_refreshed_device_never_attempts_a_third_upload(self):
        api = self.device_api()
        errors = [HTTPError(api.base, status, "Auth", {}, BytesIO(b"{}")) for status in (401, 403)]
        with (mock.patch.object(api, "_open", side_effect=errors) as request,
              mock.patch.object(api, "_refresh") as refresh,
              self.assertRaises(HTTPError) as caught):
            api.send_demo(self.path, MATCH_ID)
        with caught.exception as rejection:
            self.assertEqual(rejection.code, 403)
        self.assertEqual(request.call_count, 2)
        refresh.assert_called_once_with("Device old")

    def test_business_rejections_preserve_body_and_do_not_refresh(self):
        for code in ("storage_quota", "faceit_link_changed"):
            with self.subTest(code=code):
                api = self.device_api()
                body = f'{{"code":"{code}"}}'.encode()
                error = HTTPError(api.base, 403, "Rejected", {}, BytesIO(body))
                with (mock.patch.object(api, "_open", side_effect=error) as request,
                      mock.patch.object(api, "_refresh") as refresh,
                      self.assertRaises(HTTPError) as caught):
                    api.send_demo(self.path, MATCH_ID)
                with caught.exception as rejection:
                    self.assertEqual(rejection.code, 403)
                    self.assertEqual(rejection.read(), body)
                request.assert_called_once()
                refresh.assert_not_called()

    def test_malformed_success_is_reported_as_an_upload_failure(self):
        for payload in (
            b"not-json",
            b'{"demo_id":7,"status":"ready","users":0}',
            b"[]",
            b'{"status":"ready","users":1}',
            b'{"demo_id":true,"status":"ready","users":1}',
            b'{"demo_id":7,"users":1}',
            b'{"demo_id":7,"status":false,"users":1}',
            b'{"demo_id":7,"status":"ready"}',
            b'{"demo_id":7,"status":"ready","users":"1"}',
            RESULT + b" " * (16 * 1024),
        ):
            with (self.subTest(payload=payload[:100]),
                  mock.patch.object(self.api, "_open", return_value=BytesIO(payload)),
                  self.assertRaisesRegex(OSError, "demo upload acknowledgement|Demo upload acknowledgement")):
                self.api.send_demo(self.path, MATCH_ID)
