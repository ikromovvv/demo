from django.test import TestCase
from rest_framework.test import APIClient

from matches.models import Match
from matches.test_analytics import STEAM, make_match

from .friends import are_friends, can_view
from .models import Friendship, Notification, User

V = User.Visibility


def client(u=None):
    c = APIClient()
    if u:
        c.force_authenticate(u)
    return c


class FriendTests(TestCase):
    def setUp(self):
        mk = lambda n: User.objects.create_user(n, email=f"{n}@example.com", password="x" * 12)
        self.a, self.b, self.c = mk("amy"), mk("ben"), mk("cat")
        self.ca, self.cb, self.cc = client(self.a), client(self.b), client(self.c)

    def befriend(self):
        self.ca.post("/api/v1/auth/friends/request", {"username": "ben"}, format="json")
        fid = Friendship.objects.get().id
        self.cb.post(f"/api/v1/auth/friends/requests/{fid}", {"accept": True}, format="json")

    def test_request_notifies_and_only_the_addressee_can_answer(self):
        r = self.ca.post("/api/v1/auth/friends/request", {"username": "BEN"}, format="json")
        self.assertEqual((r.status_code, r.json()["status"]), (201, "sent"))
        self.assertTrue(Notification.objects.filter(user=self.b, kind="friend_request").exists())
        fid = r.json()["id"]
        self.assertEqual(self.cc.post(f"/api/v1/auth/friends/requests/{fid}", {"accept": True}, format="json").status_code, 404)
        self.assertEqual(self.ca.post(f"/api/v1/auth/friends/requests/{fid}", {"accept": True}, format="json").status_code, 404)  # the sender cannot accept
        self.assertEqual(self.cb.get("/api/v1/auth/friends").json()["incoming"][0]["username"], "amy")
        self.assertEqual(self.ca.get("/api/v1/auth/friends").json()["outgoing"][0]["username"], "ben")
        self.assertFalse(are_friends(self.a, self.b))  # pending is not friendship
        self.assertEqual(self.cb.post(f"/api/v1/auth/friends/requests/{fid}", {"accept": True}, format="json").json(), {"accepted": True})
        self.assertTrue(are_friends(self.a, self.b) and are_friends(self.b, self.a))
        self.assertEqual([f["username"] for f in self.ca.get("/api/v1/auth/friends").json()["friends"]], ["ben"])

    def test_crossed_requests_become_friendship_and_duplicates_are_refused(self):
        self.ca.post("/api/v1/auth/friends/request", {"username": "ben"}, format="json")
        self.assertEqual(self.ca.post("/api/v1/auth/friends/request", {"username": "ben"}, format="json").status_code, 400)  # already sent
        r = self.cb.post("/api/v1/auth/friends/request", {"username": "amy"}, format="json")
        self.assertEqual(r.json()["status"], "friends")
        self.assertEqual(Friendship.objects.count(), 1)
        self.assertEqual(self.ca.post("/api/v1/auth/friends/request", {"username": "ben"}, format="json").status_code, 400)  # already friends

    def test_bad_requests(self):
        self.assertEqual(self.ca.post("/api/v1/auth/friends/request", {"username": "amy"}, format="json").status_code, 400)
        self.assertEqual(self.ca.post("/api/v1/auth/friends/request", {"username": "nobody"}, format="json").status_code, 400)
        self.assertEqual(client().get("/api/v1/auth/friends").status_code, 401)

    def test_decline_cancel_and_unfriend(self):
        self.ca.post("/api/v1/auth/friends/request", {"username": "ben"}, format="json")
        self.assertEqual(self.ca.delete(f"/api/v1/auth/friends/{self.b.id}").status_code, 204)  # cancel my pending request
        self.assertEqual(Friendship.objects.count(), 0)
        self.cb.post("/api/v1/auth/friends/request", {"username": "amy"}, format="json")
        fid = Friendship.objects.get().id
        self.assertEqual(self.ca.post(f"/api/v1/auth/friends/requests/{fid}", {"accept": False}, format="json").json(), {"accepted": False})
        self.assertEqual(Friendship.objects.count(), 0)
        self.befriend()
        self.assertEqual(self.cb.delete(f"/api/v1/auth/friends/{self.a.id}").status_code, 204)  # either side can unfriend
        self.assertFalse(are_friends(self.a, self.b))
        self.assertEqual(self.cb.delete(f"/api/v1/auth/friends/{self.a.id}").status_code, 404)

    def test_stranger_cannot_cancel_someone_elses_request_or_unfriend(self):
        self.befriend()
        self.assertEqual(self.cc.delete(f"/api/v1/auth/friends/{self.a.id}").status_code, 404)
        self.assertTrue(are_friends(self.a, self.b))

    def test_can_view_matrix(self):
        for level, owner, stranger, friend, expected in [
            (V.PUBLIC, True, True, True, True), (V.FRIENDS, True, False, True, True), (V.PRIVATE, True, False, False, True)]:
            self.assertEqual(can_view(level, self.a, self.a), owner, level)
            self.assertEqual(can_view(level, self.a, self.c), stranger, level)
            self.befriend() if not are_friends(self.a, self.b) else None
            self.assertEqual(can_view(level, self.a, self.b), friend, level)
        self.assertFalse(can_view(V.FRIENDS, self.a, None))
        self.assertTrue(can_view(V.PUBLIC, self.a, None))


class VisibilityApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("own", email="o@example.com", password="x" * 12, steam_id=STEAM,
                                              profile_visibility=V.FRIENDS, stats_visibility=V.FRIENDS, match_visibility=V.PRIVATE)
        self.friend = User.objects.create_user("fri", email="f@example.com", password="x" * 12)
        self.stranger = User.objects.create_user("str", email="s@example.com", password="x" * 12)
        Friendship.objects.create(requester=self.friend, addressee=self.owner, accepted=True)
        make_match(self.owner, "1-v.dem", (13, 5, 1))

    def test_friends_level_profile(self):
        self.assertEqual(client().get("/api/v1/players/own").status_code, 404)  # anonymous
        self.assertEqual(client(self.stranger).get("/api/v1/players/own").status_code, 404)
        r = client(self.friend).get("/api/v1/players/own")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["sections"], {"stats": True, "matches": False, "highlights": False})  # per-section levels still apply
        self.assertIn("stats", body)
        self.assertNotIn("matches", body)
        self.assertEqual(client(self.owner).get("/api/v1/players/own").status_code, 200)  # the owner may preview their own page

    def test_private_profile_is_owner_only(self):
        User.objects.filter(pk=self.owner.pk).update(profile_visibility=V.PRIVATE)
        self.assertEqual(client(self.friend).get("/api/v1/players/own").status_code, 404)
        self.assertEqual(client(self.owner).get("/api/v1/players/own").status_code, 200)

    def test_leaderboard_lists_friends_level_users_only_to_their_friends(self):
        names = lambda u: [e["user"] for e in client(u).get("/api/v1/leaderboard").json()["results"]]  # noqa: E731
        make_match(self.owner, "1-w.dem", (13, 5, 1))
        make_match(self.owner, "1-x.dem", (13, 5, 1))
        Match.objects.update(verification="verified")  # the leaderboard ranks only verified matches
        self.assertNotIn("own", names(self.stranger))
        self.assertIn("own", names(self.friend))
