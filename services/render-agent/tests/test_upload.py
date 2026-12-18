from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase, mock
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from agent import Api


class ClipUploadTests(TestCase):
    def setUp(self):
        self.requests = []
        self.statuses = [200]
        self.payload = bytes(range(256)) * 3051
        directory = self.enterContext(TemporaryDirectory())
        self.mp4 = Path(directory) / "rendered.mp4"
        self.mp4.write_bytes(self.payload)
        requests, statuses = self.requests, self.statuses

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                self.connection.settimeout(5)
                length = int(self.headers["Content-Length"])
                body = self.rfile.read(length)
                requests.append((self.path, self.headers, body))
                self.send_response(statuses[min(len(requests), len(statuses)) - 1])
                self.end_headers()

            def log_message(self, *args):
                pass

        server = self.enterContext(HTTPServer(("127.0.0.1", 0), Receiver))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}/api/v1"
        opener = build_opener(ProxyHandler({}))
        self.enterContext(mock.patch("agent.urllib.request.urlopen", side_effect=opener.open))

    def assert_upload(self, index, authorization):
        path, headers, body = self.requests[index]
        self.assertEqual(path, "/api/v1/render/jobs/7/complete")
        self.assertEqual(headers["Authorization"], authorization)
        self.assertEqual(int(headers["Content-Length"]), len(body))
        self.assertIsNone(headers["Transfer-Encoding"])
        content_type = headers["Content-Type"]
        message = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {content_type}\r\n\r\n".encode() + body,
        )
        agent, duration, clip = list(message.iter_parts())
        self.assertEqual(agent.get_param("name", header="content-disposition"), "agent")
        self.assertEqual(agent.get_content(), "test-renderer")
        self.assertEqual(duration.get_param("name", header="content-disposition"), "duration_s")
        self.assertEqual(duration.get_content(), "12.35")
        self.assertEqual(clip.get_param("name", header="content-disposition"), "file")
        self.assertEqual(clip.get_filename(), "clip.mp4")
        self.assertEqual(clip.get_content_type(), "video/mp4")
        self.assertEqual(clip.get_payload(decode=True), self.payload)

    def test_clip_upload_streams_original_file_with_known_length(self):
        api = Api(self.base, "test-operator", "test-renderer")
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("MP4 must be streamed")):
            api.complete(7, self.mp4, 12.3456)
        self.assertEqual(len(self.requests), 1)
        self.assert_upload(0, "Agent test-operator")
        self.assertEqual(list(self.mp4.parent.iterdir()), [self.mp4])

    def device_api(self):
        with mock.patch.object(Api, "_load_device", return_value={"access": "expired", "expires_at": float("inf")}):
            return Api(self.base, "", "test-renderer")

    def refresh(self, api):
        api.device["access"] = "fresh"

    def test_auth_retry_sends_same_body_from_start_and_only_completes_once(self):
        for status in (401, 403):
            with self.subTest(status=status):
                self.requests.clear()
                self.statuses[:] = [status, 200]
                api = self.device_api()
                with mock.patch.object(api, "_refresh", side_effect=lambda _rejected=None: self.refresh(api)) as refresh:
                    api.complete(7, self.mp4, 12.3456)
                refresh.assert_called_once()
                self.assertEqual(len(self.requests), 2)
                self.assert_upload(0, "Device expired")
                self.assert_upload(1, "Device fresh")
                self.assertEqual(self.requests[0][2], self.requests[1][2])

    def test_retry_restarts_an_upload_interrupted_after_the_first_chunk(self):
        api = self.device_api()
        open_request = api._open

        def interrupted(path, data, headers, timeout):
            self.assertEqual(timeout, 600)
            next(data)  # Multipart headers
            chunk = next(data)
            self.assertEqual(chunk, self.payload[:256 * 1024])
            raise HTTPError(self.base + path, 403, "Forbidden", {}, None)

        # Keep the first attempt's generator partially consumed when the retry begins.
        handlers = iter((interrupted, open_request))
        with (mock.patch.object(api, "_open", side_effect=lambda *args, **kwargs: next(handlers)(*args, **kwargs)),
              mock.patch.object(api, "_refresh", side_effect=lambda _rejected=None: self.refresh(api))):
            api.complete(7, self.mp4, 12.3456)
        self.assertEqual(len(self.requests), 1)
        self.assert_upload(0, "Device fresh")

    def test_upload_retries_at_most_once_and_only_for_device_auth(self):
        for token, statuses, attempts in (("", [403, 403], 2), ("", [500], 1), ("operator", [403], 1)):
            with self.subTest(token=token, statuses=statuses):
                self.requests.clear()
                self.statuses[:] = statuses
                api = Api(self.base, token, "test-renderer") if token else self.device_api()
                with mock.patch.object(api, "_refresh", side_effect=lambda _rejected=None: self.refresh(api)) as refresh:
                    with self.assertRaises(HTTPError) as rejected:
                        api.complete(7, self.mp4, 12.3456)
                    rejected.exception.close()
                self.assertEqual(refresh.call_count, attempts - 1)
                self.assertEqual(len(self.requests), attempts)
