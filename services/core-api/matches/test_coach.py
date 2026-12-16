from types import SimpleNamespace as NS

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User

from .coach import findings_for
from .models import MatchPositions, PlayerMatchStat
from .test_analytics import STEAM, make_match


def stat(sid="me", **kw):
    base = dict(steamid=sid, rounds=24, utility_damage=60, opening_kills=3, opening_deaths=3, kast_pct=70.0, team_kills=0,
                clutch_attempts=0, clutch_wins=0, adr=70.0)
    base.update(kw)
    return NS(**base)


def ids(fs):
    return {f["id"]: f for f in fs}


class RuleTests(TestCase):
    match = NS(kills=[], tickrate=64)

    def run_rules(self, me, others=(), util=None, rounds=()):
        return ids(findings_for(self.match, me, list(rounds), util, [me, *others]))

    def test_nothing_fires_on_an_ordinary_game(self):
        self.assertEqual(self.run_rules(stat()), {})

    def test_team_flash_is_relative_to_the_lobby(self):
        others = [stat(f"o{i}") for i in range(4)]
        lobby = {f"o{i}": {"flashes": 8, "team_blinded": 7} for i in range(4)}
        # 9 teammates blinded where everyone else averages 7: not an outlier, no finding.
        self.assertNotIn("team_flash", self.run_rules(stat(), others, {**lobby, "me": {"flashes": 10, "team_blinded": 9}}))
        # 15 vs an average of 7 is more than double: severity 3.
        f = self.run_rules(stat(), others, {**lobby, "me": {"flashes": 10, "team_blinded": 15, "team_blind_s": 20}})["team_flash"]
        self.assertEqual((f["severity"], f["params"]["count"]), (3, 15))

    def test_no_utility_data_means_no_utility_findings(self):
        me = stat(utility_damage=0)
        self.assertEqual(self.run_rules(me, [stat("o")], None), {})  # recorded before utility existed: say nothing

    def test_unavailable_flash_metrics_are_not_bad_performance(self):
        self.assertEqual(self.run_rules(stat(), util={"me": {"flashes": 6}}), {})
        self.assertIn("flash_waste", self.run_rules(stat(), util={"me": {"flashes": 6, "enemies_blinded": 0}}))

    def test_flash_waste_and_flash_good(self):
        self.assertIn("flash_waste", self.run_rules(stat(), util={"me": {"flashes": 10, "enemies_blinded": 3}}))
        self.assertIn("flash_good", self.run_rules(stat(), util={"me": {"flashes": 8, "enemies_blinded": 9}}))
        self.assertEqual(self.run_rules(stat(), util={"me": {"flashes": 4, "enemies_blinded": 0}}), {})  # too few throws to judge

    def test_opening_duels_need_a_sample(self):
        self.assertEqual(self.run_rules(stat(opening_kills=1, opening_deaths=3)), {})  # 4 attempts: too few
        self.assertIn("opening_losses", self.run_rules(stat(opening_kills=2, opening_deaths=6)))
        self.assertIn("entry_good", self.run_rules(stat(opening_kills=6, opening_deaths=2)))

    def test_early_deaths_list_the_rounds(self):
        rounds = [NS(number=n, start_tick=1000 * n) for n in range(1, 8)]
        kills = [{"victim": "me", "round": n, "tick": 1000 * n + 64 * 10} for n in range(1, 6)]  # 5 deaths at 10 s
        kills.append({"victim": "me", "round": 6, "tick": 6000 + 64 * 60})  # a late one does not count
        m = NS(kills=kills, tickrate=64)
        f = ids(findings_for(m, stat(), rounds, None, [stat()]))["early_deaths"]
        self.assertEqual(f["rounds"], [1, 2, 3, 4, 5])
        self.assertEqual(f["params"]["count"], 5)

    def test_confidence_follows_the_sample(self):
        self.assertEqual(self.run_rules(stat(kast_pct=40.0, rounds=10))["low_kast"]["confidence"], "low")
        self.assertEqual(self.run_rules(stat(kast_pct=40.0, rounds=26))["low_kast"]["confidence"], "high")

    def test_issues_come_before_strengths_most_severe_first(self):
        fs = findings_for(self.match, stat(kast_pct=45.0, adr=90.0, team_kills=1), [], None, [stat()])
        self.assertEqual([f["kind"] for f in fs], ["issue", "issue", "strength"])
        self.assertEqual(fs[0]["id"], "low_kast")  # severity 2, ties keep rule order


class CoachApiTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("coachee", email="c@example.com", password="x" * 12, steam_id=STEAM)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def make(self, name, kast):
        m = make_match(self.u, name, (13, 5, 1))
        PlayerMatchStat.objects.filter(match=m, steamid=STEAM).update(kast_pct=kast, rounds=24)
        MatchPositions.objects.create(match=m, data={"rounds": {}, "utility": {}})
        return m

    def test_one_bad_game_is_not_a_recurring_issue(self):
        self.make("1-a.dem", 40.0)
        self.make("1-b.dem", 80.0)
        self.make("1-c.dem", 80.0)
        r = self.c.get("/api/v1/coach").json()
        self.assertEqual(r["analysed"], 3)
        self.assertEqual(r["plan"], [])  # low_kast appeared once

    def test_recurring_issue_makes_the_plan_with_its_evidence(self):
        ms = [self.make(f"1-{i}.dem", 45.0) for i in range(3)] + [self.make("1-z.dem", 80.0)]
        r = self.c.get("/api/v1/coach").json()
        self.assertEqual([p["id"] for p in r["plan"]], ["low_kast"])
        self.assertEqual((r["issues"][0]["matches"], r["issues"][0]["of"]), (3, 4))
        self.assertTrue(set(r["issues"][0]["match_ids"]) <= {m.id for m in ms})

    def test_match_coach_and_access(self):
        m = self.make("1-a.dem", 40.0)
        r = self.c.get(f"/api/v1/matches/{m.id}/coach").json()
        self.assertEqual(r["findings"][0]["id"], "low_kast")
        other = APIClient()
        other.force_authenticate(User.objects.create_user("nope", email="n@example.com", password="x" * 12))
        self.assertEqual(other.get(f"/api/v1/matches/{m.id}/coach").status_code, 404)
