import hashlib
import hmac
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from demolens import DemoLens, DemoLensError, verify_webhook


class Handler(BaseHTTPRequestHandler):
    seen = {}

    def do_GET(self):
        Handler.seen = {"path": self.path, "auth": self.headers.get("Authorization")}
        if self.headers.get("Authorization") != "Bearer dl_good":
            self.send_response(401)
            body = b'{"detail": "Invalid or revoked API key."}'
        else:
            self.send_response(200)
            body = json.dumps({"results": [{"map": "de_mirage"}], "rating": 1.1}).encode()
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}/api/v1"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_calls_send_the_key_and_parse(self):
        dl = DemoLens("dl_good", self.base)
        self.assertEqual(dl.matches(limit=5), [{"map": "de_mirage"}])
        self.assertEqual(Handler.seen, {"path": "/api/v1/dev/matches?limit=5", "auth": "Bearer dl_good"})
        self.assertEqual(dl.stats()["rating"], 1.1)

    def test_errors_carry_status_and_message(self):
        with self.assertRaises(DemoLensError) as cm:
            DemoLens("dl_bad", self.base).me()
        self.assertEqual((cm.exception.status, cm.exception.message), (401, "Invalid or revoked API key."))

    def test_key_format_checked_early(self):
        with self.assertRaises(ValueError):
            DemoLens("sk-wrong")


class VerifyTests(unittest.TestCase):
    def header(self, secret, t, body):
        return f"t={t},v1=" + hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()

    def test_valid_old_tampered_and_garbage(self):
        body = b'{"event":"ping"}'
        h = self.header("whsec_x", 1000, body)
        self.assertTrue(verify_webhook("whsec_x", h, body, now=1100))
        self.assertFalse(verify_webhook("whsec_x", h, body, now=1000 + 301))      # replay window
        self.assertFalse(verify_webhook("whsec_x", h, body + b" ", now=1100))     # body changed
        self.assertFalse(verify_webhook("whsec_y", h, body, now=1100))            # wrong secret
        for junk in ("", "garbage", "t=abc,v1=00", "t=1000"):
            self.assertFalse(verify_webhook("whsec_x", junk, body, now=1100))


if __name__ == "__main__":
    unittest.main()
