from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.db import connections, transaction
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone

from accounts.devices import digest
from accounts.models import Device, Team, TeamMembership, User
from billing.models import TeamRenderGrant
from config.settings import _render_queue_aging_seconds

from .models import Clip
from .test_render_recovery import RecoveryFixtures, STEAM


class RenderQueueSettingsTests(SimpleTestCase):
    def test_aging_must_be_disabled_or_shorter_than_queue_lifetime(self):
        cases = {
            "": 0, "0": 0, "-1": 0, "1": 1, " 60 ": 60,
            "86399": 86_399, "86400": 0, "31536000": 0,
            "2.5": 0, "١": 0, "9" * 5000: 0,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw[:30]):
                self.assertEqual(_render_queue_aging_seconds(raw), expected)


class QueueFixtures(RecoveryFixtures):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()

    def user(self, name, role=User.Role.USER):
        return User.objects.create_user(name, email=f"{name}@example.test", role=role)

    def grant(self, owner, name, *, expires_at=None, revoked_at=None):
        team = Team.objects.create(name=name, created_by=owner)
        member = TeamMembership.objects.create(team=team, user=owner)
        return TeamRenderGrant.objects.create(
            membership=member, user=owner,
            expires_at=expires_at or self.now + timedelta(hours=1), revoked_at=revoked_at,
        )

    def clip(self, *, owner=None, seconds_old=0, priority=1, credit_cost=0, options=None):
        clip = Clip.objects.create(
            match=self.match, requested_by=owner or self.owner, kind=Clip.Kind.ROUND,
            round_number=1, player_name="test", steamid=STEAM, start_tick=100, end_tick=800,
            status=Clip.Status.QUEUED, priority=priority, credit_cost=credit_cost, options=options or {},
        )
        Clip.objects.filter(pk=clip.pk).update(created_at=self.now - timedelta(seconds=seconds_old))
        return clip

    def assert_claims(self, *clips, auth=None):
        for agent, clip in enumerate(clips):
            result = self._claim(f"renderer-{agent}", auth=auth)
            self.assertIsNotNone(result)
            self.assertEqual(result["id"], clip.pk)
        self.assertIsNone(self._claim(auth=auth))


queue_settings = override_settings(
    RENDER_AGENT_TOKEN="test-render-recovery", RENDER_QUEUE_AGING_SECONDS=60,
    RENDER_OPERATOR_MAX_ACTIVE=None, RENDER_OPERATOR_MAX_ACTIVE_CREDITS=None,
)


@queue_settings
class RenderQueueTests(QueueFixtures, TestCase):
    def test_aged_jobs_run_in_fifo_before_fresh_jobs_regardless_of_tier(self):
        pro = self.user("pro", User.Role.PRO)
        team = self.user("team")
        self.grant(team, "Team")
        oldest = self.clip(seconds_old=80)
        aged_first = self.clip(seconds_old=70, owner=pro)
        aged_second = self.clip(seconds_old=70, owner=team, priority=3)
        fresh = self.clip(seconds_old=50, owner=team, priority=3)
        self.assert_claims(oldest, aged_first, aged_second, fresh)

    def test_fresh_jobs_order_by_purchased_priority_then_tier_and_fifo(self):
        team = self.user("team")
        pro = self.user("pro", User.Role.PRO)
        admin = self.user("admin", User.Role.ADMIN)
        expired = self.user("expired")
        revoked = self.user("revoked")
        self.grant(team, "One")
        self.grant(team, "Two")
        self.grant(expired, "Expired", expires_at=self.now - timedelta(seconds=1))
        self.grant(revoked, "Revoked", revoked_at=self.now)
        fifo_first = self.clip(owner=expired, priority=2, seconds_old=10)
        fifo_second = self.clip(owner=revoked, priority=2, seconds_old=10)
        pro_older = self.clip(owner=admin, priority=2, seconds_old=2)
        pro_newer = self.clip(owner=pro, priority=2)
        team_standard = self.clip(owner=team, priority=2)
        team_economy = self.clip(owner=team)
        free_fast = self.clip(priority=3)
        self.assert_claims(free_fast, team_standard, pro_older, pro_newer, fifo_first, fifo_second, team_economy)

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE=3, RENDER_OPERATOR_MAX_ACTIVE_CREDITS=5)
    def test_aging_never_bypasses_capabilities_or_credit_capacity(self):
        incompatible = self.clip(seconds_old=110, options={"format": "4:3"})
        over_capacity = self.clip(seconds_old=100, credit_cost=6)
        eligible_aged = self.clip(seconds_old=90, credit_cost=3)
        eligible_fresh = self.clip(priority=3, credit_cost=2)
        self.assert_claims(eligible_aged, eligible_fresh)
        for clip in (incompatible, over_capacity):
            clip.refresh_from_db()
            self.assertEqual(clip.status, Clip.Status.QUEUED)

    @override_settings(RENDER_QUEUE_AGING_SECONDS=0)
    def test_disabled_keeps_purchased_priority_and_fifo_only(self):
        pro = self.user("pro", User.Role.PRO)
        team = self.user("team")
        self.grant(team, "Team")
        free = self.clip(seconds_old=100, priority=2)
        team_job = self.clip(owner=team, priority=2)
        paid = self.clip(owner=pro, priority=3)
        self.assert_claims(paid, free, team_job)

    def test_devices_keep_priority_order_for_their_own_jobs(self):
        Device.objects.create(
            user=self.owner, name="Desktop", access_hash=digest("queue-device"),
            refresh_hash=digest("queue-refresh"), access_expires=self.now + timedelta(hours=1),
        )
        other = self.user("other")
        self.clip(owner=other, seconds_old=100, priority=3)
        own_old = self.clip(seconds_old=90)
        own_fast = self.clip(priority=3)
        self.assert_claims(own_fast, own_old, auth={"HTTP_AUTHORIZATION": "Device queue-device"})

    def test_idle_checks_queue_without_looking_up_grants(self):
        with self.assertNumQueries(1):
            self.assertIsNone(self._claim())


@override_settings(
    RENDER_AGENT_TOKEN="test-render-recovery", RENDER_QUEUE_AGING_SECONDS=60,
    RENDER_OPERATOR_MAX_ACTIVE=None, RENDER_OPERATOR_MAX_ACTIVE_CREDITS=None,
)
class ConcurrentRenderQueueTests(QueueFixtures, TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update_skip_locked")
    def test_concurrent_claims_skip_locked_aged_job_and_claim_distinct_jobs(self):
        held = self.clip(seconds_old=100)
        aged = self.clip(seconds_old=90)
        fresh = self.clip(priority=3)
        gate = Barrier(2, timeout=10)

        def claim(agent):
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SET statement_timeout = '10s'")
                gate.wait()
                return self._claim(agent)["id"]
            finally:
                connections.close_all()

        with transaction.atomic(), ThreadPoolExecutor(max_workers=2) as pool:
            Clip.objects.select_for_update().get(pk=held.pk)
            claims = [pool.submit(claim, name) for name in ("one", "two")]
            self.assertCountEqual([job.result(timeout=15) for job in claims], [aged.pk, fresh.pk])
            held.refresh_from_db()
            self.assertEqual(held.status, Clip.Status.QUEUED)

        self.assertEqual(self._claim()["id"], held.pk)
