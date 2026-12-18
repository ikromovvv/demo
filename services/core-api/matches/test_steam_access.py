import json
from datetime import timedelta
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from .models import SteamHistoryAccess
from .steam_access import MAX_STEPS, _cipher, discover_steam_history

URL = "/api/v1/steam/access"
SYNC = URL + "/sync"
KEY = "a" * 32
DATA = {"permission": "test-code-000", "known": "CSGO" + "-abcDE" * 5}


@override_settings(STEAM_WEB_API_KEY=KEY)
class SteamAccessTests(TestCase):
    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id()}}))
        self.user = User.objects.create_user("player", email="player@example.test", steam_id="76561199000000001")
        self.other = User.objects.create_user("viewer", email="viewer@example.test", steam_id="76561199000000002")
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        self.connection = self.enterContext(patch("matches.steam_access.http.client.HTTPSConnection"))
        self.reply = self.connection.return_value.getresponse.return_value
        self.reply.status = 202
        self.reply.read.return_value = b'{"result":{"nextcode":"n/a"}}'

    def submit(self, data=DATA):
        response = self.api.post(URL, data, format="json")
        for secret in (KEY, *DATA.values()):
            self.assertNotIn(secret.encode(), response.content)
        return response

    def test_probe_once_seals_original_cursor_and_status_is_private(self):
        self.assertEqual(self.api.get(URL).json(), {"configured": True, "verified": False})
        self.connection.assert_not_called()
        self.reply.status = 200
        next_code = "CSGO" + "-xx345" * 5
        self.reply.read.return_value = json.dumps({"result": {"nextcode": next_code}}).encode()
        self.assertTrue(self.submit().json()["verified"])
        self.connection.assert_called_once_with("api.steampowered.com", timeout=10)
        method, url = self.connection.return_value.request.call_args.args
        self.assertEqual((method, urlsplit(url).path), ("GET", "/ICSGOPlayers_730/GetNextMatchSharingCode/v1/"))
        self.assertEqual(parse_qs(urlsplit(url).query), {
            "steamid": [self.user.steam_id], "key": [KEY], "knowncode": [DATA["known"]],
            "steamidkey": [DATA["permission"]],
        })
        grant = SteamHistoryAccess.objects.get()
        for secret in (KEY, *DATA.values(), next_code):
            self.assertNotIn(secret, grant.sealed)
        self.assertEqual(json.loads(_cipher(self.user.pk, self.user.steam_id).decrypt(grant.sealed.encode())), DATA)
        status = self.api.get(URL)
        self.assertEqual(status.json(), {"configured": True, "verified": True, "detected": 0,
                                         "last_checked_at": None, "discovery_status": "never"})
        self.assertIn("no-store", status["Cache-Control"])
        self.connection.return_value.request.assert_called_once()

    def test_binding_and_owner_only_idempotent_revocation(self):
        self.assertTrue(self.submit().json()["verified"])
        grant = SteamHistoryAccess.objects.get()
        self.api.force_authenticate(self.other)
        self.assertFalse(self.api.get(URL).json()["verified"])
        SteamHistoryAccess.objects.create(user=self.other, steam_id=self.other.steam_id, sealed=grant.sealed)
        self.assertFalse(self.api.get(URL).json()["verified"])
        for _ in range(2):
            self.assertEqual(self.api.delete(URL).json(), {"configured": True, "verified": False})
        self.api.force_authenticate(self.user)
        self.assertTrue(self.api.get(URL).json()["verified"])
        User.objects.filter(pk=self.user.pk).update(steam_id="76561199000000003")
        self.assertFalse(self.api.get(URL).json()["verified"])
        self.assertFalse(self.api.delete(URL).json()["verified"])
        self.assertFalse(SteamHistoryAccess.objects.exists())
        self.connection.return_value.request.assert_called_once()

    def test_bad_inputs_and_missing_configuration_do_not_contact_valve(self):
        for bad in ([], {}, {**DATA, "steam_id": self.other.steam_id}, {**DATA, "permission": 10},
                    {**DATA, "permission": "too short"}, {**DATA, "known": "invalid"}):
            self.assertEqual(self.submit(bad).status_code, 400)
        with override_settings(STEAM_WEB_API_KEY=""):
            self.assertEqual(self.api.get(URL).json(), {"configured": False, "verified": False})
            self.assertEqual(self.submit().status_code, 503)
        self.user.steam_id = None
        self.assertEqual(self.submit().status_code, 400)
        self.api.force_authenticate(None)
        for result in (self.api.get(URL), self.submit(), self.api.delete(URL)):
            self.assertIn(result.status_code, (401, 403))
        self.connection.assert_not_called()
        self.assertFalse(SteamHistoryAccess.objects.exists())

    def test_rejection_or_malformed_reply_never_replaces_working_grant(self):
        self.assertTrue(self.submit().json()["verified"])
        sealed = SteamHistoryAccess.objects.get().sealed
        for status, body, expected in (
            (403, b"", 400), (412, b"", 400), (429, b"", 429), (302, b"", 503),
            (200, b"x" * 4097, 503), (200, b"{}", 503), (202, b'{"result":{"nextcode":"bad"}}', 503),
        ):
            self.reply.status = status
            self.reply.read.return_value = body
            self.assertEqual(self.submit().status_code, expected)
        self.connection.return_value.request.side_effect = TimeoutError(DATA["permission"])
        self.assertEqual(self.submit().status_code, 503)
        self.assertEqual(SteamHistoryAccess.objects.get().sealed, sealed)

    def test_revocation_or_steam_change_during_probe_prevents_stale_write(self):
        self.assertTrue(self.submit().json()["verified"])
        self.connection.return_value.request.side_effect = lambda *_: self.api.delete(URL)
        self.assertEqual(self.submit().status_code, 409)
        self.connection.return_value.request.side_effect = lambda *_: User.objects.filter(pk=self.user.pk).update(steam_id=None)
        self.assertEqual(self.submit().status_code, 409)
        self.assertFalse(SteamHistoryAccess.objects.exists())

    def test_unlink_preserves_last_login_and_deletes_grant_only_after_success(self):
        self.assertTrue(self.submit().json()["verified"])
        unlink = "/api/v1/auth/steam/unlink"
        self.assertEqual(self.api.post(unlink).status_code, 400)
        self.assertTrue(SteamHistoryAccess.objects.exists())
        User.objects.filter(pk=self.user.pk).update(faceit_id="test-account")
        self.assertEqual(self.api.post(unlink).status_code, 200)
        self.assertFalse(SteamHistoryAccess.objects.exists())
        self.connection.return_value.request.assert_called_once()

    def sequence(self, *entries):
        responses = []
        for http_status, code in entries:
            reply = Mock(status=http_status)
            reply.read.return_value = json.dumps({"result": {"nextcode": code}}).encode()
            responses.append(reply)
        self.connection.return_value.getresponse.side_effect = responses

    def requested_cursor(self, index=-1):
        args = self.connection.return_value.request.call_args_list[index].args
        return parse_qs(urlsplit(args[1]).query)["knowncode"][0]

    def test_discovery_persists_cursor_in_private_grant_and_resumes_without_recounting(self):
        self.assertTrue(self.submit().json()["verified"])
        first, second = "CSGO" + "-ab123" * 5, "CSGO" + "-cd456" * 5
        self.sequence((200, first), (200, second), (202, "n/a"))
        result = self.api.post(SYNC)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["detected"], 2)
        self.assertEqual(result.json()["discovery_status"], "up_to_date")
        self.assertTrue(result.json()["last_checked_at"])
        self.assertIn("no-store", result["Cache-Control"])
        for secret in (KEY, *DATA.values(), first, second):
            self.assertNotIn(secret.encode(), result.content)
        self.assertEqual(self.requested_cursor(-3), DATA["known"])
        self.assertEqual(self.requested_cursor(-2), first)
        self.assertEqual(self.requested_cursor(), second)
        self.assertNotIn(second, SteamHistoryAccess.objects.get().sealed)
        self.sequence((200, second))
        result = self.api.post(SYNC).json()
        self.assertEqual(result["detected"], 2)
        self.assertEqual(result["discovery_status"], "up_to_date")
        self.assertEqual(self.requested_cursor(), second)
        self.sequence((202, "n/a"))
        self.assertEqual(self.submit().json()["detected"], 2)

    def test_batch_limits_and_provider_failures_preserve_saved_progress(self):
        self.assertTrue(self.submit().json()["verified"])
        codes = ["CSGO" + ("-ab12" + str(index)) * 5 for index in range(MAX_STEPS)]
        self.sequence(*[(200, code) for code in codes])
        result = self.api.post(SYNC).json()
        self.assertEqual(result["detected"], MAX_STEPS)
        self.assertEqual(result["discovery_status"], "batch_limit")
        self.assertEqual(self.connection.return_value.request.call_count, MAX_STEPS + 1)
        self.sequence((429, None))
        throttled = self.api.post(SYNC)
        self.assertEqual(throttled.status_code, 429)
        self.assertEqual(throttled.json()["discovery_status"], "rate_limited")
        self.assertEqual(self.requested_cursor(), codes[-1])
        latest = "CSGO" + "-zz998" * 5
        self.sequence((200, latest), (200, codes[-1]))
        cycled = self.api.post(SYNC)
        self.assertEqual(cycled.status_code, 503)
        self.assertEqual(cycled.json()["detected"], MAX_STEPS + 1)
        self.sequence((202, latest))
        self.assertEqual(self.api.post(SYNC).status_code, 503)
        self.assertEqual(self.requested_cursor(), latest)

    def test_discovery_requires_owner_grant_and_drops_work_after_revocation(self):
        self.assertEqual(self.api.post(SYNC).status_code, 404)
        self.connection.assert_not_called()
        self.assertTrue(self.submit().json()["verified"])
        self.api.force_authenticate(self.other)
        self.assertEqual(self.api.post(SYNC).status_code, 404)
        self.connection.assert_called_once()
        self.api.force_authenticate(self.user)
        self.connection.return_value.request.side_effect = lambda *_: self.api.delete(URL)
        self.assertEqual(self.api.post(SYNC).status_code, 409)
        self.assertFalse(SteamHistoryAccess.objects.exists())

    def test_scheduled_discovery_requires_flag_and_pauses_denied_grants_until_regrant(self):
        self.assertTrue(self.submit().json()["verified"])
        discover_steam_history()
        self.connection.assert_called_once()
        with override_settings(STEAM_HISTORY_AUTO_DISCOVERY_ENABLED=True):
            self.sequence((403, None))
            discover_steam_history()
            self.assertEqual(self.api.get(URL).json()["discovery_status"], "denied")
            SteamHistoryAccess.objects.update(last_checked_at=timezone.now() - timedelta(hours=1))
            discover_steam_history()
            self.assertEqual(self.connection.call_count, 2)
            self.sequence((202, "n/a"), (202, "n/a"))
            self.assertTrue(self.submit().json()["verified"])
            discover_steam_history()
            self.assertEqual(self.api.get(URL).json()["discovery_status"], "up_to_date")
            self.assertEqual(self.connection.call_count, 4)
