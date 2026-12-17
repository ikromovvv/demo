from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from .models import User
from .privacy import build_export
from .serializers import MeSerializer


ME = "/api/v1/auth/me"


class RegionalPreferenceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("regional-user", email="regional@example.test")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_defaults_and_partial_updates(self):
        result = self.client.get(ME).json()
        self.assertEqual(self.preferences(result), ("UTC", True, "", "auto"))

        change = self.client.patch(ME, {"timezone": "Asia/Tashkent", "region": "uz", "hour_cycle": "h23"}, format="json")
        self.assertEqual(change.status_code, 200)
        self.assertEqual(self.preferences(change.json()), ("Asia/Tashkent", False, "UZ", "h23"))

        change = self.client.patch(ME, {"region": "", "hour_cycle": "h12"}, format="json")
        self.assertEqual(self.preferences(change.json()), ("Asia/Tashkent", False, "", "h12"))

        change = self.client.patch(ME, {"timezone_auto": True, "timezone": "Asia/Tashkent"}, format="json")
        self.assertEqual(self.preferences(change.json()), ("UTC", True, "", "h12"))

    def test_invalid_fields_do_not_change_preferences(self):
        for field, value in (
            ("timezone", "Unknown/City"), ("timezone", "/etc/localtime"), ("timezone", "../UTC"),
            ("timezone", "localtime"), ("timezone", "right/UTC"), ("timezone", ""),
            ("region", "ZZ"), ("region", "ß"), ("region", "USA"), ("hour_cycle", "h24"),
            ("timezone_auto", None),
        ):
            with self.subTest(field=field, value=value):
                result = self.client.patch(ME, {field: value}, format="json")
                self.assertEqual(result.status_code, 400)
                self.assertIn(field, result.json())
        self.assertEqual(self.preferences(self.client.get(ME).json()), ("UTC", True, "", "auto"))

    def test_partial_update_does_not_overwrite_other_sessions_changes(self):
        User.objects.filter(pk=self.user.pk).update(hour_cycle="h23", credits=17)
        serializer = MeSerializer(self.user, data={"region": "UZ"}, partial=True)
        self.assertTrue(serializer.is_valid())
        serializer.save()
        self.assertEqual(User.objects.values_list("region", "hour_cycle", "credits").get(pk=self.user.pk), ("UZ", "h23", 17))
        self.assertEqual(tuple(serializer.data[key] for key in ("region", "hour_cycle", "credits")), ("UZ", "h23", 17))

    def test_preferences_are_private_and_are_in_the_owners_export(self):
        self.client.patch(ME, {"timezone": "Europe/Berlin", "region": "DE", "hour_cycle": "h12"}, format="json")
        self.user.refresh_from_db()
        self.assertEqual(self.preferences(build_export(self.user)["profile"]), ("Europe/Berlin", False, "DE", "h12"))
        self.client.force_authenticate(User.objects.create_user("another-regional-user", email="another@example.test"))
        self.assertEqual(self.preferences(self.client.get(ME).json()), ("UTC", True, "", "auto"))
        self.assertEqual(APIClient().get(ME).status_code, 401)

    @staticmethod
    def preferences(profile):
        return tuple(profile[field] for field in ("timezone", "timezone_auto", "region", "hour_cycle"))


class RegionalPreferenceMigrationTests(TransactionTestCase):
    def test_upgrade_preserves_old_timezones_and_supports_previous_binary_inserts(self):
        previous = [("accounts", "0026_mobile_push_session_cascade")]
        current = [("accounts", "0027_regional_preferences")]
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        previous_apps = executor.migrate(previous).apps
        OldUser = previous_apps.get_model("accounts", "User")
        old = OldUser.objects.create(username="existing", timezone="Asia/Tashkent")
        old_utc = OldUser.objects.create(username="existing-utc")

        current_apps = MigrationExecutor(connection).migrate(current).apps
        NewUser = current_apps.get_model("accounts", "User")
        self.assertEqual(NewUser.objects.get(pk=old.pk).timezone, "Asia/Tashkent")
        self.assertFalse(NewUser.objects.get(pk=old.pk).timezone_auto)
        self.assertFalse(NewUser.objects.get(pk=old_utc.pk).timezone_auto)
        rolling = OldUser.objects.create(username="rolling-upgrade")
        new = NewUser.objects.get(pk=rolling.pk)
        self.assertEqual((new.timezone, new.timezone_auto, new.region, new.hour_cycle), ("UTC", True, "", "auto"))
