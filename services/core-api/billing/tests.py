from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.entitlements import plan_of
from accounts.models import Notification, User

from . import service
from .models import LedgerEntry, PromoCode, Subscription


def client(u):
    c = APIClient()
    c.force_authenticate(u)
    return c


class BillingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("bl", email="bl@example.com", password="x" * 12)
        self.c = client(self.u)

    def test_state_for_a_free_user_says_no_provider(self):
        r = self.c.get("/api/v1/billing").json()
        self.assertEqual((r["plan"], r["subscription"], r["provider"]), ("free", None, None))

    def test_promo_grants_pro_and_extends_from_the_current_end(self):
        PromoCode.objects.create(code="WELCOME30", days=30, max_uses=5)
        r = self.c.post("/api/v1/billing/promo", {"code": " welcome30 "}, format="json").json()
        self.assertEqual(r["plan"], "pro")
        self.u.refresh_from_db()
        self.assertEqual(plan_of(self.u), "pro")
        first_end = Subscription.objects.get().period_end
        PromoCode.objects.create(code="MORE10", days=10)
        self.c.post("/api/v1/billing/promo", {"code": "MORE10"}, format="json")
        self.assertEqual(Subscription.objects.get().period_end, first_end + timedelta(days=10))
        self.assertEqual(LedgerEntry.objects.filter(user=self.u, kind="promo").count(), 2)

    def test_promo_rules_one_use_per_person_limits_expiry_and_one_vague_error(self):
        p = PromoCode.objects.create(code="ONCE", days=7, max_uses=1)
        self.assertEqual(self.c.post("/api/v1/billing/promo", {"code": "ONCE"}, format="json").status_code, 200)
        self.assertEqual(self.c.post("/api/v1/billing/promo", {"code": "ONCE"}, format="json").json()["code"], "promo_invalid")  # now exhausted
        other = client(User.objects.create_user("b2", email="b2@example.com", password="x" * 12))
        self.assertEqual(other.post("/api/v1/billing/promo", {"code": "ONCE"}, format="json").json()["code"], "promo_invalid")
        PromoCode.objects.create(code="OLD", days=7, expires_at=timezone.now() - timedelta(days=1))
        PromoCode.objects.create(code="OFF", days=7, active=False)
        for bad in ("OLD", "OFF", "NOPE12"):
            r = other.post("/api/v1/billing/promo", {"code": bad}, format="json")
            self.assertEqual((r.status_code, r.json()["detail"]), (400, "This code is not valid."))
        PromoCode.objects.filter(pk=p.pk).update(max_uses=9)
        self.assertEqual(self.c.post("/api/v1/billing/promo", {"code": "ONCE"}, format="json").json()["code"], "promo_used")

    def test_cancel_and_resume_keep_access_to_the_end(self):
        self.assertEqual(self.c.post("/api/v1/billing/cancel").status_code, 400)
        service.grant(self.u, 30, "admin", "admin")
        r = self.c.post("/api/v1/billing/cancel").json()
        self.assertEqual((r["subscription"]["cancel_at_period_end"], r["plan"]), (True, "pro"))
        self.assertFalse(self.c.post("/api/v1/billing/resume").json()["subscription"]["cancel_at_period_end"])

    def test_expiry_returns_to_free_keeps_hand_given_pro_and_notifies_once(self):
        service.grant(self.u, 5, "admin", "admin")
        hand = User.objects.create_user("hp", email="hp@example.com", password="x" * 12, role="pro")
        Subscription.objects.update(period_end=timezone.now() - timedelta(minutes=1))
        self.assertEqual(service.expire_due(), 1)
        self.u.refresh_from_db(); hand.refresh_from_db()
        self.assertEqual((plan_of(self.u), plan_of(hand)), ("free", "pro"))
        self.assertEqual(Notification.objects.filter(user=self.u, kind="pro_ended").count(), 1)
        self.assertEqual(service.expire_due(), 0)

    def test_admin_role_is_never_downgraded_and_provider_refs_are_idempotent(self):
        adm = User.objects.create_user("ad", email="ad@example.com", password="x" * 12, role="admin")
        service.grant(adm, 1, "admin", "admin")
        Subscription.objects.update(period_end=timezone.now() - timedelta(minutes=1))
        service.expire_due()
        adm.refresh_from_db()
        self.assertEqual(adm.role, "admin")
        self.assertIsNotNone(service.grant(self.u, 30, "provider", "payment", amount_minor=500, currency="USD", provider_ref="evt_1"))
        self.assertIsNone(service.grant(self.u, 30, "provider", "payment", amount_minor=500, currency="USD", provider_ref="evt_1"))
        self.assertEqual(LedgerEntry.objects.filter(provider_ref="evt_1").count(), 1)

    def test_days_are_bounded(self):
        for d in (0, -3, 99999):
            with self.assertRaises(ValueError):
                service.grant(self.u, d, "admin", "admin")
