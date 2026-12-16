"""Development serving of /media with HTTP byte ranges. Django's own `static()` answers every request with the whole file,
so iPhone video players refuse to play a clip and browsers cannot seek in it. Production serves media from the web server
or object storage, which do this themselves."""

import mimetypes
import os
import re

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.utils._os import safe_join

RANGE = re.compile(r"bytes=(\d*)-(\d*)$")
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
