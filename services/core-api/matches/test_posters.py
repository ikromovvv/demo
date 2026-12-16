import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import TestCase

from accounts.models import User
from .models import Clip
from .posters import make_poster, poster_name, poster_url
from .test_analytics import make_match


class PosterTests(TestCase):
    def clip(self, video):
        user = User.objects.create_user("editor", steam_id="a1")
        match = make_match(user, "1-test.dem", (1, 2, 3))
        return Clip.objects.create(match=match, requested_by=user, status="ready", kind="moment", round_number=1,
                                   start_tick=0, end_tick=64, steamid="a1", player_name="A1", duration_s=1,
                                   file=ContentFile(video, name="c.mp4"))

    @skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
    def test_signed_poster_read_never_runs_encoder(self):
        with tempfile.TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            video = Path(folder, "c.mp4")
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-f", "lavfi", "-i",
                            "testsrc=size=320x180:rate=10", "-t", "1", video], check=True)
            clip = self.clip(video.read_bytes())
            with patch("matches.posters.subprocess.run") as encoder:
                self.assertIsNone(poster_url(clip))
                encoder.assert_not_called()
            make_poster(clip)
            url = poster_url(clip)
            self.assertIn(".jpg?ticket=", url)
            self.assertEqual(self.client.get(url).status_code, 200)
            self.assertEqual(self.client.get(url.split("?")[0]).status_code, 404)
            self.assertEqual(self.client.get(url.replace(".jpg?", ".mp4?")).status_code, 404)
            self.assertGreater(Path(poster_name(clip.file.path)).stat().st_size, 500)

    def test_removed_clip_cannot_publish_late_thumbnail(self):
        with tempfile.TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            clip = self.clip(b"mock")
            def remove(command, **kwargs):
                Clip.objects.filter(pk=clip.pk).delete()
                Path(command[-1]).write_bytes(b"image")
            with patch("matches.posters.shutil.which", return_value="ffmpeg"), patch("matches.posters.subprocess.run", remove):
                make_poster(clip)
            self.assertFalse(list(Path(folder).rglob("*.jpg")))

    def test_no_file(self):
        self.assertIsNone(poster_url(SimpleNamespace(file=None)))
