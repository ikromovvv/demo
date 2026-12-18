import hashlib
from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.base import ContentFile, File
from django.core.files.storage import InMemoryStorage
from django.http import FileResponse
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.devices import digest
from accounts.models import Device, User

from .models import Clip, Demo, DemoUpload, Match


@override_settings(RENDER_AGENT_TOKEN="test-render-token")
class JobDemoRangeTests(TestCase):
    data = b"PBDEMS2\x00" + bytes(range(256)) * 32

    def setUp(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=media))
        self.owner = User.objects.create_user(
            username="range-owner", email="range-owner@example.test", steam_id="76561199000000001",
        )
        self.match = self.create_match(self.data)
        self.clip = Clip.objects.create(
            match=self.match, requested_by=self.owner, kind=Clip.Kind.MOMENT, round_number=1,
            start_tick=0, end_tick=5, status=Clip.Status.RENDERING, operator_claim=True,
        )
        self.path = f"/api/v1/render/jobs/{self.clip.pk}/demo"
        self.etag = f'"{self.match.demo.sha256}"'

    def create_match(self, content):
        demo = Demo.objects.create(
            sha256=hashlib.sha256(content).hexdigest(), file=ContentFile(content, name="fixture.dem"),
            size_bytes=len(content), original_name="fixture.dem",
        )
        DemoUpload.objects.create(demo=demo, user=self.owner)
        return Match.objects.create(demo=demo, map_name="fixture", rounds_played=1)

    def get(self, range_header=None, if_range=None, *, credential="Agent test-render-token", suffix=""):
        headers = {"Authorization": credential}
        if range_header is not None:
            headers["Range"] = range_header
        if if_range is not None:
            headers["If-Range"] = if_range
        return self.client.get(self.path + suffix, headers=headers)

    def check_bytes(self, response, status, content):
        # Django's test client closes the response when the stream is exhausted.
        self.assertEqual(response.status_code, status)
        self.assertEqual(response["Content-Length"], str(len(content)))
        self.assertEqual(b"".join(response.streaming_content), content)
        self.assertTrue(response.closed)

    def test_legacy_response_and_unsupported_ranges_are_full_streams(self):
        for requested in (None, "bytes=0-2", "bytes=-2", "bytes=1-,2-", "none=1-", "bytes=١-"):
            with self.subTest(requested=requested):
                response = self.get(requested)
                self.check_bytes(response, 200, self.data)
                self.assertEqual(response["ETag"], self.etag)
                self.assertIn("no-store", response["Cache-Control"])
                self.assertNotIn("Content-Range", response)

    def test_partial_stream_has_exact_representation_headers(self):
        for start in (0, 1, 4097, len(self.data) - 1):
            with self.subTest(start=start):
                response = self.get(f"bytes={start}-", self.etag if start else None)
                self.check_bytes(response, 206, self.data[start:])
                self.assertEqual(response["Content-Range"], f"bytes {start}-{len(self.data) - 1}/{len(self.data)}")
                self.assertEqual(response["Accept-Ranges"], "bytes")
                self.assertEqual(response["ETag"], self.etag)
                self.assertIn("no-transform", response["Cache-Control"])
                self.assertNotIn("Content-Encoding", response)

    def test_if_range_requires_exact_strong_tag_before_applying_bounds(self):
        for validator in ('"different"', f"W/{self.etag}", "", "Fri, 18 Dec 2026 00:00:00 GMT"):
            with self.subTest(validator=validator):
                response = self.get(f"bytes={len(self.data)}-", validator)
                self.check_bytes(response, 200, self.data)
                self.assertEqual(response["ETag"], self.etag)
                self.assertNotIn("Content-Range", response)

    def test_out_of_bounds_offsets_report_length_and_close_file(self):
        opened = []

        def capture(stream, *args, **kwargs):
            opened.append(stream)
            return FileResponse(stream, *args, **kwargs)

        for start in (str(len(self.data)), str(len(self.data) + 1), "9" * 5000):
            with self.subTest(start=start[:20]), patch("matches.clips.FileResponse", side_effect=capture):
                response = self.get(f"bytes={start}-", self.etag)
                self.assertEqual(response.status_code, 416)
                self.assertEqual(response["Content-Range"], f"bytes */{len(self.data)}")
                self.assertEqual(response["ETag"], self.etag)
                self.assertEqual(response.content, b"")
                self.assertTrue(opened[-1].closed)

    def test_non_filesystem_adapter_falls_back_to_old_full_stream(self):
        storage = InMemoryStorage()
        field = Demo._meta.get_field("file")
        storage.save(self.match.demo.file.name, ContentFile(self.data))
        with patch.object(field, "storage", storage):
            response = self.get("bytes=8-", self.etag)
        self.check_bytes(response, 200, self.data)
        self.assertNotIn("Accept-Ranges", response)

    def test_unseekable_file_falls_back_without_seeking_or_reading_upfront(self):
        class Unseekable(BytesIO):
            def seekable(self):
                return False

            def seek(self, *args):
                raise AssertionError("Unseekable file must not be repositioned")

        source = File(Unseekable(self.data))
        with patch.object(self.match.demo.file.storage, "open", return_value=source):
            response = self.get("bytes=8-", self.etag)
            self.assertEqual(source.tell(), 0)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Accept-Ranges", response)
        self.assertEqual(b"".join(response.streaming_content), self.data)
        self.assertTrue(source.closed)

    def test_length_mismatch_falls_back_to_full_stream(self):
        Demo.objects.filter(pk=self.match.demo_id).update(size_bytes=len(self.data) + 1)
        response = self.get("bytes=8-", self.etag)
        self.check_bytes(response, 200, self.data)
        self.assertNotIn("Accept-Ranges", response)

    def test_failed_seek_closes_the_stream_and_reopens_for_full_response(self):
        class RejectOffset(BytesIO):
            def seek(self, offset, whence=0):
                if offset == 8:
                    raise OSError("Range positioning failed")
                return super().seek(offset, whence)

        first = File(RejectOffset(self.data))
        replacement = File(BytesIO(self.data))
        with patch.object(self.match.demo.file.storage, "open", side_effect=[first, replacement]) as open_file:
            response = self.get("bytes=8-", self.etag)
        self.assertEqual(open_file.call_count, 2)
        self.assertTrue(first.closed)
        self.check_bytes(response, 200, self.data)
        self.assertTrue(replacement.closed)
        self.assertNotIn("Content-Range", response)

    def test_requires_current_authorization(self):
        foreign = User.objects.create_user(username="unrelated-render-device", email="foreign@example.test")
        for user, token in ((foreign, "foreign"), (self.owner, "owner")):
            Device.objects.create(user=user, name="PC", access_expires=timezone.now() + timedelta(minutes=1),
                                  access_hash=digest(token), refresh_hash=digest(token + "-refresh"))
        self.assertEqual(self.get("bytes=8-", credential="").status_code, 403)
        self.assertEqual(self.get("bytes=8-", credential="Device owner").status_code, 404)
        Clip.objects.filter(pk=self.clip.pk).update(operator_claim=False)
        self.assertEqual(self.get("bytes=8-").status_code, 404)
        self.assertEqual(self.get("bytes=8-", credential="Device foreign").status_code, 404)
        response = self.get("bytes=8-", credential="Device owner")
        self.check_bytes(response, 206, self.data[8:])
        Device.objects.filter(user=self.owner).update(revoked_at=timezone.now())
        self.assertEqual(self.get("bytes=8-", credential="Device owner").status_code, 403)
        Clip.objects.filter(pk=self.clip.pk).update(operator_claim=True, status=Clip.Status.READY)
        self.assertEqual(self.get("bytes=8-").status_code, 404)

    def test_expiry_and_invalid_source_take_precedence_over_range(self):
        self.assertEqual(self.get("bytes=8-", suffix="?source=0").status_code, 404)
        Demo.objects.filter(pk=self.match.demo_id).update(file=None)
        self.assertEqual(self.get("bytes=8-").status_code, 410)

    def test_montage_ranges_use_the_selected_source_and_recheck_access(self):
        second_data = self.data + b"second source"
        second = self.create_match(second_data)
        Clip.objects.filter(pk=self.clip.pk).update(
            steamid=self.owner.steam_id,
            sources=[{"match_id": match.pk, "demo_sha256": match.demo.sha256} for match in (self.match, second)],
        )
        etag = f'"{second.demo.sha256}"'
        self.assertEqual(self.get("bytes=8-").status_code, 404)
        self.assertEqual(self.get("bytes=8-", suffix="?source=2").status_code, 404)
        response = self.get("bytes=8-", etag, suffix="?source=1")
        self.check_bytes(response, 206, second_data[8:])
        self.assertEqual(response["ETag"], etag)
        DemoUpload.objects.filter(demo=second.demo, user=self.owner).delete()
        self.assertEqual(self.get("bytes=8-", etag, suffix="?source=1").status_code, 404)
