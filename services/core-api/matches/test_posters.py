import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import skipUnless

from django.test import SimpleTestCase

from .posters import poster_url


class PosterTests(SimpleTestCase):
    @skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_frame_is_made_once(self):
        with tempfile.TemporaryDirectory() as folder:
            video = str(Path(folder, "c.mp4"))
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10", "-t", "1", video], check=True)

            class File(SimpleNamespace):
                def __bool__(self):
                    return True

            clip = SimpleNamespace(file=File(path=video, name="clips/1/c.mp4"), duration_s=1.0)
            self.assertEqual(poster_url(clip), "/media/clips/1/c.jpg")
            self.assertGreater(Path(folder, "c.jpg").stat().st_size, 500)

    def test_no_file(self):
        self.assertIsNone(poster_url(SimpleNamespace(file=None)))
        self.assertIsNone(poster_url(SimpleNamespace(file=SimpleNamespace(path="/nowhere/x.mp4", name="x.mp4"), duration_s=None)))
