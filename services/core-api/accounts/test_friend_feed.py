from django.test import TestCase
from django.utils import timezone

from matches.models import DemoUpload
from matches.test_crosscheck import STEAM, make_match

from .models import Friendship, User, UserBlock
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
