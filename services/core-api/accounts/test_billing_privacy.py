from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from billing.models import LedgerEntry, PromoCode, PromoRedemption, Subscription

from .models import User


class BillingPrivacyTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("billing-owner", email="owner@billing.test")
        self.other = User.objects.create_user("billing-other", email="other@billing.test")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.subscription = Subscription.objects.create(
            user=self.owner, period_end=timezone.now() + timedelta(days=30),
            source=Subscription.Source.PROVIDER, cancel_at_period_end=True,
        )
        self.payment = LedgerEntry.objects.create(
            user=self.owner, kind=LedgerEntry.Kind.PAYMENT, days=30, amount_minor=1234,
            currency="USD", note="private-admin-note", provider_ref="private-provider-reference",
        )
        self.refund = LedgerEntry.objects.create(
            user=self.owner, kind=LedgerEntry.Kind.REFUND, amount_minor=234, currency="USD",
            provider_ref="private-refund-reference", refunded_payment=self.payment,
        )
        self.other_entry = LedgerEntry.objects.create(
            user=self.other, kind=LedgerEntry.Kind.PAYMENT, days=7, amount_minor=4321,
            currency="EUR", provider_ref="private-foreign-reference",
        )
        self.promo = PromoCode.objects.create(code="PRIVATE-PROMO-FIXTURE", days=7)
        PromoRedemption.objects.create(user=self.owner, code=self.promo)
        self.promo_grant = LedgerEntry.objects.create(
            user=self.owner, kind=LedgerEntry.Kind.PROMO, days=7, note=self.promo.code,
        )

    def test_export_uses_billing_field_allowlist_and_owner_scope(self):
        response = self.client.get("/api/v1/auth/me/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        billing = response.json()["billing"]
        self.assertEqual(billing["subscription"], {
            "source": "provider",
            "period_end": self.subscription.period_end.isoformat(),
            "cancel_at_period_end": True,
            "created_at": self.subscription.created_at.isoformat(),
        })
        self.assertEqual(billing["history"], [
            {
                "id": self.promo_grant.pk, "kind": "promo", "days": 7, "amount_minor": 0,
                "currency": "", "created_at": self.promo_grant.created_at.isoformat(),
            },
            {
                "id": self.refund.pk, "kind": "refund", "days": 0, "amount_minor": 234,
                "currency": "USD", "created_at": self.refund.created_at.isoformat(),
            },
            {
                "id": self.payment.pk, "kind": "payment", "days": 30, "amount_minor": 1234,
                "currency": "USD", "created_at": self.payment.created_at.isoformat(),
            },
        ])
        for private_value in (
            self.payment.note, self.payment.provider_ref, self.refund.provider_ref,
            self.other_entry.provider_ref, self.promo.code,
        ):
            self.assertNotContains(response, private_value)

        self.client.force_authenticate(self.other)
        other_billing = self.client.get("/api/v1/auth/me/export").json()["billing"]
        self.assertIsNone(other_billing["subscription"])
        self.assertEqual([row["id"] for row in other_billing["history"]], [self.other_entry.pk])

    def test_export_includes_history_beyond_billing_screen_limit(self):
        LedgerEntry.objects.bulk_create([
            LedgerEntry(user=self.owner, kind=LedgerEntry.Kind.ADMIN, days=1)
            for _ in range(50)
        ])
        billing = self.client.get("/api/v1/auth/me/export").json()["billing"]
        self.assertEqual(len(billing["history"]), 53)
        self.assertIn(self.payment.pk, [row["id"] for row in billing["history"]])

    def test_account_erasure_cascades_to_owner_billing_rows(self):
        other_subscription = Subscription.objects.create(
            user=self.other, period_end=timezone.now() + timedelta(days=7),
        )
        response = self.client.post("/api/v1/auth/me/delete", {"username": self.owner.username}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(Subscription.objects.values_list("pk", flat=True)), [other_subscription.pk])
        self.assertEqual(list(LedgerEntry.objects.values_list("pk", flat=True)), [self.other_entry.pk])
        self.assertFalse(PromoRedemption.objects.filter(code=self.promo).exists())
        self.assertTrue(PromoCode.objects.filter(pk=self.promo.pk).exists())
