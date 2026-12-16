"""A still picture for a finished clip (the thumbnail on its card): one frame from the middle of the video, saved next to it.
Made with ffmpeg the first time it is asked for; without ffmpeg or on remote storage there is simply no picture."""

import os
import shutil
import subprocess


def poster_name(clip_name: str) -> str:
    return os.path.splitext(clip_name)[0] + ".jpg"


def poster_url(clip) -> str | None:
    if not clip.file:
        return None
    try:
        video = clip.file.path
    except NotImplementedError:
        return None
    picture = poster_name(video)
    if not os.path.exists(picture):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg or not os.path.isfile(video):
            return None
        part = picture + ".part.jpg"
        try:
            subprocess.run([ffmpeg, "-y", "-v", "error", "-ss", str((clip.duration_s or 2) / 2), "-i", video, "-frames:v", "1", "-vf", "scale=640:-2", part],
                           check=True, timeout=15, capture_output=True)
            os.replace(part, picture)
        except (OSError, subprocess.SubprocessError):
            return None
    return f"/media/{poster_name(clip.file.name)}"
