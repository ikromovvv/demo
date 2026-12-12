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
