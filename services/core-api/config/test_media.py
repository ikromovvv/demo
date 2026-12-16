import tempfile
from pathlib import Path

from django.http import Http404
from django.test import RequestFactory, SimpleTestCase, override_settings

from .media import serve


class MediaRangeTests(SimpleTestCase):
    def get(self, path, header=None):
        request = RequestFactory().get("/media/" + path, headers={"Range": header} if header else {})
        return serve(request, path)

    def test_ranges(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(MEDIA_ROOT=folder):
            Path(folder, "a.mp4").write_bytes(b"0123456789")
            whole = self.get("a.mp4")
            self.assertEqual((whole.status_code, b"".join(whole.streaming_content), whole["Accept-Ranges"]), (200, b"0123456789", "bytes"))
            whole.close()
            for header, body, span in (("bytes=2-4", b"234", "2-4"), ("bytes=7-", b"789", "7-9"), ("bytes=-2", b"89", "8-9"), ("bytes=8-99", b"89", "8-9")):
                part = self.get("a.mp4", header)
                self.assertEqual((part.status_code, b"".join(part.streaming_content), part["Content-Range"]), (206, body, f"bytes {span}/10"))
            self.assertEqual(self.get("a.mp4", "bytes=20-").status_code, 416)
            for bad in ("../secret", "missing.mp4"):
                with self.assertRaises(Http404):
                    self.get(bad)
