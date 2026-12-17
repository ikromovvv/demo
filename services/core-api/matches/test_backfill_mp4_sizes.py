import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from accounts.entitlements import mp4_storage_rejection, storage_by_type
from accounts.models import User

from .models import Clip
from .test_crosscheck import make_match


class BackfillMP4SizeTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("clip-owner", email="clip-owner@example.test")
        self.other = User.objects.create_user("other-owner", email="other-owner@example.test")
        self.match = make_match(self.owner, "legacy-clip.dem", (1, 2, 0))
        self.media = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(MEDIA_ROOT=self.media))

    def clip(self, name, *, contents=None, **overrides):
        if contents is not None:
            path = self.media / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents)
        return Clip.objects.create(**{
            "match": self.match, "requested_by": self.owner, "kind": Clip.Kind.ROUND,
            "round_number": 1, "steamid": "123", "player_name": "Player",
            "start_tick": 100, "end_tick": 200, "status": Clip.Status.READY,
            "file": name, **overrides,
        })

    def run_backfill(self, *options):
        stdout = StringIO()
        call_command("backfill_mp4_sizes", *options, stdout=stdout)
        return json.loads(stdout.getvalue())

    @override_settings(STORAGE_MP4_ENFORCE=True, STORAGE_MP4_FREE_BYTES="10")
    def test_dry_run_and_idempotent_quota_recovery_use_only_metadata(self):
        clip = self.clip("clips/private.mp4", contents=b"1234")
        storage = clip.file.storage
        self.assertEqual(mp4_storage_rejection(self.owner)[0], "mp4_storage_unknown")
        with patch.object(storage, "open") as file_open, patch.object(storage, "delete") as delete:
            preview = self.run_backfill()
            clip.refresh_from_db()
            self.assertIsNone(clip.size_bytes)
            self.assertEqual((preview["mode"], preview["measured"], preview["updated"]), ("dry-run", 1, 0))
            self.assertEqual(self.run_backfill("--apply")["updated"], 1)
            self.assertEqual(self.run_backfill("--apply")["scanned"], 0)
        file_open.assert_not_called()
        delete.assert_not_called()
        clip.refresh_from_db()
        self.assertEqual(clip.size_bytes, 4)
        self.assertEqual(clip.file.name, "clips/private.mp4")
        self.assertEqual((self.media / clip.file.name).read_bytes(), b"1234")
        self.assertEqual(storage_by_type(self.owner)["mp4"]["unknown_count"], 0)
        self.assertIsNone(mp4_storage_rejection(self.owner, 6))
        self.assertEqual(mp4_storage_rejection(self.owner, 7)[0], "mp4_storage_full")

    def test_pages_only_selected_owners_ready_unknown_clips_with_files(self):
        ignored = [
            self.clip("clips/orphan.mp4", requested_by=None),
            self.clip("clips/queued.mp4", status=Clip.Status.QUEUED),
            self.clip(""),
            self.clip(None),
            self.clip("clips/known.mp4", size_bytes=8),
            self.clip("clips/other.mp4", requested_by=self.other),
        ]
        first = self.clip("clips/first.mp4", contents=b"")
        second = self.clip("clips/second.mp4", contents=b"second")
        options = ("--apply", "--limit", "1", "--user-id", str(self.owner.pk))
        result = self.run_backfill(*options)
        self.assertEqual((result["scanned"], result["updated"], result["last_id"], result["has_more"]),
                         (1, 1, first.pk, True))
        result = self.run_backfill(*options, "--after-id", str(result["last_id"]))
        self.assertEqual((result["scanned"], result["updated"], result["last_id"], result["has_more"]),
                         (1, 1, second.pk, False))
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.size_bytes, second.size_bytes), (0, 6))
        for clip in ignored:
            original_size = clip.size_bytes
            clip.refresh_from_db()
            self.assertEqual(clip.size_bytes, original_size)

    def test_missing_and_invalid_metadata_remain_unknown_and_advance_cursor(self):
        missing = self.clip("clips/missing.mp4")
        invalid = [self.clip(f"clips/invalid-{i}.mp4") for i in range(3)]
        with patch.object(missing.file.storage, "size", side_effect=[
            FileNotFoundError("clips/missing.mp4"), -1, True, 2**53,
        ]):
            result = self.run_backfill("--apply")
        self.assertEqual((result["failed"], result["updated"], result["last_id"]), (4, 0, invalid[-1].pk))
        self.assertEqual(Clip.objects.filter(size_bytes__isnull=True).count(), 4)

    def test_rechecks_file_owner_state_and_size_after_reading_metadata(self):
        changes = [
            {"file": "clips/replacement.mp4"}, {"requested_by": self.other},
            {"status": Clip.Status.FAILED}, {"size_bytes": 7},
        ]
        fixtures = {f"clips/changing-{i}.mp4": self.clip(f"clips/changing-{i}.mp4") for i in range(len(changes))}
        replacements = dict(zip(fixtures, changes))

        def size(name):
            Clip.objects.filter(pk=fixtures[name].pk).update(**replacements[name])
            return 4

        storage = Clip._meta.get_field("file").storage
        with patch.object(storage, "size", side_effect=size):
            result = self.run_backfill("--apply")
        self.assertEqual((result["measured"], result["updated"], result["skipped"]), (4, 0, 4))
        self.assertEqual(list(Clip.objects.order_by("pk").values_list("size_bytes", flat=True)), [None, None, None, 7])

    def test_rejects_unbounded_or_invalid_arguments(self):
        for options in (("--limit", "0"), ("--limit", "1001"), ("--after-id", "-1"), ("--user-id", "0")):
            with self.subTest(options=options), self.assertRaises(CommandError):
                self.run_backfill(*options)
