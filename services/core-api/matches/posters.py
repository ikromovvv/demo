"""Local clip thumbnails. Reads never spawn encoders or expose unsigned paths."""
import os
import shutil
import subprocess
import tempfile
from contextlib import suppress

from django.db import transaction

from config.media import signed_media_url
from .models import Clip


def poster_name(clip_name: str) -> str:
    return os.path.splitext(clip_name)[0] + ".jpg"


def _video(clip):
    if clip.file:
        with suppress(NotImplementedError):
            return clip.file.path
    return None


def poster_url(clip) -> str | None:
    video = _video(clip)
    if video and os.path.isfile(poster_name(video)):
        return signed_media_url(poster_name(clip.file.name))
    return None


def make_poster(clip):
    """Decode once after commit, outside the job lock. Deletion can win while decoding."""
    video = _video(clip)
    ffmpeg = shutil.which("ffmpeg")
    if not video or not ffmpeg or not os.path.isfile(video):
        return
    picture = poster_name(video)
    part = None
    try:
        with tempfile.NamedTemporaryFile(dir=os.path.dirname(picture), suffix=".jpg", delete=False) as tmp:
            part = tmp.name
        subprocess.run([ffmpeg, "-nostdin", "-y", "-v", "error", "-ss", str((clip.duration_s or 2) / 2),
                        "-protocol_whitelist", "file", "-f", "mov", "-i", video, "-frames:v", "1",
                        "-vf", "scale=640:-2", part], check=True, timeout=15, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        if os.path.getsize(part):
            with transaction.atomic():
                live = Clip.objects.select_for_update().filter(pk=clip.pk, file=clip.file.name, status=Clip.Status.READY)
                if live.first():
                    os.replace(part, picture)
    except (OSError, subprocess.SubprocessError):
        return
    finally:
        if part:
            with suppress(OSError):
                os.unlink(part)
