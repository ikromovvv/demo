from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import connection
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient

from .entitlements import limit
from .models import ApiKey, User, Webhook


KEYS = "/api/v1/auth/api-keys"
HOOKS = "/api/v1/auth/webhooks"
KEY = {"name": "Test key", "scopes": ["stats:read"]}
HOOK = {"url": "https://example.com/hook", "events": ["clip.ready"]}


class DeveloperQuotaFixtures:
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("developer")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)
        self.enterContext(patch("accounts.webhooks.check_url"))

    def seed_keys(self, count, *, revoked=False):
        for i in range(count):
            ApiKey.objects.create(
                user=self.owner, name=f"Existing key {i}", prefix="dl_test",
                key_hash=f"{self.owner.api_keys.count():064x}", scopes=KEY["scopes"],
                revoked_at=timezone.now() if revoked else None,
            )

    def seed_hooks(self, count, *, active=True):
        Webhook.objects.bulk_create([
            Webhook(user=self.owner, **HOOK, secret="fixture", active=active)
            for _ in range(count)
        ])

    def assert_success_and_quota_error(self, responses, message):
        self.assertEqual(sorted(response.status_code for response in responses), [201, 400])
        accepted, rejected = sorted(responses, key=lambda response: response.status_code)
        self.assertIn("secret", accepted.json())
        self.assertEqual(rejected.json(), {"detail": message})


class DeveloperQuotaTests(DeveloperQuotaFixtures, TestCase):
    def test_creation_uses_the_current_plan_even_with_a_stale_request_user(self):
        key_cap = limit(self.owner, "api_keys")
        hook_cap = limit(self.owner, "webhooks")
        self.seed_keys(key_cap)
        self.seed_hooks(hook_cap)
        User.objects.filter(pk=self.owner.pk).update(role=User.Role.PRO)

        key = self.client.post(KEYS, KEY, format="json")
        hook = self.client.post(HOOKS, HOOK, format="json")
        self.assertEqual((key.status_code, hook.status_code), (201, 201))
        self.assertTrue(key.json()["secret"].startswith("dl_"))
        self.assertTrue(hook.json()["secret"].startswith("whsec_"))

        self.owner.refresh_from_db()
        User.objects.filter(pk=self.owner.pk).update(role=User.Role.USER)
        key = self.client.post(KEYS, KEY, format="json")
        hook = self.client.post(HOOKS, HOOK, format="json")
        self.assertEqual((key.status_code, hook.status_code), (400, 400))
        self.assertEqual(key.json(), {"detail": f"Your plan allows {key_cap} active keys. Revoke one first."})
        self.assertEqual(hook.json(), {"detail": f"Your plan allows {hook_cap} webhooks."})
        self.assertEqual(self.owner.api_keys.count(), key_cap + 1)
        self.assertEqual(self.owner.webhooks.count(), hook_cap + 1)

    def test_inactive_owner_cannot_create(self):
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        self.assertEqual(self.client.post(KEYS, KEY, format="json").status_code, 401)
        self.assertEqual(self.client.post(HOOKS, HOOK, format="json").status_code, 401)
        self.assertFalse(self.owner.api_keys.exists())
        self.assertFalse(self.owner.webhooks.exists())

    def test_revoked_keys_free_slots_and_disabled_hooks_still_count(self):
        key_cap = limit(self.owner, "api_keys")
        hook_cap = limit(self.owner, "webhooks")
        self.seed_keys(key_cap - 1)
        self.seed_keys(1, revoked=True)
        self.seed_hooks(hook_cap, active=False)
        self.assertEqual(self.client.post(KEYS, KEY, format="json").status_code, 201)
        self.assertEqual(self.client.post(KEYS, KEY, format="json").status_code, 400)
        self.assertEqual(self.client.post(HOOKS, HOOK, format="json").status_code, 400)
        self.assertEqual(self.owner.api_keys.filter(revoked_at__isnull=True).count(), key_cap)
        self.assertEqual(self.owner.webhooks.filter(active=False).count(), hook_cap)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentDeveloperQuotaTests(DeveloperQuotaFixtures, TransactionTestCase):
    def create_at_once(self, url, body, table):
        ready = Barrier(2, timeout=10)

        def request():
            client = APIClient()
            client.force_authenticate(self.owner)
            locked = False

            def synchronize(execute, sql, params, many, context):
                nonlocal locked
                if 'FROM "accounts_user"' in sql and "FOR UPDATE" in sql:
                    ready.wait()
                    locked = True
                result = execute(sql, params, many, context)
                if not locked and f'FROM "{table}"' in sql and "COUNT(" in sql:
                    # Without the owner lock, both requests read the last slot
                    # before either request inserts a row.
                    ready.wait()
                return result

            try:
                with connection.execute_wrapper(synchronize):
                    return client.post(url, body, format="json")
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            requests = [executor.submit(request) for _ in range(2)]
            return [future.result(timeout=20) for future in requests]

    def test_one_request_gets_the_last_active_key_slot(self):
        cap = limit(self.owner, "api_keys")
        self.seed_keys(cap - 1)
        self.seed_keys(1, revoked=True)
        responses = self.create_at_once(KEYS, KEY, "accounts_apikey")
        self.assert_success_and_quota_error(responses, f"Your plan allows {cap} active keys. Revoke one first.")
        self.assertEqual(self.owner.api_keys.filter(revoked_at__isnull=True).count(), cap)

    def test_one_request_gets_the_last_webhook_slot(self):
        cap = limit(self.owner, "webhooks")
        self.seed_hooks(cap - 1, active=False)
        responses = self.create_at_once(HOOKS, HOOK, "accounts_webhook")
        self.assert_success_and_quota_error(responses, f"Your plan allows {cap} webhooks.")
        self.assertEqual(self.owner.webhooks.count(), cap)
