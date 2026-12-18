import json
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Friendship, User, UserBlock

STEAM_SELF = "76561198001000001"
STEAM_ONE = "76561198001000002"
STEAM_BLOCKED = "76561198001000003"
FACEIT_SELF = "b1a85280-a25f-4683-a30a-427250665d01"
FACEIT_ONE = "b1a85280-a25f-4683-a30a-427250665d02"
FACEIT_MISSING = "b1a85280-a25f-4683-a30a-427250665d03"
STEAM_KEY = "steam-test-header-value"
FACEIT_KEY = "faceit-test-header-value"


@override_settings(STEAM_WEB_API_KEY=STEAM_KEY, FACEIT_API_KEY=FACEIT_KEY)
class ProviderFriendsTests(APITestCase):
    url = "/api/v1/auth/friends/providers/"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("request-owner", email="owner@example.test", steam_id=STEAM_SELF, faceit_id=FACEIT_SELF)
        self.client.force_authenticate(self.user)

    @patch("accounts.provider_friends.http.client.HTTPSConnection")
    def test_steam_uses_linked_id_batch_and_filters_blocks_and_unrequested_profiles(self, connection_type):
        other = User.objects.create_user("blocked-user", email="blocked@example.test", steam_id=STEAM_BLOCKED)
        UserBlock.objects.create(blocker=other, blocked=self.user)
        connection = connection_type.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.side_effect = [json.dumps(value).encode() for value in (
            {"friendslist": {"friends": [{"steamid": sid, "relationship": "friend"} for sid in
                                        (STEAM_ONE, STEAM_ONE, STEAM_BLOCKED, STEAM_SELF)]}},
            {"response": {"players": [
                {"steamid": STEAM_ONE, "personaname": "Provider name", "profileurl": "https://other.invalid/", "realname": "private detail"},
                {"steamid": STEAM_SELF, "personaname": "Unrequested account"},
            ]}},
        )]
        result = self.client.get(self.url + "steam", {"steamid": STEAM_BLOCKED})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result["Cache-Control"], "private, no-store")
        self.assertEqual(result.json()["results"], [{"id": STEAM_ONE, "name": "Provider name", "can_compare": False,
                                                     "profile_url": f"https://steamcommunity.com/profiles/{STEAM_ONE}"}])
        self.assertNotIn(STEAM_KEY, result.content.decode())
        self.assertEqual([call.args[0] for call in connection_type.call_args_list], ["api.steampowered.com"] * 2)
        for call, path in zip(connection.request.call_args_list, (
            f"/ISteamUser/GetFriendList/v1/?steamid={STEAM_SELF}&relationship=friend",
            f"/ISteamUser/GetPlayerSummaries/v2/?steamids={STEAM_ONE}",
        )):
            self.assertEqual(call.args, ("GET", path))
            self.assertEqual(call.kwargs, {"headers": {"x-webapi-key": STEAM_KEY}})

    @patch("accounts.provider_friends._get_json")
    def test_private_empty_unlinked_unconfigured_and_missing_are_distinct(self, get_json):
        get_json.side_effect = [(401, {}), (200, {"friendslist": {"friends": []}}), (404, {}), (302, {})]
        for state in ("private", "ready", "absent", "unavailable"):
            with self.subTest(state=state):
                result = self.client.get(self.url + "steam").json()
                self.assertEqual((result["state"], result["results"]), (state, []))
        with override_settings(STEAM_WEB_API_KEY=""):
            self.assertEqual(self.client.get(self.url + "steam").json()["state"], "not_configured")
        self.user.steam_id = None
        self.user.save(update_fields=["steam_id"])
        self.assertEqual(self.client.get(self.url + "steam").json()["state"], "unlinked")
        self.assertEqual(get_json.call_count, 4)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url + "steam").status_code, 401)
        self.assertEqual(get_json.call_count, 4)

    @patch("accounts.provider_friends._get_json")
    def test_faceit_returns_only_verified_public_details_for_listed_ids(self, get_json):
        entries = {
            FACEIT_SELF: (200, {"player_id": FACEIT_SELF, "friends_ids": [FACEIT_ONE, FACEIT_MISSING, FACEIT_ONE, "../invalid"]}),
            FACEIT_ONE: (200, {"player_id": FACEIT_ONE, "nickname": "KnownFriend", "games": {"cs2": {}}, "email": "hidden"}),
            FACEIT_MISSING: (404, {}),
        }

        def lookup(host, path, headers):
            self.assertEqual(host, "open.faceit.com")
            self.assertEqual(headers, {"Authorization": f"Bearer {FACEIT_KEY}"})
            return entries[path.removeprefix("/data/v4/players/")]

        get_json.side_effect = lookup
        result = self.client.get(self.url + "faceit").json()
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["results"], [{"id": FACEIT_ONE, "name": "KnownFriend", "can_compare": True,
                                             "profile_url": "https://www.faceit.com/en/players/KnownFriend"}])
        self.assertEqual(get_json.call_count, 3)

    @patch("accounts.provider_friends._steam_profiles")
    @patch("accounts.provider_friends._steam_list")
    def test_steam_pages_resolve_at_most_100_and_unlink_discards_results(self, members, profiles):
        ids = [str(76561198002000000 + i) for i in range(102)]
        members.return_value = ("ready", ids)
        profiles.return_value = []
        first = self.client.get(self.url + "steam").json()
        profiles.assert_called_once_with(ids[:100], STEAM_KEY)
        self.assertEqual(first["next_offset"], 100)

        def unlink(*_):
            User.objects.filter(pk=self.user.pk).update(steam_id=None)
            return [{"id": ids[100], "name": "Older account"}]

        profiles.side_effect = unlink
        result = self.client.get(self.url + "steam", {"offset": first["next_offset"]}).json()
        self.assertEqual((result["state"], result["results"]), ("unlinked", []))

    @patch("accounts.provider_friends._steam_profiles")
    @patch("accounts.provider_friends._steam_list")
    def test_steam_comparison_uses_exact_linked_id_and_all_local_visibility_settings(self, members, profiles):
        members.return_value = ("ready", [STEAM_ONE])
        profiles.return_value = [{"id": STEAM_ONE, "name": "similar-name", "can_compare": False}]
        User.objects.create_user("similar-name", email="different@example.test", show_steam_id=True,
                                 profile_visibility="public", stats_visibility="public")
        peer = User.objects.create_user("canonical-peer", email="peer@example.test", steam_id=STEAM_ONE,
                                        profile_visibility="public", stats_visibility="public")

        def result():
            return self.client.get(self.url + "steam").json()["results"][0]

        self.assertNotIn("compare_username", result())
        peer.show_steam_id = True
        peer.save(update_fields=["show_steam_id"])
        self.assertEqual(result()["compare_username"], peer.username)
        peer.profile_visibility = "private"
        peer.save(update_fields=["profile_visibility"])
        self.assertNotIn("compare_username", result())
        peer.profile_visibility = peer.stats_visibility = "friends"
        peer.save(update_fields=["profile_visibility", "stats_visibility"])
        self.assertNotIn("compare_username", result())
        Friendship.objects.create(requester=peer, addressee=self.user, accepted=True)
        self.assertEqual(result()["compare_username"], peer.username)
        peer.stats_visibility = "private"
        peer.save(update_fields=["stats_visibility"])
        self.assertNotIn("compare_username", result())
