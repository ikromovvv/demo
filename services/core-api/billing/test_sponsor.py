from datetime import timedelta
import json

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User

from .models import PromoCode, Subscription

BILLING = "/api/v1/billing"
SPONSOR = {"name": "Example Arena", "messages": {"en": "Play your next match.", "uz": "Keyingi matchingizni o‘ynang."}}


@override_settings(BILLING_SPONSOR_ENABLED=True, BILLING_SPONSOR_JSON=json.dumps(SPONSOR))
class SponsorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("sponsor-free", email="free@example.test")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_free_account_gets_localized_plain_text_with_private_no_store(self):
        response = self.client.get(BILLING)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sponsor"], SPONSOR)
        self.assertIsNone(response.json()["provider"])
        self.assertIn("private", response.headers["Cache-Control"])
        self.assertIn("no-store", response.headers["Cache-Control"])

    @override_settings(BILLING_SPONSOR_ENABLED=False)
    def test_disabled_hides_sponsor_even_with_valid_copy(self):
        response = self.client.get(BILLING)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sponsor", response.json())

    def test_malformed_config_does_not_affect_billing(self):
        for raw in (
            "{", "{}", "[]" * 5000,
            '{"name":"Example","name":"Duplicate","messages":{"en":"Hello there"}}',
            json.dumps(SPONSOR | {"tracker": "tracking"}),
            json.dumps(SPONSOR | {"name": 5}),
            json.dumps(SPONSOR | {"name": "x" * 65}),
            json.dumps(SPONSOR | {"messages": {"en": "x " * 141}}),
            json.dumps(SPONSOR | {"messages": {"ja": "Example message"}}),
            json.dumps(SPONSOR | {"messages": {"en": "https://example.test"}}),
            json.dumps(SPONSOR | {"messages": {"en": "example.test"}}),
            json.dumps(SPONSOR | {"messages": {"en": "<script>Hi</script>"}}),
            json.dumps(SPONSOR | {"messages": {"en": "secret: fixturevalue"}}),
            json.dumps(SPONSOR | {"messages": {"en": "sk-examplefakevalue"}}),
            json.dumps(SPONSOR | {"messages": {"en": "Example\u202e"}}),
        ):
            with self.subTest(raw=raw[:80]), override_settings(BILLING_SPONSOR_JSON=raw):
                response = self.client.get(BILLING)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("sponsor", response.json())

    def test_sponsor_hidden_for_anonymous_inactive_staff_admin_and_pro(self):
        response = APIClient().get(BILLING)
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("sponsor", response.json())
        for values in (
            {"is_active": False}, {"is_staff": True}, {"is_superuser": True},
            {"role": User.Role.ADMIN}, {"role": User.Role.PRO},
        ):
            with self.subTest(values=values):
                defaults = dict(role=User.Role.USER, is_active=True, is_staff=False, is_superuser=False)
                User.objects.filter(pk=self.user.pk).update(**(defaults | values))
                self.user.refresh_from_db()
                self.assertNotIn("sponsor", self.client.get(BILLING).json())

    def test_active_subscription_hides_sponsor_even_if_role_is_free(self):
        Subscription.objects.create(user=self.user, period_end=timezone.now() + timedelta(days=1))
        response = self.client.get(BILLING)
        self.assertEqual(response.json()["plan"], "free")
        self.assertNotIn("sponsor", response.json())

    def test_promo_immediately_omits_sponsor_and_keeps_it_hidden(self):
        PromoCode.objects.create(code="SPONSOR-PRO", days=2)
        self.assertIn("sponsor", self.client.get(BILLING).json())
        response = self.client.post(f"{BILLING}/promo", {"code": "SPONSOR-PRO"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["plan"], "pro")
        self.assertNotIn("sponsor", response.json())
        self.user.refresh_from_db()
        for action in ("cancel", "resume"):
            response = self.client.post(f"{BILLING}/{action}")
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("sponsor", response.json())
        self.assertNotIn("sponsor", self.client.get(BILLING).json())
