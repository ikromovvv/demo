from datetime import timedelta
from unittest.mock import patch

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Friendship, User, UserBlock

from .analytics import _agg, _mine
from .integrity import leaderboard_eligible
from .models import Demo, DemoUpload, Match, PlayerMatchStat

URL = "/api/v1/leaderboard"
V = User.Visibility


def player(username, **fields):
    return User.objects.create_user(username, email=f"{username}@example.test", **fields)


def saved_match(name, **fields):
    demo = Demo.objects.create(sha256=name.ljust(64, "0"), original_name=name, size_bytes=1)
    return Match.objects.create(demo=demo, map_name="de_mirage", rounds_played=9,
                                **({"verification": "verified"} | fields))


def stat(match, *, user=None, steamid="", **fields):
    defaults = dict(rounds=9, kills=10, deaths=4, assists=1, headshot_kills=4, damage=731, utility_damage=0,
                    opening_kills=0, opening_deaths=0, clutch_attempts=0, clutch_wins=0, rating=1.25, kast_pct=66.67)
    return PlayerMatchStat.objects.create(match=match, steamid=steamid, user=user, **(defaults | fields))


def upload(match, *users):
    DemoUpload.objects.bulk_create([DemoUpload(demo=match.demo, user=user) for user in users])


def ranked(user, *, rating=1.25):
    for n in range(3):
        match = saved_match(f"{user.username}-{n}")
        upload(match, user)
        stat(match, user=user, rating=rating)


class LeaderboardQueryTests(TestCase):
    def setUp(self):
        self.viewer = player("viewer", steam_id="76561199000000001")
        self.client = APIClient()
        self.client.force_authenticate(self.viewer)

    def test_identity_and_integrity_preserve_legacy_rounding_and_exclusion(self):
        other = player("other", stats_visibility=V.PUBLIC, steam_id="76561199000000002")
        unlinked = player("unlinked", stats_visibility=V.PUBLIC, steam_id="")
        both = saved_match("both", played_at=timezone.now() - timedelta(days=1))
        upload(both, self.viewer, other)
        stat(both, user=self.viewer, steamid=self.viewer.steam_id, rating=0.365, kast_pct=40.105)
        owned = saved_match("owned", played_at=timezone.now())
        upload(owned, self.viewer)
        stat(owned, user=self.viewer, steamid="archived-id", rating=None, kast_pct=None, rounds=0)
        fallback = saved_match("steam-fallback")
        upload(fallback, self.viewer, other, unlinked)
        stat(fallback, steamid=self.viewer.steam_id, rating=1.475, kast_pct=56.435)
        stat(fallback, steamid="", rating=99.0)
        cleared = saved_match("cleared", risk_score=99, review_status="cleared")
        upload(cleared, self.viewer)
        stat(cleared, user=self.viewer, rating=1.0, kast_pct=1.01)
        no_upload = saved_match("foreign")
        upload(no_upload, other)
        stat(no_upload, user=self.viewer, steamid=self.viewer.steam_id, rating=99.0, kast_pct=99.9)
        for name, fields in (
            ("flagged", {"verification": "unverified", "review_status": "flagged", "risk_score": 100}),
            ("unverified", {"verification": "unverified", "risk_score": 100}),
            ("risk", {"risk_score": 100}),
        ):
            match = saved_match(name, **fields)
            upload(match, self.viewer)
            stat(match, user=self.viewer)

        baseline = [row for row in _mine(self.viewer) if leaderboard_eligible(row.match)]
        self.assertEqual(len(baseline), 4)
        legacy = _agg(baseline)
        with patch("matches.leaderboard.leaderboard_eligible", wraps=leaderboard_eligible) as eligibility:
            response = self.client.get(URL)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {"min_matches", "results", "me"})
        self.assertEqual([row["user"] for row in data["results"]], ["viewer"])
        self.assertEqual(data["me"]["excluded"], {"flagged": 1, "unverified": 1, "risk": 1})
        self.assertEqual(eligibility.call_count, 7)
        for field in ("matches", "rating", "kd", "adr", "kast_pct"):
            self.assertEqual(data["me"][field], legacy[field], field)
        self.assertNotIn("rank", data["me"])
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_visibility_and_paged_ranks_preserve_self_even_when_page_excludes_it(self):
        public = player("public", stats_visibility=V.PUBLIC)
        friend = player("friend", stats_visibility=V.FRIENDS)
        outgoing_friend = player("outgoing-friend", stats_visibility=V.FRIENDS)
        pending = player("pending", stats_visibility=V.FRIENDS)
        private = player("private")
        blocked = player("blocked", stats_visibility=V.PUBLIC)
        blocker = player("blocker", stats_visibility=V.FRIENDS)
        suspended = player("suspended", stats_visibility=V.PUBLIC, is_active=False)
        Friendship.objects.create(requester=friend, addressee=self.viewer, accepted=True)
        Friendship.objects.create(requester=self.viewer, addressee=outgoing_friend, accepted=True)
        Friendship.objects.create(requester=self.viewer, addressee=pending)
        Friendship.objects.create(requester=self.viewer, addressee=blocker, accepted=True)
        Friendship.objects.create(requester=self.viewer, addressee=private, accepted=True)
        UserBlock.objects.create(blocker=self.viewer, blocked=blocked)
        UserBlock.objects.create(blocker=blocker, blocked=self.viewer)
        for user in (self.viewer, public, friend, outgoing_friend, pending, private, blocked, blocker, suspended):
            ranked(user)

        legacy = self.client.get(URL).json()
        self.assertEqual([(row["user"], row["rank"]) for row in legacy["results"]],
                         [("viewer", 1), ("public", 2), ("friend", 3), ("outgoing-friend", 4)])
        second = self.client.get(URL, {"limit": "1", "offset": "1"}).json()
        self.assertEqual(second["total"], 4)
        self.assertEqual(second["results"], legacy["results"][1:2])
        self.assertEqual(second["me"], {**legacy["me"], "rank": 1})
        self.assertEqual(self.client.get(URL, {"offset": "4"}).json()["results"], [])

    def test_pagination_validation_and_no_result_for_unranked_self(self):
        for query in ({"limit": 0}, {"limit": 101}, {"limit": True}, {"limit": "-1"}, {"limit": "1.5"},
                      {"offset": "-1"}, {"offset": 1_000_001}, {"offset": "١"}, {"offset": ""},
                      {"limit": ["1", "2"]}, {"offset": ["0", "1"]}):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(URL, query).status_code, 400)
        response = self.client.get(URL, {"limit": 1, "offset": 1_000_000})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "min_matches": 3, "total": 0, "results": [],
            "me": {"user": "viewer", "matches": 0, "me": True, "kd": None, "adr": None, "rating": None,
                   "kast_pct": None, "excluded": {"unverified": 0, "risk": 0, "flagged": 0}, "needs": 3,
                   "public": False, "rank": None},
        })

    def test_every_page_agrees_with_full_board_at_rounded_ties_and_offsets(self):
        for name, rating in (("early-tie", 1.234), ("early-best", 1.80),
                             ("early-null", None), ("early-low", 0.70)):
            # Give these accounts smaller PKs than the viewer.
            user = player(name, stats_visibility=V.PUBLIC)
            ranked(user, rating=rating)
        viewer = player("paged-viewer")
        ranked(viewer, rating=1.231)
        self.client.force_authenticate(viewer)
        for name, rating in (("late-best", 1.80), ("late-tie", 1.233), ("late-low", 0.99)):
            user = player(name, stats_visibility=V.PUBLIC)
            ranked(user, rating=rating)

        full = self.client.get(URL).json()
        full_rows = full["results"]
        self.assertEqual([row["user"] for row in full_rows],
                         ["early-best", "late-best", "early-tie", "paged-viewer", "late-tie", "late-low", "early-low"])
        self.assertEqual(full["me"]["rating"], 1.23)
        for offset in (0, 1, 2, 3, 4, 6, 7, 1_000_000):
            for limit in (1, 2, 5):
                with self.subTest(offset=offset, limit=limit), CaptureQueriesContext(connection) as queries:
                    page = self.client.get(URL, {"limit": limit, "offset": offset}).json()
                    self.assertEqual(page["results"], full_rows[offset:offset + limit])
                    self.assertEqual(page["total"], len(full_rows))
                    self.assertEqual(page["me"], {**full["me"], "rank": 4})
                    self.assertEqual(len(queries), 1)

    def test_visible_uploader_count_does_not_change_query_count_or_project_json(self):
        with CaptureQueriesContext(connection) as initial:
            self.assertEqual(self.client.get(URL).status_code, 200)
        for number in range(12):
            ranked(player(f"public-{number}", stats_visibility=V.PUBLIC))
        with CaptureQueriesContext(connection) as loaded:
            payload = self.client.get(URL, {"limit": 2}).json()
        self.assertEqual(len(initial), 1)
        self.assertEqual(len(loaded), len(initial))
        self.assertEqual(payload["total"], 12)
        self.assertEqual(len(payload["results"]), 2)
        query = loaded[0]["sql"]
        self.assertEqual(query.count('JOIN "matches_demoupload"'), 1)
        self.assertNotIn('"matches_match"."kills"', query)
        self.assertNotIn('"matches_match"."teams"', query)
        self.assertNotIn('"matches_matchpositions"', query)
        self.assertNotIn('"matches_playermatchstat"."multi_kills"', query)
