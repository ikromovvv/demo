import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import TestCase

from accounts.models import User

from .models import MatchPositions
from .tasks import save_result
from .test_crosscheck import make_match
from .tests import fake_result


class ReplaySizeTests(TestCase):
    def test_reparse_records_compact_utf8_size_then_removes_stale_size(self):
        owner = User.objects.create_user("meter", email="meter@example.com")
        match = make_match(owner, "meter-fixture.dem", (1, 1, 0))
        legacy = MatchPositions.objects.create(match=match, data={"step": 32, "rounds": {}})
        self.assertIsNone(legacy.size_bytes)

        with TemporaryDirectory() as directory:
            demo_path = Path(directory) / "fixture.dem"
            demo_path.write_bytes(b"synthetic replay fixture")
            result = fake_result(demo_path)
        result["positions"] = {"step": 32, "rounds": {"1": {"t": [100], "p": {"a1": [[25, 5, 0, 100]]}}},
                               "events": {"1": [{"tick": 100, "kind": "plant", "site": "É", "steamid": "a1"}]}}
        save_result(match.demo, result)
        legacy.refresh_from_db()
        self.assertEqual(legacy.data["bounds"], [25, 5, 25, 5])
        self.assertEqual(legacy.size_bytes, len(json.dumps(
            legacy.data, ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")))
        self.assertGreater(legacy.size_bytes, len(json.dumps(legacy.data, ensure_ascii=False, separators=(",", ":"))))

        # A legacy worker only updates data, so its replacement can leave a stale size.
        previously_measured = legacy.size_bytes
        replacement = {**result["positions"], "events": {}}
        MatchPositions.objects.filter(pk=legacy.pk).update(data=replacement)
        legacy.refresh_from_db()
        self.assertEqual(legacy.data, replacement)
        self.assertEqual(legacy.size_bytes, previously_measured)

        # If legacy writers ran during rollout, invalidate measurements before resuming.
        MatchPositions.objects.filter(size_bytes__isnull=False).update(size_bytes=None)
        legacy.refresh_from_db()
        self.assertEqual(legacy.data, replacement)
        self.assertIsNone(legacy.size_bytes)

        result["positions"] = replacement
        save_result(match.demo, result)
        legacy.refresh_from_db()
        self.assertEqual(legacy.data["events"], {})
        self.assertEqual(legacy.size_bytes, len(json.dumps(
            legacy.data, ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")))
        self.assertNotEqual(legacy.size_bytes, previously_measured)

        result.pop("positions")
        save_result(match.demo, result)
        self.assertFalse(MatchPositions.objects.filter(match=match).exists())
