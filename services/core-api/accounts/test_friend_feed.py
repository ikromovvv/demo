from django.test import TestCase
from django.utils import timezone

from matches.models import Clip, DemoUpload
from matches.test_crosscheck import STEAM, make_match

from .models import Friendship, Notification, User, UserBlock
from .test_friends import client


class FriendFeedTests(TestCase):
    path = "/api/v1/auth/friends/feed"

    def setUp(self):
        self.me = User.objects.create_user("viewer", email="viewer@example.test")
        self.friend = User.objects.create_user("player", email="player@example.test", steam_id=STEAM,
                                               profile_visibility="friends", match_visibility="public")
        self.edge = Friendship.objects.create(requester=self.friend, addressee=self.me, accepted=True)
        self.api = client(self.me)
        self.match = self.add_game("first.dem")

    def add_game(self, filename):
        game = make_match(self.friend, filename, (8, 6, 4))
        game.played_at = timezone.now()
        game.save(update_fields=["played_at"])
        return game

    def test_only_map_and_known_play_time_for_participating_friends(self):
        self.assertIn(client().get(self.path).status_code, [401, 403])
        make_match(self.friend, "no-time.dem", (0, 1, 2))
        self.add_game("spectator.dem").players.update(steamid="other")
        self.add_game("unshared.dem").demo.uploads.all().delete()
        with self.assertNumQueries(1):
            response = self.api.get(self.path)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.json(), {"results": [{
            "id": self.match.demo.uploads.get().pk, "username": "player", "name": "player",
            "map_name": "de_mirage", "played_at": self.match.played_at.isoformat().replace("+00:00", "Z")
        }], "next_before": None})

    def test_each_permission_is_rechecked(self):
        for field, value in (("profile_visibility", "private"), ("match_visibility", "private"),
                             ("is_active", False), ("steam_id", None)):
            with self.subTest(field=field):
                User.objects.filter(pk=self.friend.pk).update(**{field: value})
                self.assertEqual(self.api.get(self.path).json()["results"], [])
                self.friend.save(update_fields=[field])
        for a, b in ((self.friend, self.me), (self.me, self.friend)):
            block = UserBlock.objects.create(blocker=a, blocked=b)
            self.assertEqual(self.api.get(self.path).json()["results"], [])
            block.delete()
        self.edge.accepted = False
        self.edge.save()
        self.assertEqual(self.api.get(self.path).json()["results"], [])

    def test_pending_accepted_private_and_blocked_visibility_across_surfaces(self):
        profile = "/api/v1/players/PLAYER"
        contacts = "/api/v1/auth/friends"
        self.friend.faceit_nickname = "LinkedIdentity"
        self.friend.stats_visibility = "friends"
        self.friend.save()
        self.me.faceit_nickname = "UnsharedViewer"
        self.me.save(update_fields=["faceit_nickname"])
        self.edge.delete()
        self.assertEqual(self.api.post(contacts + "/request", {"username": "PLAYER"}, format="json").status_code, 201)
        pending = self.api.get(contacts)
        self.assertEqual(pending.json()["outgoing"][0]["name"], self.friend.username)
        self.assertIn("no-store", pending["Cache-Control"])
        self.assertEqual(Notification.objects.get(user=self.friend, kind="friend_request").data["who"], "viewer")
        for viewer in (client(), self.api):
            denied = viewer.get(profile)
            self.assertEqual(denied.status_code, 404)
            self.assertEqual(denied.json(), viewer.get("/api/v1/players/missing").json())
            self.assertIn("no-store", denied["Cache-Control"])
        self.assertEqual(self.api.get(self.path).json()["results"], [])
        owner = client(self.friend)
        self.assertEqual(owner.get(contacts).json()["incoming"][0]["name"], "viewer")
        pk = pending.json()["outgoing"][0]["id"]
        self.assertEqual(owner.post(f"{contacts}/requests/{pk}", {"accept": True}, format="json").status_code, 200)
        self.assertEqual(self.api.get(profile).json()["stats"]["matches"], 1)
        self.assertEqual(self.api.get(contacts).json()["friends"][0]["name"], "LinkedIdentity")
        self.assertEqual(self.api.get(self.path).json()["results"][0]["name"], "LinkedIdentity")
        User.objects.filter(pk=self.friend.pk).update(profile_visibility="private")
        self.assertEqual(owner.get(profile).status_code, 200)
        self.assertEqual(self.api.get(profile).status_code, 404)
        self.assertEqual(self.api.get(contacts).json()["friends"][0]["name"], self.friend.username)
        self.assertEqual(self.api.get(self.path).json()["results"], [])
        User.objects.filter(pk=self.friend.pk).update(profile_visibility="public")
        UserBlock.objects.create(blocker=self.friend, blocked=self.me)
        self.assertEqual(self.api.get(profile).status_code, 404)
        self.assertEqual(self.api.get(contacts).json()["friends"], [])
        self.assertEqual(self.api.get(self.path).json()["results"], [])

    def test_public_matches_respect_private_stats_and_never_publish_a_private_render(self):
        profile = "/api/v1/players/player"
        User.objects.filter(pk=self.friend.pk).update(profile_visibility="public", highlight_visibility="public")
        Clip.objects.create(match=self.match, requested_by=self.friend, steamid=STEAM, status="ready", kind="moment",
                            round_number=1, start_tick=100, end_tick=200, file="clips/private.mp4")
        for viewer in (client(), self.api):
            response = viewer.get(profile)
            body = response.json()
            self.assertEqual(body["matches"][0]["map"], "de_mirage")
            self.assertNotIn("stats", body)
            for key in ("kills", "deaths", "assists", "rating"):
                self.assertIsNone(body["matches"][0][key])
            self.assertFalse(body.get("highlights"))
            self.assertNotIn(b"private.mp4", response.content)
            self.assertIn("no-store", response["Cache-Control"])
        own = client(self.friend).get(profile).json()
        self.assertEqual(own["matches"][0]["kills"], 8)
        self.assertTrue(own["highlights"][0]["clip_url"])
        User.objects.filter(pk=self.friend.pk).update(stats_visibility="friends")
        self.assertEqual(self.api.get(profile).json()["matches"][0]["kills"], 8)
        self.assertIsNone(client().get(profile).json()["matches"][0]["kills"])

    def test_inactive_account_is_hidden_even_with_an_accepted_friendship(self):
        User.objects.filter(pk=self.friend.pk).update(profile_visibility="public", is_active=False)
        for viewer in (client(), self.api):
            self.assertEqual(viewer.get("/api/v1/players/player").status_code, 404)
        self.assertEqual(self.api.get("/api/v1/auth/friends").json()["friends"], [])
        self.assertEqual(self.api.get(self.path).json()["results"], [])
        self.assertEqual(self.api.post("/api/v1/auth/friends/request", {"username": "player"},
                                      format="json").json(), {"username": "No such user."})

    def test_ambiguous_search_neither_opens_nor_contacts_the_wrong_profile(self):
        User.objects.create_user("Player", profile_visibility="public")
        self.assertEqual(self.api.get("/api/v1/players/Player").json()["username"], "Player")
        self.assertEqual(self.api.get("/api/v1/players/PLAYER").status_code, 404)
        request = self.api.post("/api/v1/auth/friends/request", {"username": "PLAYER"}, format="json")
        self.assertEqual(request.status_code, 400)
        self.assertEqual(request.json(), {"username": "No such user."})
        self.assertEqual(Friendship.objects.count(), 1)

    def test_pagination_is_bounded_and_revocation_applies_to_existing_cursors(self):
        for i in range(20):
            self.add_game(f"game-{i}.dem")
        with self.assertNumQueries(1):
            page = self.api.get(self.path).json()
        self.assertEqual(len(page["results"]), 20)
        cursor = page["next_before"]
        self.assertEqual(cursor, page["results"][-1]["id"])
        next_page = self.api.get(self.path, {"before": cursor}).json()
        self.assertIsNone(next_page["next_before"])
        self.assertEqual([row["id"] for row in next_page["results"]], [DemoUpload.objects.order_by("id").first().pk])
        self.edge.delete()
        self.assertEqual(self.api.get(self.path, {"before": cursor}).json()["results"], [])
        for bad in ("", "-1", "0", "a", str(2**63), "9" * 5000):
            self.assertEqual(self.api.get(self.path, {"before": bad}).status_code, 400)
