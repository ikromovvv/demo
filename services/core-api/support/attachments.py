"""Bounded uploads and private downloads for support messages."""

from pathlib import PurePosixPath

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.uploadhandler import FileUploadHandler
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.utils.text import get_valid_filename
from rest_framework.exceptions import ParseError, ValidationError
from rest_framework.parsers import MultiPartParser

from .models import TicketAttachment

MAX_FILE_SIZE = 2 * 1024 * 1024
MAX_FILES = 3
MAX_THREAD_BYTES = 12 * 1024 * 1024
MAX_UPLOADER_BYTES = 24 * 1024 * 1024
MAX_THREAD_FILES = 12
MAX_UPLOADER_FILES = 48


class AttachmentLimits(FileUploadHandler):
    """Stop oversized multipart files while parsing, before Django buffers them."""

    def __init__(self, request):
        super().__init__(request)
        self.count = 0

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.count += 1
        if self.field_name != "attachments":
            raise ParseError({"attachments": "Send files in the attachments field."})
        if self.count > MAX_FILES:
            raise ParseError({"attachments": f"Attach up to {MAX_FILES} files per message."})

    def receive_data_chunk(self, raw_data, start):
        if start + len(raw_data) > MAX_FILE_SIZE:
            raise ParseError({"attachments": "Each file must be at most 2 MiB."})
        return raw_data

    def file_complete(self, file_size):
        return None


class AttachmentParser(MultiPartParser):
    def parse(self, stream, media_type=None, parser_context=None):
        request = parser_context["request"]
        raw_length = request.META.get("CONTENT_LENGTH")
        if raw_length:
            try:
                length = int(raw_length)
            except ValueError:
                raise ParseError("Invalid Content-Length.")
            if length > MAX_FILES * MAX_FILE_SIZE + 64 * 1024:
                raise ParseError({"attachments": "The attachment request is too large."})
        request.upload_handlers.insert(0, AttachmentLimits(request))
        return super().parse(stream, media_type, parser_context)


def _acceptable_content(extension, data):
    if extension == ".png":
        return (
            data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
            and data.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82")
            and 0 < int.from_bytes(data[16:20], "big") <= 8192
            and 0 < int.from_bytes(data[20:24], "big") <= 8192
        )
    if extension in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    if extension in {".txt", ".log"}:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return False
        return bool(text.strip()) and all(char in "\n\r\t" or char.isprintable() for char in text)
    return False


def read_attachments(request):
    attachments = []
    for file in request.FILES.getlist("attachments"):
        if not 0 < file.size <= MAX_FILE_SIZE:
            raise ValidationError({"attachments": "Each file must be nonempty and at most 2 MiB."})
        try:
            filename = get_valid_filename(PurePosixPath(file.name.replace("\\", "/")).name)
        except SuspiciousFileOperation:
            raise ValidationError({"attachments": "Invalid filename."})
        if len(filename) > 120:
            raise ValidationError({"attachments": "Use filenames up to 120 characters."})
        data = file.read(MAX_FILE_SIZE + 1)
        if len(data) != file.size or not _acceptable_content(PurePosixPath(filename).suffix.lower(), data):
            raise ValidationError({"attachments": "Use a PNG or JPEG image, or a UTF-8 .txt or .log file."})
        attachments.append(TicketAttachment(filename=filename, data=data, size=len(data)))
    return attachments


def save_attachments(message, attachments):
    """The caller holds the uploader and ticket row locks for quota checks and writes."""
    if not attachments:
        return
    incoming = sum(attachment.size for attachment in attachments)
    # Internal attachments have a separate thread budget so ticket owners cannot infer their use.
    thread = TicketAttachment.objects.filter(message__ticket=message.ticket, message__internal=message.internal)
    uploaded = TicketAttachment.objects.filter(message__author=message.author)
    for files, max_count, max_bytes, error in (
        (thread, MAX_THREAD_FILES, MAX_THREAD_BYTES, "This ticket has reached its attachment storage limit."),
        (uploaded, MAX_UPLOADER_FILES, MAX_UPLOADER_BYTES, "You have reached your support attachment storage limit."),
    ):
        usage = files.aggregate(count=Count("id"), total=Sum("size", default=0))
        if usage["count"] + len(attachments) > max_count or usage["total"] + incoming > max_bytes:
            raise ValidationError({"attachments": error})
    for attachment in attachments:
        attachment.message = message
    TicketAttachment.objects.bulk_create(attachments)


def send_attachment(attachment):
    response = HttpResponse(bytes(attachment.data), content_type="application/octet-stream")
    response["Content-Disposition"] = content_disposition_header(True, attachment.filename)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
