from types import SimpleNamespace

from django.test import TestCase

from accounts.models import User

from .clips import ClaimView
from .models import Clip
from .test_crosscheck import STEAM, make_match


class IdleRenderClaimTests(TestCase):
    def setUp(self):
        self.view = ClaimView()
        self.request = SimpleNamespace(data={})
        self.owner = User.objects.create_user("idle-owner", email="idle-owner@example.test")
        self.device = SimpleNamespace(user_id=self.owner.pk)

    def _claim(self, device=None):
        return self.view.claim_job(self.request, "idle-agent", device)

    def _queue(self, owner):
        match = make_match(owner, "idle-claim.dem", (10, 8, 2))
        match.demo.file = "demos/idle-claim.dem"
        match.demo.save(update_fields=["file"])
        return Clip.objects.create(
            match=match, requested_by=owner, kind=Clip.Kind.ROUND,
            round_number=1, steamid=STEAM, player_name="Player",
            start_tick=100, end_tick=900,
        )

    def test_idle_operator_and_device_each_use_one_query(self):
        for device in (None, self.device):
            with self.assertNumQueries(1):
                self.assertIsNone(self._claim(device))

    def test_device_stays_idle_when_another_account_has_work(self):
        other = User.objects.create_user("idle-other", email="idle-other@example.test")
        clip = self._queue(other)
        with self.assertNumQueries(1):
            self.assertIsNone(self._claim(self.device))
        self.assertEqual(self._claim()["id"], clip.pk)

    def test_new_job_is_visible_after_empty_poll(self):
        self.assertIsNone(self._claim(self.device))
        clip = self._queue(self.owner)
        self.assertEqual(self._claim(self.device)["id"], clip.pk)
