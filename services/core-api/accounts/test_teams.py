from rest_framework.test import APIClient
from django.test import TestCase

from .models import Notification, Team, TeamMembership, User


def client(u):
    c = APIClient()
    c.force_authenticate(u)
    return c


class TeamTests(TestCase):
    def setUp(self):
        mk = lambda n: User.objects.create_user(n, email=f"{n}@example.com", password="x" * 12)
        self.owner, self.player, self.coach, self.stranger = map(mk, ["own", "ply", "cch", "str"])
        self.o, self.p, self.c, self.s = map(client, [self.owner, self.player, self.coach, self.stranger])
        self.tid = self.o.post("/api/v1/auth/teams", {"name": "Alpha", "tag": "ALP"}, format="json").json()["id"]

    def join(self, who, user, role="member"):
        iid = self.o.post(f"/api/v1/auth/teams/{self.tid}/invite", {"username": user.username, "role": role}, format="json").json()["id"]
        return who.post("/api/v1/auth/teams/invites", {"id": iid, "accept": True}, format="json")

    def test_creator_is_owner_and_non_members_see_nothing(self):
        self.assertEqual(self.o.get(f"/api/v1/auth/teams/{self.tid}").json()["my_role"], "owner")
        self.assertEqual(self.s.get(f"/api/v1/auth/teams/{self.tid}").status_code, 404)
        self.assertEqual(self.s.get("/api/v1/auth/teams").json()["results"], [])

    def test_invite_notifies_and_only_the_invitee_can_answer(self):
        iid = self.o.post(f"/api/v1/auth/teams/{self.tid}/invite", {"username": "PLY"}, format="json").json()["id"]
        self.assertTrue(Notification.objects.filter(user=self.player, kind="team_invite").exists())
        self.assertEqual(self.p.get("/api/v1/auth/teams/invites").json()["results"][0]["team"], "Alpha")
        self.assertEqual(self.s.post("/api/v1/auth/teams/invites", {"id": iid, "accept": True}, format="json").status_code, 404)
        self.assertEqual(self.p.post("/api/v1/auth/teams/invites", {"id": iid, "accept": True}, format="json").json(), {"accepted": True})
        self.assertEqual(self.p.get(f"/api/v1/auth/teams/{self.tid}").json()["my_role"], "member")
        self.assertEqual(self.o.post(f"/api/v1/auth/teams/{self.tid}/invite", {"username": "ply"}, format="json").status_code, 400)  # already in

    def test_only_the_owner_manages(self):
        self.join(self.p, self.player)
        self.assertEqual(self.p.post(f"/api/v1/auth/teams/{self.tid}/invite", {"username": "str"}, format="json").status_code, 403)
        self.assertEqual(self.p.patch(f"/api/v1/auth/teams/{self.tid}/members/{self.player.id}", {"role": "coach"}, format="json").status_code, 403)
        self.assertEqual(self.p.delete(f"/api/v1/auth/teams/{self.tid}").status_code, 403)
        self.assertEqual(self.o.patch(f"/api/v1/auth/teams/{self.tid}/members/{self.player.id}", {"role": "coach"}, format="json").status_code, 200)
        self.assertEqual(self.o.patch(f"/api/v1/auth/teams/{self.tid}/members/{self.owner.id}", {"role": "member"}, format="json").status_code, 400)

    def test_leave_remove_and_owner_cannot_leave(self):
        self.join(self.p, self.player)
        self.join(self.c, self.coach, "coach")
        self.assertEqual(self.p.delete(f"/api/v1/auth/teams/{self.tid}/members/{self.coach.id}").status_code, 403)  # not mine to remove
        self.assertEqual(self.p.delete(f"/api/v1/auth/teams/{self.tid}/members/{self.player.id}").status_code, 204)  # leaving
        self.assertEqual(self.o.delete(f"/api/v1/auth/teams/{self.tid}/members/{self.owner.id}").status_code, 400)
        self.assertEqual(self.o.delete(f"/api/v1/auth/teams/{self.tid}/members/{self.coach.id}").status_code, 204)
        self.assertEqual(TeamMembership.objects.filter(team_id=self.tid).count(), 1)

    def test_analytics_are_for_owner_and_coach_and_respect_the_share_switch(self):
        self.join(self.p, self.player)
        self.join(self.c, self.coach, "coach")
        self.assertEqual(self.p.get(f"/api/v1/auth/teams/{self.tid}/analytics").status_code, 403)
        r = self.c.get(f"/api/v1/auth/teams/{self.tid}/analytics").json()
        self.assertEqual(len(r["members"]), 3)
        self.assertTrue(all(m["shared"] for m in r["members"]))
        self.assertEqual(self.o.patch(f"/api/v1/auth/teams/{self.tid}/members/{self.coach.id}", {"share_stats": False}, format="json").status_code, 403)  # only you
        self.p.patch(f"/api/v1/auth/teams/{self.tid}/members/{self.player.id}", {"share_stats": False}, format="json")
        mine = next(m for m in self.c.get(f"/api/v1/auth/teams/{self.tid}/analytics").json()["members"] if m["user_id"] == self.player.id)
        self.assertFalse(mine["shared"])
        self.assertNotIn("career", mine)  # hidden, not just empty

    def test_limits(self):
        for i in range(4):
            self.assertEqual(self.o.post("/api/v1/auth/teams", {"name": f"T{i}x"}, format="json").status_code, 201)
        self.assertEqual(self.o.post("/api/v1/auth/teams", {"name": "Sixth"}, format="json").status_code, 400)
        self.assertEqual(self.s.post("/api/v1/auth/teams", {"name": "x"}, format="json").status_code, 400)  # name too short

    def test_owner_can_disband(self):
        self.assertEqual(self.o.delete(f"/api/v1/auth/teams/{self.tid}").status_code, 204)
        self.assertFalse(Team.objects.exists())

    def test_roster_preserves_per_uploader_stats_with_constant_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from matches.analytics import _agg, _mine
        from matches.models import DemoUpload
        from matches.test_crosscheck import STEAM, make_match

        self.join(self.p, self.player)
        self.join(self.c, self.coach, "coach")
        self.player.steam_id = STEAM
        self.player.save(update_fields=["steam_id"])
        for i in range(12):
            game = make_match(self.player, f"fixture{i}.dem", (12 + i, 10, 3))
            if i % 2:
                game.players.update(user=None)
            # The coach also uploaded this game but was not in the game.
            DemoUpload.objects.create(user=self.coach, demo=game.demo)
        make_match(self.owner, "owner.dem", (5, 15, 0))
        make_match(self.coach, "coach.dem", (12, 8, 4))
        owner_rows = list(_mine(self.owner))
        player_rows = list(_mine(self.player))
        with CaptureQueriesContext(connection) as queries:
            response = self.c.get(f"/api/v1/auth/teams/{self.tid}/analytics")
            data = response.json()
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(len(queries), 4)
        for query in queries:
            self.assertNotIn('"matches_match"."kills"', query["sql"])
        by_id = {m["user_id"]: m for m in data["members"]}
        self.assertEqual(by_id[self.coach.pk]["career"]["matches"], 1)
        self.assertEqual(by_id[self.player.pk]["career"], _agg(player_rows))
        self.assertEqual(by_id[self.player.pk]["last5"], _agg(player_rows[-5:]))
        self.assertEqual(by_id[self.player.pk]["previous5"], _agg(player_rows[-10:-5]))
        self.assertEqual(data["team"], _agg(owner_rows + player_rows))
        self.player.is_active = False
        self.player.save(update_fields=["is_active"])
        data = self.c.get(f"/api/v1/auth/teams/{self.tid}/analytics").json()
        self.assertEqual(data["team"], _agg(owner_rows))
        self.assertNotIn("career", next(m for m in data["members"] if m["user_id"] == self.player.id))
