"""Filesystem-independent parser tests and an opt-in private S3 integration test."""
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import SimpleTestCase, TestCase

from config.media import clip_url
from .storage import parser_path


class RemoteFile:
    @property
    def path(self):
        raise NotImplementedError

    def open(self, mode):
        return ContentFile(b"demo")


class ParserPathTests(SimpleTestCase):
    def test_cleanup_after_native_parse_error(self):
        demo = SimpleNamespace(file=RemoteFile(), sha256=hashlib.sha256(b"demo").hexdigest())
        with self.assertRaisesRegex(ValueError, "parse failed"):
            with parser_path(demo) as path:
                self.assertEqual(Path(path).read_bytes(), b"demo")
                raise ValueError("parse failed")
        self.assertFalse(Path(path).exists())

    def test_hash_mismatch_rejected_before_parser(self):
        with self.assertRaisesRegex(ValueError, "hash changed"):
            with parser_path(SimpleNamespace(file=RemoteFile(), sha256="wrong")):
                self.fail("corrupt file reached parser")


@skipUnless(os.getenv("RUN_STORAGE_TESTS") == "1" and os.getenv("S3_BUCKET", "").startswith("demolens-test-"),
            "needs an isolated S3 test bucket")
class PrivateBucketTests(TestCase):
    def test_private_playback_and_import(self):
        from .tests import DemoFlowTests, fake_result
        from .models import Demo
        from accounts.privacy import delete_account
        from accounts.models import User
        from rest_framework.test import APIClient

        user = User.objects.create_user(username="bucket-user")
        client = APIClient()
        client.force_authenticate(user)
        with patch("matches.tasks.run_parser", side_effect=fake_result):
            self.assertEqual(DemoFlowTests.upload(self, client, name=f"{uuid4().hex}.dem").status_code, 201)
        demo = Demo.objects.get()
        self.addCleanup(default_storage.delete, demo.file.name)
        self.assertEqual(demo.status, Demo.Status.ANALYZED)
        key = default_storage.save(f"clips/{uuid4().hex}.mp4", ContentFile(b"0123456789"))
        self.addCleanup(default_storage.delete, key)
        with default_storage.open(key) as source:
            self.assertEqual(source.read(), b"0123456789")
        from .models import Clip
        clip = Clip.objects.create(match=demo.match, file=key, requested_by=user, kind="moment",
                                   round_number=1, steamid="a1", player_name="player", start_tick=1, end_tick=2)
        url = clip_url(clip)
        with urlopen(Request(url, headers={"Range": "bytes=2-4"}), timeout=10) as response:
            self.assertEqual((response.status, response.read()), (206, b"234"))
        with self.assertRaises(HTTPError) as error:
            urlopen(url.split("?")[0], timeout=10)
        self.assertEqual(error.exception.code, 403)
        with self.captureOnCommitCallbacks(execute=True):
            delete_account(user)
        self.assertFalse(default_storage.exists(key))
        self.assertFalse(default_storage.exists(demo.file.name))


class KeyTests(SimpleTestCase):
    def test_simultaneous_uploads_do_not_share_a_storage_key(self):
        from concurrent.futures import ThreadPoolExecutor
        from .models import Demo

        def key(_):
            return Demo.file.field.generate_filename(Demo(), "match.dem")

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(len(set(pool.map(key, range(32)))), 32)
