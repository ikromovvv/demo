import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from .models import SteamHistoryAccess
from .steam_access import _cipher

URL = "/api/v1/steam/access"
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
        self.assertEqual(self.submit().json(), {"configured": True, "verified": True})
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
        self.assertEqual(status.json(), {"configured": True, "verified": True})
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
