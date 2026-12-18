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


@override_settings(STEAM_WEB_API_KEY=STEAM_KEY, FACEIT_API_KEY=FACEIT_KEY)
class SteamFriendFaceitTests(APITestCase):
    url = "/api/v1/auth/friends/providers/steam/faceit"

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("compare-owner", email="owner@example.test", steam_id=STEAM_SELF, faceit_id=FACEIT_SELF)
        self.client.force_authenticate(self.user)
        self.lookups = self.enterContext(patch("accounts.provider_friends._get_json"))
        self.player = self.enterContext(patch("matches.faceit_compare._player", return_value=(FACEIT_SELF, "Owner", 1000, 4)))
        self.summary = self.enterContext(patch("matches.faceit_compare._summary", side_effect=lambda player: {"name": player[1]}))
        self.listed = (200, {"friendslist": {"friends": [{"steamid": STEAM_ONE, "relationship": "friend"}]}})
        self.visible = (200, {"response": {"players": [{"steamid": STEAM_ONE, "personaname": "Steam name"}]}})
        self.faceit_record = {"player_id": FACEIT_ONE, "nickname": "VerifiedNickname",
                              "games": {"cs2": {"game_player_id": STEAM_ONE, "faceit_elo": 1500, "skill_level": 6}}}

    def resolve(self):
        return self.client.post(self.url, {"steam_id": STEAM_ONE}, format="json")

    def test_exact_provider_match_returns_shared_aggregates_by_verified_uuid(self):
        self.lookups.side_effect = [self.listed, self.visible, (200, self.faceit_record)]
        with self.assertLogs("demolens.access", level="INFO") as access:
            response = self.resolve()
        self.assertTrue(any(self.url in message for message in access.output))
        self.assertTrue(all(STEAM_ONE not in message and STEAM_SELF not in message for message in access.output))
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.json(), {"state": "ready", "left": {"name": "Owner"}, "right": {"name": "VerifiedNickname"}})
        self.assertEqual(self.lookups.call_args.args, (
            "open.faceit.com", f"/data/v4/players?game=cs2&game_player_id={STEAM_ONE}", {"Authorization": f"Bearer {FACEIT_KEY}"},
        ))
        self.player.assert_called_once_with(fid=FACEIT_SELF)
        self.assertEqual(self.summary.call_args.args, ((FACEIT_ONE, "VerifiedNickname", 1500, 6),))

    def test_missing_verified_identity_never_uses_steam_persona_or_nickname_lookup(self):
        for status, record in (
            (404, {}),
            (200, {**self.faceit_record, "games": {"cs2": {"game_player_id": STEAM_BLOCKED}}}),
            (200, {**self.faceit_record, "games": {"csgo": {"game_player_id": STEAM_ONE}}}),
            (200, {**self.faceit_record, "player_id": "invalid-id"}),
            (200, {**self.faceit_record, "nickname": "../unsafe"}),
        ):
            with self.subTest(status=status, record=record):
                self.lookups.side_effect = [self.listed, self.visible, (status, record)]
                self.assertEqual(self.resolve().json(), {"state": "absent"})
        self.player.assert_not_called()
        self.summary.assert_not_called()

    def test_a_private_list_or_nonfriend_or_missing_public_summary_stops_before_faceit(self):
        self.lookups.side_effect = [(401, {})]
        self.assertEqual(self.resolve().json(), {"state": "private"})
        self.assertEqual(self.lookups.call_count, 1)
        self.lookups.reset_mock(side_effect=True)
        self.lookups.side_effect = [(200, {"friendslist": {"friends": []}})]
        self.assertEqual(self.resolve().json(), {"state": "absent"})
        self.assertEqual(self.lookups.call_count, 1)
        self.lookups.reset_mock(side_effect=True)
        self.lookups.side_effect = [self.listed, (200, {"response": {"players": []}})]
        self.assertEqual(self.resolve().json(), {"state": "absent"})
        self.assertEqual(self.lookups.call_count, 2)
        self.player.assert_not_called()

    def test_matches_a_blocked_faceit_id_even_without_a_local_steam_link(self):
        blocked = User.objects.create_user("blocked-faceit", email="blocked@example.test", faceit_id=FACEIT_ONE)
        UserBlock.objects.create(blocker=blocked, blocked=self.user)
        self.lookups.side_effect = [self.listed, self.visible, (200, self.faceit_record)]
        self.assertEqual(self.resolve().json(), {"state": "absent"})
        self.player.assert_not_called()
        self.summary.assert_not_called()

    def test_relink_while_resolving_discards_old_friends(self):
        def respond(host, path, headers):
            if host == "open.faceit.com":
                User.objects.filter(pk=self.user.pk).update(steam_id=STEAM_BLOCKED)
                return 200, self.faceit_record
            return self.listed if "GetFriendList" in path else self.visible

        self.lookups.side_effect = respond
        self.assertEqual(self.resolve().json(), {"state": "unlinked"})
        self.player.assert_not_called()
