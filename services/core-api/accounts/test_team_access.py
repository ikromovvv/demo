from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.db import close_old_connections, connection, connections
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from .friends import lock_user_pair
from .models import Team, TeamInvite, TeamMembership, User
from .teams import MAX_TEAMS_PER_USER

TEAMS = "/api/v1/auth/teams"
INVITES = f"{TEAMS}/invites"
R = TeamMembership.Role


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def create_team(owner, name):
    team = Team.objects.create(created_by=owner, name=name)
    TeamMembership.objects.create(team=team, user=owner, role=R.OWNER)
    return team


class TeamInviteAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", email="owner@example.test")
        self.member = User.objects.create_user("recipient", email="recipient@example.test")
        self.team = create_team(self.owner, "Private team")
        self.invite = TeamInvite.objects.create(team=self.team, user=self.member, invited_by=self.owner, role=R.COACH)
        self.client = client_for(self.member)

    def respond(self, accept):
        return self.client.post(INVITES, {"id": self.invite.pk, "accept": accept}, format="json")

    def assert_stale(self):
        listing = self.client.get(INVITES)
        self.assertEqual(listing.json(), {"results": []})
        self.assertEqual(listing["Cache-Control"], "private, no-store")
        self.assertEqual(self.respond(accept=True).status_code, 404)
        self.assertFalse(TeamMembership.objects.filter(team=self.team, user=self.member).exists())
        self.assertTrue(TeamInvite.objects.filter(pk=self.invite.pk).exists())

    def test_valid_invite_retains_coach_role_and_is_private(self):
        listing = self.client.get(INVITES)
        self.assertEqual(listing.json(), {"results": [{
            "id": self.invite.pk, "team": self.team.name, "role": R.COACH, "from": self.owner.username,
        }]})
        self.assertEqual(listing["Cache-Control"], "private, no-store")
        accepted = self.respond(accept=True)
        self.assertEqual(accepted.json(), {"accepted": True})
        self.assertEqual(accepted["Cache-Control"], "private, no-store")
        self.assertEqual(TeamMembership.objects.get(team=self.team, user=self.member).role, R.COACH)
        self.assertFalse(TeamInvite.objects.filter(pk=self.invite.pk).exists())

    def test_demoted_inviter_cannot_grant_membership_but_decline_works(self):
        TeamMembership.objects.filter(team=self.team, user=self.owner).update(role=R.MEMBER)
        self.assert_stale()
        self.assertEqual(self.respond(accept=False).json(), {"accepted": False})
        self.assertFalse(TeamInvite.objects.filter(pk=self.invite.pk).exists())

    def test_ownership_of_another_team_does_not_authorize_acceptance(self):
        create_team(self.owner, "Another team")
        TeamMembership.objects.filter(team=self.team, user=self.owner).delete()
        self.assert_stale()

    def test_inactive_inviter_is_hidden_and_denied(self):
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        self.assert_stale()

    def test_owner_role_is_hidden_and_denied(self):
        TeamInvite.objects.filter(pk=self.invite.pk).update(role=R.OWNER)
        self.assert_stale()

    def test_creation_revalidates_inviter_after_obtaining_user_locks(self):
        target = User.objects.create_user("another-recipient", email="another-recipient@example.test")

        def remove_owner_role(inviter, recipient):
            lock_user_pair(inviter, recipient)
            TeamMembership.objects.filter(team=self.team, user_id=inviter).update(role=R.MEMBER)

        with patch("accounts.teams.lock_user_pair", side_effect=remove_owner_role):
            response = client_for(self.owner).post(
                f"{TEAMS}/{self.team.pk}/invite", {"username": target.username}, format="json",
            )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(TeamInvite.objects.filter(team=self.team, user=target).exists())

    def test_teams_list_counts_members_with_constant_queries(self):
        self.client = client_for(self.owner)
        TeamMembership.objects.create(team=self.team, user=self.member, role=R.MEMBER)
        with CaptureQueriesContext(connection) as one:
            response = self.client.get(TEAMS)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.json()["results"][0]["members"], 2)

        for index in range(MAX_TEAMS_PER_USER - 1):
            create_team(self.owner, f"Team {index}")
        with CaptureQueriesContext(connection) as many:
            response = self.client.get(TEAMS)
        self.assertEqual(len(one), len(many))
        self.assertEqual({row["id"]: row["members"] for row in response.json()["results"]}[self.team.pk], 2)
        self.assertEqual(len(response.json()["results"]), MAX_TEAMS_PER_USER)


@skipUnless(connection.vendor == "postgresql", "Concurrent seat allocation requires PostgreSQL row locks.")
class TeamLimitConcurrencyTests(TransactionTestCase):
    def test_create_and_accept_cannot_both_take_final_slot(self):
        player = User.objects.create_user("player", email="player@example.test")
        inviter = User.objects.create_user("inviter", email="inviter@example.test")
        target = create_team(inviter, "Inviting team")
        invite = TeamInvite.objects.create(team=target, user=player, invited_by=inviter, role=R.MEMBER)
        for index in range(MAX_TEAMS_PER_USER - 1):
            create_team(player, f"Team {index}")
        ready = Barrier(2, timeout=10)

        def request(path, payload):
            close_old_connections()
            try:
                client = client_for(User.objects.get(pk=player.pk))
                ready.wait()
                return client.post(path, payload, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            creating = executor.submit(request, TEAMS, {"name": "Final team"})
            accepting = executor.submit(request, INVITES, {"id": invite.pk, "accept": True})
            statuses = [creating.result(timeout=15), accepting.result(timeout=15)]

        self.assertIn(statuses, ([201, 400], [400, 200]))
        self.assertEqual(player.team_memberships.count(), MAX_TEAMS_PER_USER)
        self.assertEqual(TeamInvite.objects.filter(pk=invite.pk).exists(), statuses[1] == 400)
