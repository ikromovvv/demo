from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from accounts.models import User
from .provider_sync import import_latest_faceit, schedule_faceit

MATCH = "1-1ecb4896-7411-4f71-a0cd-728cee8ad184"


class ScheduledFaceitTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("scheduled", email="scheduled@example.test", faceit_id="fixture-faceit")
        self.addCleanup(cache.delete, f"faceit-background:{self.owner.pk}")

    @override_settings(FACEIT_BACKGROUND_USER_IDS=(), FACEIT_AUTO_IMPORT_ENABLED=True,
                       FACEIT_API_KEY="fixture", FACEIT_DOWNLOADS_TOKEN="fixture-downloads")
    @patch("matches.provider_sync.history")
    def test_skips_unenrolled_accounts(self, history):
        self.assertEqual(import_latest_faceit(self.owner.pk), "disabled")
        history.assert_not_called()

    @override_settings(FACEIT_AUTO_IMPORT_ENABLED=True, FACEIT_API_KEY="fixture",
                       FACEIT_DOWNLOADS_TOKEN="fixture-downloads")
    @patch("matches.provider_sync.import_latest_faceit.delay")
    def test_schedule_enqueues_distinct_accounts(self, dispatch):
        with override_settings(FACEIT_BACKGROUND_USER_IDS=(self.owner.pk, self.owner.pk)):
            schedule_faceit()
        dispatch.assert_called_once_with(self.owner.pk)

    @override_settings(FACEIT_AUTO_IMPORT_ENABLED=True, FACEIT_API_KEY="fixture",
                       FACEIT_DOWNLOADS_TOKEN="fixture-downloads")
    @patch("matches.faceit_history._import")
    @patch("matches.faceit_history._demo_url", return_value="https://fixture.faceit-cdn.net/example")
    @patch("matches.faceit_history.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    @patch("matches.provider_sync.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    def test_approved_account_reuses_import_guards_and_cooldown(self, read, guard_read, sign, ingest):
        with override_settings(FACEIT_BACKGROUND_USER_IDS=(self.owner.pk,)):
            self.assertEqual(import_latest_faceit(self.owner.pk), "importing")
            self.assertEqual(import_latest_faceit(self.owner.pk), "recently_checked")
        sign.assert_called_once_with(self.owner.faceit_id, MATCH)
        self.assertEqual(ingest.call_args.args[:3], (self.owner.pk, self.owner.faceit_id, MATCH))
