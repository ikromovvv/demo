from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from matches.models import Match
from matches.test_analytics import make_match

from .friends import blocked_ids, can_view, is_blocked, lock_user_pair
from .models import Friendship, Notification, TeamInvite, TeamMembership, User, UserBlock

FRIENDS = "/api/v1/auth/friends"
BLOCKS = f"{FRIENDS}/blocks"
TEAMS = "/api/v1/auth/teams"


def player(username, **fields):
    return User.objects.create_user(username, email=f"{username}@example.test", **fields)


def client(user):
    request = APIClient()
    request.force_authenticate(user)
    return request


class BlocksTests(TestCase):
    def setUp(self):
        visibility = {"profile_visibility": User.Visibility.PUBLIC, "stats_visibility": User.Visibility.PUBLIC}
        self.ana = player("ana", **visibility)
        self.bo = player("bo", faceit_nickname="B0", **visibility)
        self.cy = player("cy")
        self.a, self.b, self.c = map(client, (self.ana, self.bo, self.cy))

    def block(self):
        return self.a.post(BLOCKS, {"username": "BO"}, format="json")

    def test_directional_block_list_and_mutual_visibility(self):
        self.assertEqual(APIClient().get(BLOCKS).status_code, 401)
        self.assertEqual(self.a.post(BLOCKS, {"username": "ana"}, format="json").status_code, 400)
        self.assertEqual(self.a.post(BLOCKS, {"username": "missing"}, format="json").status_code, 400)
        friendship = Friendship.objects.create(requester=self.ana, addressee=self.bo, accepted=True)
        self.assertEqual(self.a.get("/api/v1/players/bo").status_code, 200)
        response = self.block()
        row = {"id": self.bo.pk, "username": "bo", "name": "bo"}
        self.assertEqual((response.status_code, response.json()), (201, row))
        self.assertEqual(self.block().status_code, 200)
        self.assertEqual(self.a.get(BLOCKS).json(), {"results": [row]})
        self.assertEqual(self.b.get(BLOCKS).json(), {"results": []})
        self.assertEqual(self.b.delete(f"{BLOCKS}/{self.ana.pk}").status_code, 404)
        self.assertFalse(Friendship.objects.filter(pk=friendship.pk).exists())
        self.assertEqual(blocked_ids(self.ana), {self.bo.pk})
        self.assertEqual(blocked_ids(self.bo), {self.ana.pk})
        self.assertTrue(is_blocked(self.ana, self.bo))
        self.assertTrue(is_blocked(self.bo, self.ana))
        self.assertFalse(can_view(User.Visibility.PUBLIC, self.ana, self.bo))
        self.assertEqual(self.b.get("/api/v1/players/ana").status_code, 404)
        self.assertEqual(self.a.get("/api/v1/players/bo").status_code, 404)
        self.assertEqual(self.a.get("/api/v1/players/ana").status_code, 200)
        self.assertEqual(self.c.get("/api/v1/players/ana").status_code, 200)
        self.assertEqual(APIClient().get("/api/v1/players/ana").status_code, 200)

        self.assertEqual(self.b.post(BLOCKS, {"username": "ana"}, format="json").status_code, 201)
        self.assertEqual(self.a.delete(f"{BLOCKS}/{self.bo.pk}").status_code, 204)
        self.assertTrue(is_blocked(self.ana, self.bo))
        self.assertEqual(self.b.delete(f"{BLOCKS}/{self.ana.pk}").status_code, 204)
        self.assertFalse(is_blocked(self.ana, self.bo))
        self.assertEqual(self.a.get("/api/v1/players/bo").status_code, 200)
        self.assertFalse(Friendship.objects.exists())

    def test_block_targets_use_exact_username_or_known_user_id(self):
        spelling = player("Bo")
        self.assertEqual(self.block().status_code, 400)
        self.assertEqual(self.a.post(BLOCKS, {"username": "Bo"}, format="json").json()["id"], spelling.pk)
        self.assertEqual(self.a.post(BLOCKS, {"username": "bo", "user_id": self.bo.pk}, format="json").status_code, 400)

        unknown = self.a.post(BLOCKS, {"user_id": self.cy.pk}, format="json")
        missing = self.a.post(BLOCKS, {"user_id": self.cy.pk + 1000}, format="json")
        self.assertEqual((unknown.status_code, unknown.json()), (missing.status_code, missing.json()))
        Friendship.objects.create(requester=self.bo, addressee=self.ana)
        self.assertEqual(self.a.get(FRIENDS).json()["incoming"][0]["user_id"], self.bo.pk)
        self.assertEqual(self.b.get(FRIENDS).json()["outgoing"][0]["user_id"], self.ana.pk)
        response = self.a.post(BLOCKS, {"user_id": self.bo.pk}, format="json")
        self.assertEqual((response.status_code, response.json()["id"]), (201, self.bo.pk))
        self.assertEqual(self.a.post(BLOCKS, {"user_id": self.bo.pk}, format="json").status_code, 200)

    def test_block_response_and_list_do_not_reveal_private_faceit_identity(self):
        self.bo.profile_visibility = User.Visibility.PRIVATE
        self.bo.save(update_fields=["profile_visibility"])
        self.assertEqual(self.b.post(BLOCKS, {"username": "ana"}, format="json").status_code, 201)
        response = self.block()
        expected = {"id": self.bo.pk, "username": "bo", "name": "bo"}
        self.assertEqual(response.json(), expected)
        self.assertEqual(self.a.get(BLOCKS).json()["results"], [expected])

    def test_friend_requests_and_answers_fail_during_either_block_direction(self):
        removed = self.b.post(f"{FRIENDS}/request", {"username": "ana"}, format="json").json()["id"]
        self.assertEqual(self.block().status_code, 201)
        self.assertFalse(Friendship.objects.filter(pk=removed).exists())
        self.assertEqual(self.a.post(f"{FRIENDS}/requests/{removed}", {"accept": True}, format="json").status_code, 404)
        for sender, target in ((self.a, self.bo), (self.b, self.ana)):
            blocked = sender.post(f"{FRIENDS}/request", {"username": target.username}, format="json")
            missing = sender.post(f"{FRIENDS}/request", {"username": "missing"}, format="json")
            self.assertEqual((blocked.status_code, blocked.json()), (missing.status_code, missing.json()))
        stale = Friendship.objects.create(requester=self.bo, addressee=self.ana)
        self.assertEqual(self.a.get(FRIENDS).json()["incoming"], [])
        self.assertEqual(self.b.get(FRIENDS).json()["outgoing"], [])
        self.assertEqual(self.a.post(f"{FRIENDS}/requests/{stale.pk}", {"accept": True}, format="json").status_code, 404)
        stale.refresh_from_db()
        self.assertFalse(stale.accepted)

    def test_direct_team_invitations_cancel_both_ways_and_memberships_remain(self):
        ateam = self.a.post(TEAMS, {"name": "Ana Team"}, format="json").json()["id"]
        bteam = self.b.post(TEAMS, {"name": "Bo Team"}, format="json").json()["id"]
        a_invite = self.a.post(f"{TEAMS}/{ateam}/invite", {"username": "bo"}, format="json").json()["id"]
        b_invite = self.b.post(f"{TEAMS}/{bteam}/invite", {"username": "ana"}, format="json").json()["id"]
        unrelated = self.b.post(f"{TEAMS}/{bteam}/invite", {"username": "cy"}, format="json").json()["id"]
        self.assertEqual(self.block().status_code, 201)
        self.assertFalse(TeamInvite.objects.filter(pk__in=[a_invite, b_invite]).exists())
        self.assertTrue(TeamInvite.objects.filter(pk=unrelated).exists())
        self.assertEqual(TeamMembership.objects.filter(team_id__in=[ateam, bteam]).count(), 2)
        for sender, team_id, target in ((self.a, ateam, self.bo), (self.b, bteam, self.ana)):
            response = sender.post(f"{TEAMS}/{team_id}/invite", {"username": target.username}, format="json")
            self.assertEqual((response.status_code, response.json()), (400, {"username": "No such user."}))
        stale = TeamInvite.objects.create(team_id=ateam, user=self.bo, invited_by=self.ana)
        self.assertEqual(self.b.get(f"{TEAMS}/invites").json()["results"], [])
        self.assertEqual(self.a.get(f"{TEAMS}/{ateam}").json()["invites"], [])
        self.assertEqual(self.b.post(f"{TEAMS}/invites", {"id": stale.pk, "accept": True}, format="json").status_code, 404)
        self.assertFalse(TeamMembership.objects.filter(team_id=ateam, user=self.bo).exists())

    def test_block_removes_pending_notifications_before_deferred_delivery(self):
        team = self.a.post(TEAMS, {"name": "Ana Team"}, format="json").json()["id"]
        with patch("accounts.notifications._deliver") as deliver:
            with self.captureOnCommitCallbacks(execute=True):
                self.b.post(f"{FRIENDS}/request", {"username": "ana"}, format="json")
                self.a.post(f"{TEAMS}/{team}/invite", {"username": "bo"}, format="json")
                self.a.post(f"{TEAMS}/{team}/invite", {"username": "cy"}, format="json")
                self.assertEqual(Notification.objects.count(), 3)
                deliver.assert_not_called()
                self.assertEqual(self.block().status_code, 201)
            deliver.assert_called_once()
            self.assertEqual(deliver.call_args.args[0].pk, self.cy.pk)
        self.assertEqual(list(Notification.objects.values_list("user_id", flat=True)), [self.cy.pk])

    def test_leaderboard_excludes_both_block_directions(self):
        for user in (self.ana, self.bo):
            for index in range(3):
                match = make_match(user, f"1-{user.username}-{index}.dem", (13, 7, 2))
                Match.objects.filter(pk=match.pk).update(verification="verified")

        def listed(request):
            return {row["user"] for row in request.get("/api/v1/leaderboard").json()["results"]}

        self.assertEqual(listed(self.a), {"ana", "B0"})
        self.assertEqual(listed(self.b), {"ana", "B0"})
        self.assertEqual(self.block().status_code, 201)
        self.assertEqual(listed(self.a), {"ana"})
        self.assertEqual(listed(self.b), {"B0"})
        self.assertEqual(listed(self.c), {"ana", "B0"})

    def test_blocked_teammates_keep_membership_without_analytics_access(self):
        team = self.a.post(TEAMS, {"name": "Shared Team"}, format="json").json()["id"]
        invite = self.a.post(f"{TEAMS}/{team}/invite", {"username": "bo", "role": "coach"}, format="json").json()["id"]
        self.assertEqual(self.b.post(f"{TEAMS}/invites", {"id": invite, "accept": True}, format="json").status_code, 200)
        for request, user in ((self.a, self.ana), (self.b, self.bo)):
            response = request.patch(f"{TEAMS}/{team}/members/{user.pk}", {"share_stats": True}, format="json")
            self.assertEqual(response.json(), {"share_stats": True})
        make_match(self.ana, "1-ana-shared.dem", (13, 7, 2))
        make_match(self.bo, "1-bo-shared.dem", (8, 7, 2))
        path = f"{TEAMS}/{team}/analytics"

        def member(data, user):
            return next(row for row in data["members"] if row["user_id"] == user.pk)

        self.assertEqual(member(self.a.get(path).json(), self.bo)["career"]["matches"], 1)
        self.assertEqual(self.b.get(path).json()["team"]["matches"], 1)
        self.assertEqual(self.block().status_code, 201)
        self.assertEqual(TeamMembership.objects.filter(team_id=team).count(), 2)
        self.assertEqual(len(self.b.get(f"{TEAMS}/{team}").json()["roster"]), 2)
        for request, hidden in ((self.a, self.bo), (self.b, self.ana)):
            row = member(request.get(path).json(), hidden)
            self.assertFalse(row["shared"])
            self.assertFalse({"career", "last5", "previous5"} & row.keys())
        self.assertIsNone(self.b.get(path).json()["team"])

    def test_profile_and_leaderboard_do_not_fetch_unused_match_json(self):
        make_match(self.ana, "1-ana-profile.dem", (13, 7, 2))
        for path in ("/api/v1/players/ana", "/api/v1/leaderboard"):
            with CaptureQueriesContext(connections["default"]) as queries:
                self.assertEqual(self.b.get(path).status_code, 200)
            sql = " ".join(query["sql"] for query in queries)
            self.assertIn('"matches_playermatchstat"', sql)
            self.assertNotIn('"matches_match"."kills"', sql)
            self.assertNotIn('"matches_match"."teams"', sql)
            self.assertNotIn('"matches_matchpositions"', sql)

        User.objects.filter(pk=self.ana.pk).update(stats_visibility=User.Visibility.PRIVATE, match_visibility=User.Visibility.PRIVATE)
        with CaptureQueriesContext(connections["default"]) as queries:
            response = self.b.get("/api/v1/players/ana")
        self.assertEqual(response.status_code, 200)
        self.assertFalse({"stats", "matches"} & response.json().keys())
        self.assertFalse(any('"matches_playermatchstat"' in query["sql"] for query in queries))


class ConcurrentBlocksTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_block_and_crossed_friend_request_leave_no_pending_relationship(self):
        owner, target = player("owner"), player("target")
        start = Barrier(2)

        def simultaneous_lock(first, second):
            start.wait(timeout=5)
            lock_user_pair(first, second)

        def request(url, actor, username):
            try:
                return client(actor).post(url, {"username": username}, format="json").status_code
            finally:
                connections.close_all()

        with patch("accounts.friends.lock_user_pair", side_effect=simultaneous_lock), ThreadPoolExecutor(max_workers=2) as pool:
            block = pool.submit(request, BLOCKS, owner, target.username)
            friend = pool.submit(request, f"{FRIENDS}/request", target, owner.username)
            self.assertEqual(block.result(timeout=10), 201)
            self.assertIn(friend.result(timeout=10), (201, 400))
        self.assertTrue(UserBlock.objects.filter(blocker=owner, blocked=target).exists())
        self.assertFalse(Friendship.objects.exists())
