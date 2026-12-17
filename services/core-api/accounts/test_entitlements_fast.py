from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from aigw import gateway
from aigw.models import AiUsage
from matches.models import Clip, Demo, DemoUpload, Match, MatchPositions

from . import entitlements as ent
from .models import ApiKey, User, Webhook


@override_settings(
    AI_MONTHLY_BUDGET_USD=1,
    STORAGE_REPLAY_FREE_BYTES="100",
    STORAGE_REPLAY_PRO_BYTES="80",
    STORAGE_MP4_FREE_BYTES=50,
)
class EntitlementsFastTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", email="owner@example.test", credits=7)
        self.other = User.objects.create_user("other", email="other@example.test", role=User.Role.PRO)
        self.factory = APIRequestFactory()

    def response(self, user):
        request = self.factory.get("/api/v1/auth/entitlements")
        force_authenticate(request, user=user)
        response = ent.EntitlementsView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        return response.data

    def orm_reference(self, user):
        storage = ent.storage_by_type(user)
        return {
            "plan": ent.plan_of(user),
            "storage": ent._meter(storage["raw"]["known_bytes"], storage["raw"]["limit_bytes"]),
            "storage_by_type": storage,
            "api_keys": ent._meter(user.api_keys.filter(revoked_at__isnull=True).count(), ent.limit(user, "api_keys")),
            "webhooks": ent._meter(user.webhooks.count(), ent.limit(user, "webhooks")),
            "ai_usd": ent._meter(float(gateway.month_spend(user)), ent.ai_budget_usd(user)),
            "credits": user.credits,
            "billing": "not_available",
        }

    def replay(self, index, *, size=None, file="demo.dem", raw_size=20, **upload):
        demo = Demo.objects.create(
            sha256=f"{index:064x}", original_name="demo.dem", file=file, size_bytes=raw_size,
        )
        DemoUpload.objects.create(user=self.owner, demo=demo, **upload)
        match = Match.objects.create(demo=demo, map_name="de_test", rounds_played=1)
        MatchPositions.objects.create(match=match, data={"rounds": {}}, size_bytes=size)
        return match

    def test_owner_scopes_and_orm_response_parity(self):
        now = datetime(2026, 2, 1, 1, tzinfo=timezone.utc)
        with patch("aigw.gateway.timezone.now", return_value=now):
            self.assertEqual(self.response(self.owner), self.orm_reference(self.owner))

            shared = self.replay(1, size=80, raw_size=ent.limit(self.owner, "storage_bytes") * 4 // 5)
            DemoUpload.objects.create(user=self.other, demo=shared.demo)
            self.replay(2, file=None)  # Kept replay without a raw file or known size.
            self.replay(3, size=100, file="", replay_denial=DemoUpload.ReplayDenial.FULL)
            self.replay(4, size=200, file=None, replay_pending=True)

            common = dict(match=shared, kind=Clip.Kind.MOMENT, round_number=1, start_tick=0, end_tick=1)
            for user, file, size, status in (
                (self.owner, "finished.mp4", 50, Clip.Status.READY),
                (self.owner, "legacy.mp4", None, Clip.Status.READY),
                (self.owner, "waiting.mp4", 500, Clip.Status.QUEUED),
                (self.owner, "", 500, Clip.Status.READY),
                (self.owner, None, 500, Clip.Status.READY),
                (self.other, "other.mp4", 70, Clip.Status.READY),
            ):
                Clip.objects.create(**common, requested_by=user, status=status, file=file, size_bytes=size)

            for number, user, revoked_at in ((1, self.owner, None), (2, self.owner, now), (3, self.other, None)):
                ApiKey.objects.create(user=user, name="test", prefix="test", key_hash=f"{number:064x}", revoked_at=revoked_at)
            for user, active in ((self.owner, True), (self.owner, False), (self.other, True)):
                Webhook.objects.create(user=user, url="https://example.test/hook", secret="fixture", active=active)

            for user, created_at, cost, refused in (
                (self.owner, datetime(2026, 1, 31, 23, 59, 59, tzinfo=timezone.utc), "0.50", False),
                (self.owner, datetime(2026, 2, 1, tzinfo=timezone.utc), "0.30", False),
                (self.owner, now, "0.50", True),
                (self.other, now, "1.00", False),
            ):
                usage = AiUsage.objects.create(user=user, kind="chat", provider="test", model="test",
                                               cost_usd=Decimal(cost), refused=refused)
                AiUsage.objects.filter(pk=usage.pk).update(created_at=created_at)

            owner = self.response(self.owner)
            other = self.response(self.other)
            self.assertEqual(owner, self.orm_reference(self.owner))
            self.assertEqual(other, self.orm_reference(self.other))
            self.assertEqual((owner["api_keys"]["used"], owner["webhooks"]["used"]), (1, 2))
            self.assertEqual((owner["ai_usd"]["used"], other["ai_usd"]["used"]), (0.8, 1.0))
            self.assertTrue(owner["ai_usd"]["warn"])
            self.assertTrue(owner["storage"]["warn"])
            self.assertFalse(owner["storage"]["full"])
            self.assertEqual(owner["storage_by_type"]["replay"], {
                "count": 2, "unknown_count": 1, "known_bytes": 80,
                "limit_bytes": 100, "warn": True, "full": False,
            })
            self.assertTrue(other["storage_by_type"]["replay"]["full"])
            self.assertTrue(owner["storage_by_type"]["mp4"]["full"])
            self.assertEqual(owner["storage_by_type"]["mp4"]["unknown_count"], 1)
