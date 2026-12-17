from unittest import skipUnless

from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import LoginSession, MobilePushSubscription, User
from .session_auth import _hash

PATH = "/api/v1/auth/push/mobile"
FIRST_TOKEN = "ExponentPushToken[abc123_DEm-o]"
SECOND_TOKEN = "ExpoPushToken[xyz789]"


@override_settings(MOBILE_PUSH_ENABLED=True, REDIS_URL="redis://unused.example:6379/0", CELERY_TASK_ALWAYS_EAGER=False)
class MobilePushRegistrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("subscriber", email="subscriber@example.test")
        cls.other_user = User.objects.create_user("another", email="another@example.test")

    def sign_in(self, user, raw):
        session = LoginSession.objects.create(user=user, key_hash=_hash(raw), last_seen=timezone.now())
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {raw}")
        return session, client

    def setUp(self):
        self.session, self.client = self.sign_in(self.user, "session-one")

    def register(self, client=None, token=FIRST_TOKEN):
        return (client or self.client).post(PATH, {"token": token}, format="json")

    def test_registration_is_idempotent_and_rotation_replaces_row(self):
        initial = self.client.get(PATH)
        self.assertEqual(initial.json(), {"enabled": True, "subscribed": False})
        self.assertEqual(initial["Cache-Control"], "private, no-store")
        self.assertEqual(self.register().json(), {"enabled": True, "subscribed": True})
        original = MobilePushSubscription.objects.get(session=self.session)
        self.assertEqual(self.register().status_code, 200)
        self.assertEqual(MobilePushSubscription.objects.get(session=self.session).pk, original.pk)
        self.assertEqual(self.register(token=SECOND_TOKEN).status_code, 200)
        replacement = MobilePushSubscription.objects.get(session=self.session)
        self.assertEqual(replacement.token, SECOND_TOKEN)
        self.assertNotEqual(replacement.pk, original.pk)

    def test_opted_in_installation_moves_between_accounts(self):
        self.register()
        other_session, other = self.sign_in(self.other_user, "session-two")
        other_row = self.register(other, SECOND_TOKEN)
        self.assertEqual(other_row.status_code, 200)
        self.assertEqual(self.register(other).status_code, 200)
        self.assertFalse(self.client.get(PATH).json()["subscribed"])
        self.assertTrue(other.get(PATH).json()["subscribed"])
        self.assertEqual(MobilePushSubscription.objects.get().session_id, other_session.pk)
        self.assertFalse(self.client.delete(PATH).json()["subscribed"])
        self.assertTrue(other.get(PATH).json()["subscribed"])

    def test_only_current_session_is_removed_on_logout_or_remote_revocation(self):
        other_session, other = self.sign_in(self.user, "session-two")
        self.assertEqual(self.register().status_code, 200)
        self.assertEqual(self.register(other, SECOND_TOKEN).status_code, 200)
        path = f"/api/v1/auth/sessions/{other_session.pk}"
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertFalse(MobilePushSubscription.objects.filter(session=other_session).exists())
        self.assertTrue(self.client.get(PATH).json()["subscribed"])
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 204)
        self.assertFalse(MobilePushSubscription.objects.exists())
        self.assertEqual(self.client.post(PATH, {"token": FIRST_TOKEN}, format="json").status_code, 401)

    def test_bulk_revocation_counts_sign_ins_and_preserves_current_subscription(self):
        other_session, other = self.sign_in(self.user, "session-two")
        self.register()
        self.register(other, SECOND_TOKEN)
        revoked = self.client.post("/api/v1/auth/sessions/revoke-others")
        self.assertEqual(revoked.json(), {"ended": 1})
        self.assertFalse(LoginSession.objects.filter(pk=other_session.pk).exists())
        self.assertEqual(MobilePushSubscription.objects.get().session_id, self.session.pk)

    @skipUnless(connection.vendor == "postgresql", "PostgreSQL session foreign key")
    def test_database_delete_cascades_without_django_collecting_subscriptions(self):
        self.register()
        table = connection.ops.quote_name(LoginSession._meta.db_table)
        with connection.cursor() as cursor:
            cursor.execute(f"DELETE FROM {table} WHERE id = %s", [self.session.pk])
        self.assertFalse(MobilePushSubscription.objects.exists())

    def test_device_limit_allows_rotation_and_rebinding_inside_account(self):
        self.register()
        for number in range(1, 5):
            _, client = self.sign_in(self.user, f"session-{number}")
            self.assertEqual(self.register(client, f"ExpoPushToken[device{number}]").status_code, 200)
        _, sixth = self.sign_in(self.user, "sixth")
        rejected = self.register(sixth, SECOND_TOKEN)
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.json()["code"], "device_limit")
        self.assertEqual(self.register(token=SECOND_TOKEN).status_code, 200)
        self.assertEqual(self.register(sixth, SECOND_TOKEN).status_code, 200)
        self.assertEqual(MobilePushSubscription.objects.count(), 5)
        self.assertFalse(self.client.get(PATH).json()["subscribed"])

    def test_disable_flag_rejects_registration_but_allows_unsubscribe(self):
        self.register()
        with override_settings(MOBILE_PUSH_ENABLED=False):
            self.assertEqual(self.client.get(PATH).json(), {"enabled": False, "subscribed": True})
            forbidden = self.register(token=SECOND_TOKEN)
            self.assertEqual(forbidden.status_code, 400)
            self.assertEqual(forbidden.json()["code"], "push_off")
            for _ in range(2):
                self.assertEqual(self.client.delete(PATH).json(), {"enabled": False, "subscribed": False})
        self.assertFalse(MobilePushSubscription.objects.exists())

    def test_missing_broker_or_eager_execution_disables_new_subscriptions(self):
        self.register()
        for config in ({"REDIS_URL": ""}, {"CELERY_TASK_ALWAYS_EAGER": True}):
            with self.subTest(config=config), override_settings(**config):
                self.assertEqual(self.client.get(PATH).json(), {"enabled": False, "subscribed": True})
                self.assertEqual(self.register(token=SECOND_TOKEN).json()["code"], "push_off")
        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            self.assertEqual(self.client.delete(PATH).json(), {"enabled": False, "subscribed": False})

    def test_rejects_unauthenticated_and_legacy_shared_tokens(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get(PATH).status_code, 401)
        legacy = APIClient()
        legacy.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=self.user).key}")
        self.assertEqual(legacy.get(PATH).status_code, 403)
        self.assertEqual(self.register(legacy).status_code, 403)
        self.assertEqual(legacy.delete(PATH).status_code, 403)
        self.assertFalse(MobilePushSubscription.objects.exists())

    def test_payloads_are_strict_and_errors_leave_token_private(self):
        invalid = "https://unused.example/fake"
        for body in (
            [], {}, {"token": invalid}, {"token": FIRST_TOKEN + "\n"}, {"token": ["secret"]},
            {"token": "ExpoPushToken[" + "a" * 200 + "]"}, {"token": FIRST_TOKEN, "user_id": self.other_user.pk},
        ):
            with self.subTest(body_type=type(body)):
                result = self.client.post(PATH, body, format="json")
                self.assertEqual(result.status_code, 400)
                self.assertNotIn(invalid, result.content.decode())
                self.assertNotIn(FIRST_TOKEN, result.content.decode())
        self.assertFalse(MobilePushSubscription.objects.exists())
