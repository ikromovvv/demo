from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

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
        response = self.o.get(f"/api/v1/auth/teams/{self.tid}")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.json()["my_role"], "owner")
        self.assertFalse(response.json()["my_share_stats"])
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
        from matches.test_crosscheck import make_match

        self.join(self.p, self.player)
        self.join(self.c, self.coach, "coach")
        path = f"/api/v1/auth/teams/{self.tid}"
        make_match(self.player, "private-fixture.dem", (12, 10, 3))
        self.assertEqual(self.p.get(f"{path}/analytics").status_code, 403)
        analytics = self.c.get(f"{path}/analytics").json()
        self.assertIsNone(analytics["team"])
        self.assertEqual(len(analytics["members"]), 3)
        self.assertTrue(all(not m["shared"] and "career" not in m for m in analytics["members"]))
        for request in (self.p, self.c):
            self.assertFalse(request.get(path).json()["my_share_stats"])
        self.assertEqual(self.o.patch(f"{path}/members/{self.coach.pk}", {"share_stats": True}, format="json").status_code, 403)
        response = self.p.patch(f"{path}/members/{self.player.pk}", {"share_stats": True}, format="json")
        self.assertEqual(response.json(), {"share_stats": True})
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.c.get(f"{path}/analytics").json()["team"]["matches"], 1)
        self.p.patch(f"{path}/members/{self.player.pk}", {"share_stats": False}, format="json")
        analytics = self.c.get(f"{path}/analytics").json()
        self.assertIsNone(analytics["team"])
        self.assertTrue(all("career" not in m for m in analytics["members"]))

    def test_role_changes_preserve_consent_and_rejoining_starts_private(self):
        self.join(self.p, self.player)
        path = f"/api/v1/auth/teams/{self.tid}"
        member_path = f"{path}/members/{self.player.pk}"
        self.assertEqual(self.p.patch(member_path, {"share_stats": True}, format="json").status_code, 200)
        self.assertEqual(self.o.patch(member_path, {"role": "coach"}, format="json").status_code, 200)
        membership = TeamMembership.objects.get(team_id=self.tid, user=self.player)
        self.assertEqual((membership.role, membership.share_stats), ("coach", True))

        self.assertEqual(self.p.delete(member_path).status_code, 204)
        self.assertEqual(self.join(self.p, self.player, "coach").status_code, 200)
        membership = TeamMembership.objects.get(team_id=self.tid, user=self.player)
        self.assertEqual((membership.role, membership.share_stats), ("coach", False))

    def test_limits(self):
        for i in range(4):
            self.assertEqual(self.o.post("/api/v1/auth/teams", {"name": f"T{i}x"}, format="json").status_code, 201)
        self.assertEqual(self.o.post("/api/v1/auth/teams", {"name": "Sixth"}, format="json").status_code, 400)
        self.assertEqual(self.s.post("/api/v1/auth/teams", {"name": "x"}, format="json").status_code, 400)  # name too short

    def test_owner_can_disband(self):
        self.assertEqual(self.o.delete(f"/api/v1/auth/teams/{self.tid}").status_code, 204)
        self.assertFalse(Team.objects.exists())

    def test_roster_preserves_per_uploader_stats_with_constant_queries(self):
        from django.test.utils import CaptureQueriesContext
        from matches.analytics import _agg, _mine
        from matches.models import DemoUpload
        from matches.test_crosscheck import STEAM, make_match

        self.join(self.p, self.player)
        self.join(self.c, self.coach, "coach")
        TeamMembership.objects.filter(team_id=self.tid).update(share_stats=True)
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


class TeamStatsDefaultMigrationTests(TransactionTestCase):
    def test_migration_preserves_existing_sharing_and_new_members_start_private(self):
        previous = [("accounts", "0028_localsummary")]
        current = [("accounts", "0029_teammembership_private_default")]
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        old_apps = executor.migrate(previous).apps
        OldUser = old_apps.get_model("accounts", "User")
        OldTeam = old_apps.get_model("accounts", "Team")
        OldMembership = old_apps.get_model("accounts", "TeamMembership")
        owner = OldUser.objects.create(username="existing-owner", email="owner@example.test")
        member = OldUser.objects.create(username="existing-member", email="member@example.test")
        new_member = OldUser.objects.create(username="new-member", email="new-member@example.test")
        team = OldTeam.objects.create(name="Existing Team", created_by_id=owner.pk)
        sharing = OldMembership.objects.create(team_id=team.pk, user_id=owner.pk, role="owner")
        private = OldMembership.objects.create(team_id=team.pk, user_id=member.pk, share_stats=False)
        self.assertTrue(sharing.share_stats)

        current_apps = MigrationExecutor(connection).migrate(current).apps
        Membership = current_apps.get_model("accounts", "TeamMembership")
        self.assertTrue(Membership.objects.get(pk=sharing.pk).share_stats)
        self.assertFalse(Membership.objects.get(pk=private.pk).share_stats)
        new = Membership.objects.create(team_id=team.pk, user_id=new_member.pk, role="coach")
        self.assertFalse(new.share_stats)

        rolled_back = MigrationExecutor(connection).migrate(previous).apps.get_model("accounts", "TeamMembership")
        self.assertTrue(rolled_back.objects.get(pk=sharing.pk).share_stats)
        self.assertFalse(rolled_back.objects.get(pk=private.pk).share_stats)
        self.assertFalse(rolled_back.objects.get(pk=new.pk).share_stats)
