from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from matches.models import Demo, DemoUpload, Match, PlayerMatchStat

from .models import Team, TeamMembership, User, UserBlock

NOW = datetime(2026, 7, 18, 12, 45, tzinfo=UTC)
FORMULA = "hltv_1_0"
R = TeamMembership.Role
METRICS = ("kd", "adr", "rating", "kast_pct", "hs_pct")


def player(name, number, **fields):
    return User.objects.create_user(name, email=f"{name}@example.test", steam_id=f"765611990000000{number:02}", **fields)


def roster(team, user, role=R.MEMBER, **fields):
    return TeamMembership.objects.create(team=team, user=user, role=role, **fields)


def recorded_match(name, *, at=NOW - timedelta(days=1), formula=FORMULA):
    demo = Demo.objects.create(sha256=name.ljust(64, "0"), original_name=f"{name}.dem", size_bytes=1)
    return Match.objects.create(demo=demo, map_name="de_mirage", rounds_played=10, played_at=at, rating_formula=formula)


def stat(match, user, *, upload=True, link=True, **overrides):
    if upload:
        DemoUpload.objects.get_or_create(user=user, demo=match.demo)
    defaults = dict(
        rounds=10, kills=10, deaths=5, assists=0, headshot_kills=4, damage=700, utility_damage=0, opening_kills=0,
        opening_deaths=0, clutch_attempts=0, clutch_wins=0, rating_formula=FORMULA, rating=1.25, kast_pct=70.0,
    )
    return PlayerMatchStat.objects.create(
        match=match, user=user if link else None, steamid=user.steam_id, name=user.username,
        **(defaults | overrides),
    )


class ComparisonTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = player("owner", 1)
        cls.coach = player("coach", 2)
        cls.left = player("left", 3, faceit_nickname="Left player")
        cls.right = player("right", 4)
        cls.outsider = player("outsider", 5)
        cls.first = Team.objects.create(name="First Team", created_by=cls.owner)
        cls.second = Team.objects.create(name="Second Team", created_by=cls.outsider)
        roster(cls.first, cls.owner, R.OWNER, share_stats=True)
        roster(cls.first, cls.coach, R.COACH, share_stats=True)
        roster(cls.first, cls.left, share_stats=True)
        roster(cls.first, cls.right, share_stats=True)
        roster(cls.second, cls.outsider, R.OWNER, share_stats=True)

    def compare(self, viewer, kind="players", **params):
        api = APIClient()
        if viewer is not None:
            api.force_authenticate(viewer)
        ids = {"left": self.left.pk, "right": self.right.pk} if kind == "players" else {"right": self.second.pk}
        with patch("accounts.comparisons.timezone.now", return_value=NOW):
            return api.get(f"/api/v1/auth/teams/{self.first.pk}/compare", {"kind": kind, **ids, **params})

    def test_requires_owner_or_coach_of_each_team(self):
        self.assertEqual(self.compare(None).status_code, 401)
        self.assertEqual(self.compare(self.outsider).status_code, 404)
        self.assertEqual(self.compare(self.left).status_code, 403)
        self.assertEqual(self.compare(self.coach).status_code, 200)
        self.assertEqual(self.compare(self.owner).status_code, 200)
        self.assertEqual(self.compare(self.owner, kind="teams").status_code, 404)
        roster(self.second, self.owner, share_stats=True)
        self.assertEqual(self.compare(self.owner, kind="teams").status_code, 403)
        roster(self.second, self.coach, R.COACH, share_stats=True)
        self.assertEqual(self.compare(self.coach, kind="teams").status_code, 200)

    def test_validates_bounded_intervals_and_distinct_sides(self):
        for filters in ({"days": "1"}, {"days": "14"}, {"days": "30.0"}, {"days": "99999"}, {"days": " 7"},
                        {"right": "18446744073709551615"}, {"left": "-1"}, {"left": ""}, {"right": self.left.pk}):
            with self.subTest(filters=filters):
                self.assertEqual(self.compare(self.owner, **filters).status_code, 400)
        self.assertEqual(self.compare(self.owner, kind="career").status_code, 400)
        self.assertEqual(self.compare(self.owner, kind="teams", right=self.first.pk).status_code, 400)
        self.assertEqual(self.compare(self.owner, kind="teams", left=self.first.pk).status_code, 400)
        for days in (7, 30, 90):
            response = self.compare(self.owner, days=days)
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["days"], days)
            self.assertEqual(datetime.fromisoformat(payload["start"]), NOW - timedelta(days=days))
            self.assertEqual(datetime.fromisoformat(payload["end"]), NOW)
            self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.compare(self.owner).json()["days"], 30)

    def test_player_visibility_does_not_expose_rejected_side_details(self):
        for excluded in (self.outsider, self.coach):
            self.assertEqual(self.compare(self.owner, right=excluded.pk).status_code, 404)
        TeamMembership.objects.filter(team=self.first, user=self.right).update(share_stats=False)
        self.assertEqual(self.compare(self.owner).status_code, 404)
        TeamMembership.objects.filter(team=self.first, user=self.right).update(share_stats=True)
        User.objects.filter(pk=self.right.pk).update(is_active=False)
        self.assertEqual(self.compare(self.owner).status_code, 404)
        User.objects.filter(pk=self.right.pk).update(is_active=True)
        for blocker, blocked in ((self.owner, self.right), (self.right, self.owner)):
            block = UserBlock.objects.create(blocker=blocker, blocked=blocked)
            self.assertEqual(self.compare(self.owner).status_code, 404)
            block.delete()

    def test_comparison_requires_consent_independent_of_public_profile(self):
        newcomer = player("newcomer", 8, profile_visibility=User.Visibility.PUBLIC)
        roster(self.first, newcomer)
        stat(recorded_match("newcomer"), newcomer)
        self.assertEqual(self.compare(self.owner, right=newcomer.pk).status_code, 404)

        newcomer.profile_visibility = User.Visibility.PRIVATE
        newcomer.save(update_fields=["profile_visibility"])
        api = APIClient()
        api.force_authenticate(newcomer)
        path = f"/api/v1/auth/teams/{self.first.pk}/members/{newcomer.pk}"
        self.assertEqual(api.patch(path, {"share_stats": True}, format="json").status_code, 200)
        self.assertEqual(self.compare(self.owner, right=newcomer.pk).json()["right"]["matches"], 1)
        self.assertEqual(api.patch(path, {"share_stats": False}, format="json").status_code, 200)
        self.assertEqual(self.compare(self.owner, right=newcomer.pk).status_code, 404)

    def test_player_metrics_only_use_owned_steam_rows_in_known_comparable_windows(self):
        beginning = NOW - timedelta(days=7)
        stat(recorded_match("at-start", at=beginning), self.left, link=False)
        stat(recorded_match("inside"), self.left, kills=3, deaths=1, rounds=5, damage=370, headshot_kills=3,
             rating=None, kast_pct=90.0)
        for name, played_at in (("before", beginning - timedelta(microseconds=1)), ("at-end", NOW),
                                ("future", NOW + timedelta(seconds=1)), ("timestamp-unknown", None)):
            stat(recorded_match(name, at=played_at), self.left)
        stat(recorded_match("match-other-formula", formula="other"), self.left)
        stat(recorded_match("player-other-formula"), self.left, rating_formula="other")
        wrong_upload = recorded_match("wrong-uploader")
        DemoUpload.objects.create(user=self.right, demo=wrong_upload.demo)
        stat(wrong_upload, self.left, upload=False)
        wrong_player = recorded_match("wrong-steam-id")
        bogus = stat(wrong_player, self.left)
        PlayerMatchStat.objects.filter(pk=bogus.pk).update(steamid=self.outsider.steam_id)
        stat(recorded_match("right-zero-denominators"), self.right,
             rounds=0, damage=0, kills=0, deaths=0, headshot_kills=0, rating=None, kast_pct=None)

        response = self.compare(self.owner, days=7)
        self.assertEqual(response.status_code, 200, response.data)
        data = response.json()
        self.assertEqual((data["kind"], data["formula"]), ("players", FORMULA))
        self.assertEqual(data["left"], {
            "id": self.left.pk, "name": "Left player", "matches": 2, "players": 1,
            "kd": 2.17, "adr": 71.3, "rating": 1.25, "kast_pct": 80.0, "hs_pct": 53.8,
        })
        self.assertEqual(data["right"], {
            "id": self.right.pk, "name": "right", "matches": 1, "players": 1,
            **dict.fromkeys(METRICS),
        })
        self.assertEqual(self.compare(self.owner, days=30).json()["left"]["matches"], 3)

    def test_team_comparison_deduplicates_matches_and_counts_only_contributors(self):
        roster(self.second, self.coach, R.COACH, share_stats=True)
        shared = recorded_match("shared")
        stat(shared, self.left)
        stat(shared, self.right)
        stat(recorded_match("coach-owned"), self.coach)
        stat(recorded_match("no-consent"), self.owner)
        TeamMembership.objects.filter(team=self.first, user=self.owner).update(share_stats=False)
        blocked = player("blocked", 6)
        roster(self.first, blocked, share_stats=True)
        stat(recorded_match("blocked-match"), blocked)
        UserBlock.objects.create(blocker=blocked, blocked=self.coach)
        inactive = player("inactive", 7, is_active=False)
        roster(self.first, inactive, share_stats=True)
        stat(recorded_match("inactive-match"), inactive)
        no_data = User.objects.create_user("nodata", email="nodata@example.test")
        roster(self.second, no_data, share_stats=True)

        with CaptureQueriesContext(connection) as queries:
            response = self.compare(self.coach, kind="teams")
        self.assertEqual(response.status_code, 200, response.data)
        data = response.json()
        self.assertEqual(data["left"], {
            "id": self.first.pk, "name": "First Team", "matches": 1, "players": 2,
            "kd": 2.0, "adr": 70.0, "rating": 1.25, "kast_pct": 70.0, "hs_pct": 40.0,
        })
        self.assertEqual(data["right"], {
            "id": self.second.pk, "name": "Second Team", "matches": 0, "players": 0,
            **dict.fromkeys(METRICS),
        })
        self.assertLessEqual(len(queries), 7)
        sql = " ".join(query["sql"] for query in queries)
        self.assertNotIn('"matches_match"."kills"', sql)
        self.assertNotIn('"matches_match"."teams"', sql)
        self.assertNotIn('"matches_playermatchstat"."multi_kills"', sql)
        self.assertNotIn('"matches_matchpositions"', sql)
