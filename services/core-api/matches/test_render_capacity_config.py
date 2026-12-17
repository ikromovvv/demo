from django.test import SimpleTestCase, TestCase, override_settings

from accounts.models import User

from .models import Clip
from .render_capacity import CapacityConfig, configuration, eligible_jobs, operator_jobs
from .test_crosscheck import STEAM, make_match


class OperatorCapacityConfigurationTests(SimpleTestCase):
    def test_unset_limits_preserve_legacy_behavior(self):
        with override_settings(RENDER_OPERATOR_MAX_ACTIVE=None, RENDER_OPERATOR_MAX_ACTIVE_CREDITS=None):
            self.assertEqual(configuration(), CapacityConfig("unlimited"))

    def test_partial_and_invalid_limits_fail_closed(self):
        for count, credits in [
            ("10", None), (None, "10"), ("", "10"), ("-1", "10"),
            ("1", "１２"), (True, "2"), ("1.5", "10"), ("1", str(2**63)),
        ]:
            with (
                self.subTest(count=count, credits=credits),
                override_settings(RENDER_OPERATOR_MAX_ACTIVE=count, RENDER_OPERATOR_MAX_ACTIVE_CREDITS=credits),
            ):
                self.assertEqual(configuration(), CapacityConfig("invalid"))
                self.assertFalse(eligible_jobs(Clip.objects.all()).exists())

    def test_either_zero_pauses_operator_admission(self):
        for count, credits in [(0, 5), (2, 0)]:
            with (
                self.subTest(count=count, credits=credits),
                override_settings(RENDER_OPERATOR_MAX_ACTIVE=str(count), RENDER_OPERATOR_MAX_ACTIVE_CREDITS=str(credits)),
            ):
                self.assertEqual(configuration(), CapacityConfig("paused", count, credits))
                self.assertFalse(eligible_jobs(Clip.objects.all()).exists())


@override_settings(RENDER_OPERATOR_MAX_ACTIVE="3", RENDER_OPERATOR_MAX_ACTIVE_CREDITS="10")
class OperatorCapacityTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("operator-budget-test", email="operator-budget@example.test")
        self.match = make_match(self.owner, "operator-budget.dem", (15, 10, 2))

    def clip(self, cost, *, status=Clip.Status.RENDERING, operator_claim=None):
        return Clip.objects.create(
            match=self.match,
            requested_by=self.owner,
            kind=Clip.Kind.ROUND,
            steamid=STEAM,
            round_number=1,
            player_name="Player",
            start_tick=100,
            end_tick=900,
            status=status,
            credit_cost=cost,
            operator_claim=operator_claim,
        )

    def test_operator_and_legacy_claims_reserve_capacity(self):
        operator = self.clip(2, operator_claim=True)
        legacy = self.clip(5)
        self.clip(12, operator_claim=False)
        self.clip(20, status=Clip.Status.READY, operator_claim=True)
        too_expensive = self.clip(4, status=Clip.Status.QUEUED)
        fits = self.clip(3, status=Clip.Status.QUEUED)

        occupied = operator_jobs(Clip.objects.all())
        self.assertCountEqual(occupied.values_list("pk", flat=True), [operator.pk, legacy.pk])
        queued = Clip.objects.filter(pk__in=[too_expensive.pk, fits.pk])
        self.assertEqual(list(eligible_jobs(queued)), [fits])

        self.clip(0, operator_claim=True)
        self.assertFalse(eligible_jobs(queued).exists())
