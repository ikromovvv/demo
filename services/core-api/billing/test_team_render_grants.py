from datetime import timedelta

from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.admin import MembershipInlineForm
from accounts.models import Team, TeamMembership, User

from .models import TeamRenderGrant
from .tests import client


@override_settings(RENDER_QUEUE_AGING_SECONDS=60)
class TeamRenderGrantTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("team-owner", email="owner@example.test")
        self.member = User.objects.create_user("team-member", email="member@example.test", role=User.Role.PRO)
        self.team = Team.objects.create(name="Test team", created_by=self.owner)
        self.seat = TeamMembership.objects.create(team=self.team, user=self.owner, role=TeamMembership.Role.OWNER)
        self.other_seat = TeamMembership.objects.create(team=self.team, user=self.member)

    def grant(self, membership=None, **kwargs):
        membership = membership or self.seat
        return TeamRenderGrant.objects.create(**{
            "membership": membership, "user": membership.user,
            "expires_at": timezone.now() + timedelta(days=1), **kwargs,
        })

    def tier(self, user):
        response = client(user).get("/api/v1/billing")
        self.assertEqual(response.status_code, 200)
        return response.json()["operator_queue_tier"]

    def test_explicit_grant_is_visible_only_to_its_member_and_leaves_plan_alone(self):
        self.assertEqual(self.tier(self.owner), "free")
        self.assertEqual(self.tier(self.member), "pro")
        self.grant()
        response = client(self.owner).get("/api/v1/billing").json()
        self.assertEqual((response["operator_queue_tier"], response["plan"], response["provider"]),
                         ("team", "free", None))
        self.assertEqual(self.tier(self.member), "pro")
        with override_settings(RENDER_QUEUE_AGING_SECONDS=0):
            self.assertIsNone(self.tier(self.owner))

    def test_expired_and_revoked_grants_are_inactive(self):
        grant = self.grant(expires_at=timezone.now())
        self.assertEqual(self.tier(self.owner), "free")
        grant.expires_at = timezone.now() + timedelta(days=1)
        grant.revoked_at = timezone.now()
        grant.save()
        self.assertEqual(self.tier(self.owner), "free")

    def test_leaving_and_rejoining_requires_a_new_grant(self):
        grant = self.grant(self.other_seat)
        self.assertEqual(self.tier(self.member), "team")
        self.other_seat.delete()
        TeamMembership.objects.create(team=self.team, user=self.member)
        self.assertFalse(TeamRenderGrant.objects.filter(pk=grant.pk).exists())
        self.assertEqual(self.tier(self.member), "pro")

    def test_reassigned_membership_does_not_transfer_its_grant(self):
        recipient = User.objects.create_user("other-seat", email="other@example.test")
        self.grant()
        # The inline preserves account identity while still allowing role changes.
        form = MembershipInlineForm(
            {"team": self.team.pk, "user": recipient.pk, "role": TeamMembership.Role.COACH}, instance=self.seat,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.seat.refresh_from_db()
        self.assertEqual((self.seat.user_id, self.seat.role), (self.owner.pk, TeamMembership.Role.COACH))
        new_form = MembershipInlineForm(
            {"team": self.team.pk, "user": recipient.pk, "role": TeamMembership.Role.MEMBER},
        )
        self.assertTrue(new_form.is_valid(), new_form.errors)

        # An account change outside admin also cannot pass the active grant predicate.
        TeamMembership.objects.filter(pk=self.seat.pk).update(user=recipient)
        self.assertEqual(self.tier(self.owner), "free")
        self.assertEqual(self.tier(recipient), "free")

    def test_only_superusers_can_grant_even_if_staff_has_model_permissions(self):
        payload = {
            "membership": self.seat.pk, "expires_at_0": (timezone.now() + timedelta(days=1)).date().isoformat(),
            "expires_at_1": "12:00:00", "_save": "Save",
        }
        add = reverse("admin:billing_teamrendergrant_add")
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(add, payload).status_code, 302)
        self.owner.is_staff = True
        self.owner.save(update_fields=["is_staff"])
        self.owner.user_permissions.add(*Permission.objects.filter(content_type__model="teamrendergrant"))
        self.assertEqual(self.client.post(add, payload).status_code, 403)
        self.assertFalse(TeamRenderGrant.objects.exists())
        operator = User.objects.create_superuser("operator", "operator@example.test", "test-only")
        self.client.force_login(operator)
        response = self.client.post(add, payload)
        self.assertEqual(response.status_code, 302)
        grant = TeamRenderGrant.objects.get()
        self.assertEqual((grant.membership_id, grant.user_id), (self.seat.pk, self.owner.pk))
