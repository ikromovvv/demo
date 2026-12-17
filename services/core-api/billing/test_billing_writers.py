from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User

from . import service
from .models import LedgerEntry, PromoCode, PromoRedemption, Subscription


class BillingWriterTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user("billing-owner")
        self.api = APIClient()
        self.api.force_authenticate(self.owner)

    def test_suspended_after_authentication_cannot_redeem_or_cancel(self):
        promo = PromoCode.objects.create(code="SUSPENDED", days=7)
        sub = service.grant(self.owner, 1, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        for action in ("promo", "cancel", "resume"):
            response = self.api.post(f"/api/v1/billing/{action}", {"code": promo.code})
            self.assertIn(response.status_code, (401, 403))
        promo.refresh_from_db()
        sub.refresh_from_db()
        self.assertEqual(promo.used, 0)
        self.assertFalse(sub.cancel_at_period_end)
        self.assertEqual(LedgerEntry.objects.count(), 1)

    def test_promo_rolls_back_counter_redemption_subscription_and_ledger(self):
        promo = PromoCode.objects.create(code="ROLLBACK", days=7)
        grant = service.grant

        def interrupted_grant(*args, **kwargs):
            grant(*args, **kwargs)
            raise RuntimeError("interrupted")

        with patch.object(service, "grant", side_effect=interrupted_grant):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.api.post("/api/v1/billing/promo", {"code": promo.code})
        promo.refresh_from_db()
        self.owner.refresh_from_db()
        self.assertEqual(promo.used, 0)
        self.assertEqual(self.owner.role, User.Role.USER)
        self.assertFalse(PromoRedemption.objects.exists())
        self.assertFalse(Subscription.objects.exists())
        self.assertFalse(LedgerEntry.objects.exists())
        self.assertEqual(self.api.post("/api/v1/billing/promo", {"code": promo.code}).status_code, 200)

    def test_cancel_and_resume_preserve_period_and_reject_expired_subscriptions(self):
        sub = service.grant(self.owner, 7, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)
        for action, cancelled in (("cancel", True), ("resume", False)):
            response = self.api.post(f"/api/v1/billing/{action}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["subscription"]["cancel_at_period_end"], cancelled)
            current = Subscription.objects.get(pk=sub.pk)
            self.assertEqual(current.period_end, sub.period_end)
            self.assertEqual(current.cancel_at_period_end, cancelled)

        Subscription.objects.filter(pk=sub.pk).update(period_end=timezone.now() - timedelta(seconds=1))
        for action in ("cancel", "resume"):
            self.assertEqual(self.api.post(f"/api/v1/billing/{action}").json()["code"], "no_subscription")
        self.assertFalse(Subscription.objects.get(pk=sub.pk).cancel_at_period_end)
        self.assertEqual(LedgerEntry.objects.count(), 1)


class BillingAdminWriterTests(TestCase):
    def setUp(self):
        owner = User.objects.create_user("admin-grant-owner", email="owner@example.com")
        self.sub = service.grant(owner, 7, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)
        self.staff = User.objects.create_user("billing-staff", email="staff@example.com", is_staff=True)
        self.staff.user_permissions.add(Permission.objects.get(codename="view_subscription"))
        self.client.force_login(self.staff)
        self.subscriptions = reverse("admin:billing_subscription_changelist")

    def post_grant(self):
        return self.client.post(self.subscriptions, {"action": "add_30_days", "_selected_action": str(self.sub.pk)})

    def test_staff_needs_change_permission_to_grant(self):
        self.assertNotContains(self.client.get(self.subscriptions), 'value="add_30_days"')
        self.post_grant()
        self.assertEqual(Subscription.objects.get(pk=self.sub.pk).period_end, self.sub.period_end)
        self.assertEqual(LedgerEntry.objects.count(), 1)

        self.staff.user_permissions.add(Permission.objects.get(codename="change_subscription"))
        self.assertEqual(self.post_grant().status_code, 302)
        self.assertEqual(Subscription.objects.get(pk=self.sub.pk).period_end, self.sub.period_end + timedelta(days=30))
        grant = LedgerEntry.objects.first()
        self.assertEqual((grant.user_id, grant.kind, grant.days), (self.sub.user_id, LedgerEntry.Kind.ADMIN, 30))

    def test_direct_admin_subscription_mutations_are_disabled(self):
        operator = User.objects.create_superuser("billing-superuser", email="billing-admin@example.com")
        self.client.force_login(operator)
        self.assertEqual(self.client.get(reverse("admin:billing_subscription_add")).status_code, 403)
        self.assertEqual(self.client.post(reverse("admin:billing_subscription_delete", args=[self.sub.pk])).status_code, 403)
        response = self.client.post(reverse("admin:billing_subscription_change", args=[self.sub.pk]), {
            "source": Subscription.Source.PROVIDER,
            "cancel_at_period_end": "on",
        })
        self.assertEqual(response.status_code, 403)
        current = Subscription.objects.get(pk=self.sub.pk)
        self.assertEqual(current.source, Subscription.Source.ADMIN)
        self.assertFalse(current.cancel_at_period_end)
        self.assertEqual(current.period_end, self.sub.period_end)

    def test_promo_admin_edit_does_not_overwrite_use_count(self):
        operator = User.objects.create_superuser("promo-superuser", email="promo-admin@example.com")
        self.client.force_login(operator)
        promo = PromoCode.objects.create(code="KEEP-USE-COUNT", days=7, max_uses=5)
        promo_admin = admin.site.get_model_admin(PromoCode)
        save_model = promo_admin.save_model

        def save_after_redemption(request, obj, form, change):
            PromoCode.objects.filter(pk=promo.pk).update(used=1)
            save_model(request, obj, form, change)

        with patch.object(promo_admin, "save_model", side_effect=save_after_redemption):
            response = self.client.post(reverse("admin:billing_promocode_change", args=[promo.pk]), {
                "code": promo.code, "days": 7, "max_uses": 5, "active": "on", "note": "Updated note",
            })
        self.assertEqual(response.status_code, 302)
        promo.refresh_from_db()
        self.assertEqual((promo.used, promo.note), (1, "Updated note"))
