"""Short-lived playback links. The local handler supports seeking and never serves raw demos."""
from urllib.parse import urlencode

from django.core import signing
from django.views.decorators.http import require_safe

import mimetypes
import os
import re

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.utils._os import safe_join

RANGE = re.compile(r"bytes=(\d{0,20})-(\d{0,20})$")
CHUNK = 64 * 1024


def _read(path, start, length):
    with open(path, "rb") as f:
        f.seek(start)
        while length > 0:
            data = f.read(min(CHUNK, length))
            if not data:
                return
            length -= len(data)
            yield data


def serve(request, path):
    try:
        full = safe_join(settings.MEDIA_ROOT, path)
    except SuspiciousFileOperation:
        raise Http404 from None
    if not os.path.isfile(full):
        raise Http404
    size = os.path.getsize(full)
    kind = mimetypes.guess_type(full)[0] or "application/octet-stream"
    wanted = RANGE.match(request.headers.get("Range", ""))
    if not wanted or wanted.groups() == ("", ""):
        response = FileResponse(open(full, "rb"), content_type=kind)
    else:
        first, last = wanted.groups()
        if first:
            start, end = int(first), min(int(last), size - 1) if last else size - 1
        else:  # "bytes=-500": the last 500 bytes
            start, end = max(size - int(last), 0), size - 1
        if start >= size or start > end:
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response
        response = StreamingHttpResponse(_read(full, start, end - start + 1), status=206, content_type=kind)
        response["Content-Length"] = str(end - start + 1)
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Accept-Ranges"] = "bytes"
    return response

SIGNER_SALT = "demolens.clip.v1"


def clip_url(clip):
    if not clip.file:
        return None
    if settings.S3_BUCKET:
        return clip.file.url
    return signed_media_url(clip.file.name)


def signed_media_url(name):
    token = signing.TimestampSigner(salt=SIGNER_SALT).sign(name)
    return f"/media/{name}?" + urlencode({"ticket": token})


@require_safe
def playback(request, path):
    if settings.S3_BUCKET or not path.startswith("clips/") or not path.endswith((".mp4", ".jpg")):
        raise Http404
    try:
        name = signing.TimestampSigner(salt=SIGNER_SALT).unsign(
            request.GET.get("ticket", ""), max_age=settings.CLIP_URL_TTL
        )
    except signing.BadSignature:
        raise Http404 from None
    if name != path:
        raise Http404
    response = serve(request, path)
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response
