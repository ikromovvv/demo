from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from django.db import connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature

from accounts.entitlements import storage_by_type
from accounts.models import User

from .models import Demo, DemoUpload, MatchPositions
from .tasks import save_result
from .tests import fake_result


def result_with_positions():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "test.dem"
        path.write_bytes(b"synthetic")
        result = fake_result(path)
    result["positions"] = {"step": 32, "rounds": {"1": {"t": [100], "p": {"a1": [[25, 5, 0, 100]]}}}}
    return result


def new_demo(index):
    return Demo.objects.create(sha256=f"{index:064x}", original_name="synthetic.dem", size_bytes=10)


@override_settings(STORAGE_REPLAY_LINK_ENFORCE=True, STORAGE_REPLAY_FREE_BYTES="1", STORAGE_REPLAY_PRO_BYTES="10000")
class PendingReplayTests(TestCase):
    def setUp(self):
        self.demo = new_demo(1)
        self.owner = User.objects.create_user("first", email="first@example.test")
        self.link = DemoUpload.objects.create(demo=self.demo, user=self.owner, replay_pending=True)

    def test_first_parse_preserves_shared_stats_and_prior_grants(self):
        peer = User.objects.create_user("second", email="second@example.test", role=User.Role.PRO)
        legacy = User.objects.create_user("legacy", email="legacy@example.test")
        shared = DemoUpload.objects.create(demo=self.demo, user=peer, replay_pending=True)
        previous = DemoUpload.objects.create(demo=self.demo, user=legacy)
        result = result_with_positions()
        match = save_result(self.demo, result)
        self.assertTrue(match.players.exists())
        self.assertEqual(self.demo.status, Demo.Status.ANALYZED)
        self.link.refresh_from_db()
        self.assertFalse(self.link.replay_pending)
        self.assertEqual(self.link.replay_denial, "replay_storage_full")
        self.assertEqual(storage_by_type(self.owner)["replay"]["count"], 0)
        with override_settings(STORAGE_REPLAY_PRO_BYTES="1"):
            save_result(self.demo, result)
        for link in (shared, previous):
            link.refresh_from_db()
            self.assertFalse(link.replay_pending)
            self.assertEqual(link.replay_denial, "")
            self.assertEqual(storage_by_type(link.user)["replay"]["known_bytes"], match.positions.size_bytes)

    def test_unavailable_positions_leave_decision_pending_for_future_reparse(self):
        result = result_with_positions()
        positions = result.pop("positions")
        save_result(self.demo, result)
        self.link.refresh_from_db()
        self.assertTrue(self.link.replay_pending)
        with override_settings(STORAGE_REPLAY_LINK_ENFORCE=False):
            save_result(self.demo, {**result, "positions": positions})
        self.link.refresh_from_db()
        self.assertFalse(self.link.replay_pending)
        self.assertEqual(self.link.replay_denial, "")


class ConcurrentReplayParseTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    @override_settings(STORAGE_REPLAY_LINK_ENFORCE=True)
    def test_two_pending_parses_only_grant_one_last_slot(self):
        owner = User.objects.create_user("same", email="same@example.test")
        sample = save_result(new_demo(1), result_with_positions())
        limit = MatchPositions.objects.get(match=sample).size_bytes
        demos = [new_demo(i) for i in (2, 3)]
        for demo in demos:
            DemoUpload.objects.create(demo=demo, user=owner, replay_pending=True)
        barrier = Barrier(2)

        def parse(pk):
            try:
                result = result_with_positions()
                with transaction.atomic():
                    demo = Demo.objects.select_for_update().get(pk=pk)
                    barrier.wait(timeout=10)
                    save_result(demo, result)
            finally:
                connections.close_all()

        with override_settings(STORAGE_REPLAY_FREE_BYTES=str(limit)), ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(parse, [d.pk for d in demos]))
        self.assertCountEqual(DemoUpload.objects.filter(user=owner).values_list("replay_denial", flat=True),
                              ["", "replay_storage_full"])
        self.assertEqual(storage_by_type(owner)["replay"]["known_bytes"], limit)
        self.assertEqual(Demo.objects.filter(status=Demo.Status.ANALYZED).count(), 3)
