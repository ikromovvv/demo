from unittest.mock import patch
from urllib.error import HTTPError

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.models import User
from .faceit_history import _state_key
from .models import Demo, DemoUpload
from .provider_sync import RETRY_DELAYS, import_latest_faceit, schedule_faceit

MATCH = "1-1ecb4896-7411-4f71-a0cd-728cee8ad184"
NEWER = "1-3b9ce6c1-9a04-4634-99a7-e0cf214e9961"


@override_settings(FACEIT_AUTO_IMPORT_ENABLED=True, FACEIT_API_KEY="fixture",
                   FACEIT_DOWNLOADS_TOKEN="fixture-downloads")
class ScheduledFaceitTests(TestCase):
    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id(),
        }}))
        self.owner = User.objects.create_user("scheduled", email="scheduled@example.test", faceit_id="fixture-faceit")

    def next_check(self):
        cache.delete(f"faceit-background:{self.owner.pk}")
        with override_settings(FACEIT_BACKGROUND_USER_IDS=(self.owner.pk,)):
            return import_latest_faceit(self.owner.pk)

    @override_settings(FACEIT_BACKGROUND_USER_IDS=())
    @patch("matches.provider_sync.history")
    def test_skips_unenrolled_accounts(self, history):
        self.assertEqual(import_latest_faceit(self.owner.pk), "disabled")
        history.assert_not_called()

    @patch("matches.provider_sync.import_latest_faceit.delay")
    def test_schedule_enqueues_distinct_accounts(self, dispatch):
        with override_settings(FACEIT_BACKGROUND_USER_IDS=(self.owner.pk, self.owner.pk)):
            schedule_faceit()
        dispatch.assert_called_once_with(self.owner.pk)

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

    @patch("matches.provider_sync.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    @patch("matches.provider_sync.request_faceit_import")
    def test_terminal_result_survives_shared_lease_expiry_but_new_match_can_import(self, request, read):
        def quota(user, match_id, **kwargs):
            cache.set(_state_key(user.pk, match_id), "storage_quota")
            return Response({"state": "importing"}, status=202)

        request.side_effect = quota
        self.assertEqual(self.next_check(), "storage_quota")
        cache.delete(_state_key(self.owner.pk, MATCH))
        self.assertEqual(self.next_check(), "terminal")
        request.assert_called_once()
        read.return_value += [{"finished_at": 123457, "faceit_match_id": NEWER}]
        self.assertEqual(self.next_check(), "storage_quota")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.args[1], NEWER)

    @patch("matches.provider_sync.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    @patch("matches.provider_sync.request_faceit_import", side_effect=ValidationError({"detail": "Unavailable"}))
    @patch("matches.provider_sync.time", return_value=1000)
    def test_transient_failures_back_off_then_exhaust_retries(self, now, request, read):
        for delay in RETRY_DELAYS:
            self.assertEqual(self.next_check(), "400")
            now.return_value += delay - 1
            self.assertEqual(self.next_check(), "backoff")
            now.return_value += 1
        self.assertEqual(self.next_check(), "400")
        self.assertEqual(self.next_check(), "terminal")
        self.assertEqual(request.call_count, len(RETRY_DELAYS) + 1)

    @patch("matches.provider_sync.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    @patch("matches.provider_sync.request_faceit_import")
    @patch("matches.provider_sync.time", return_value=1000)
    def test_rate_limit_waits_one_hour_and_credential_rotation_resets_pause(self, now, request, read):
        request.return_value = Response({"code": "import_rate_limit"}, status=429)
        self.assertEqual(self.next_check(), "import_rate_limit")
        now.return_value += 3599
        self.assertEqual(self.next_check(), "backoff")
        with override_settings(FACEIT_DOWNLOADS_TOKEN="replacement-fixture"):
            self.assertEqual(self.next_check(), "import_rate_limit")
        now.return_value += 1
        request.return_value = Response({"state": "done"}, status=200)
        self.assertEqual(self.next_check(), "done")
        self.assertEqual(request.call_count, 3)

    @patch("matches.provider_sync.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    @patch("matches.provider_sync.request_faceit_import", return_value=Response({"state": "importing"}, status=202))
    def test_missing_inline_lease_without_admitted_upload_is_not_success(self, request, read):
        self.assertEqual(self.next_check(), "failed")
        self.assertEqual(self.next_check(), "backoff")
        request.assert_called_once()

    @patch("matches.provider_sync.history", return_value=[{"finished_at": 123456, "faceit_match_id": MATCH}])
    @patch("matches.provider_sync.request_faceit_import")
    def test_inline_success_requires_persisted_owned_upload(self, request, read):
        def admit(user, match_id, **kwargs):
            demo = Demo.objects.create(original_name=f"{match_id}.dem", size_bytes=1, sha256="f" * 64)
            DemoUpload.objects.create(demo=demo, user=user)
            return Response({"state": "importing"}, status=202)

        request.side_effect = admit
        self.assertEqual(self.next_check(), "done")

    @patch("matches.provider_sync.request_faceit_import")
    @patch("matches.provider_sync.history", side_effect=HTTPError("https://example.invalid", 429, "", None, None))
    @patch("matches.provider_sync.cache.set", wraps=cache.set)
    def test_history_rate_limit_adds_account_cooldown_before_any_import(self, set_cache, read, request):
        self.assertEqual(self.next_check(), "history_rate_limited")
        set_cache.assert_called_once_with(f"faceit-background:{self.owner.pk}", True, timeout=3600)
        request.assert_not_called()
