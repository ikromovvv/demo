from types import SimpleNamespace as NS

from django.test import TestCase
from rest_framework.test import APIClient, APIRequestFactory, force_authenticate

from accounts.models import User

from .coach import CareerCoachView, MatchCoachView, findings_for
from .models import CoachDrillCompletion, DemoUpload, MatchPositions, PlayerMatchStat, Round
from .round_coach import round_evidence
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
        rounds = [NS(number=n, start_tick=4000 * n, end_tick=4000 * n + 3999) for n in range(1, 8)]
        kills = [{"victim": "me", "round": n, "tick": 4000 * n + 64 * 10} for n in range(1, 6)]  # 5 deaths at 10 s
        kills.extend([kills[0], None, {"round": 7, "victim": "me", "tick": 27999}])
        kills.append({"victim": "me", "round": 6, "tick": 24000 + 64 * 60})  # a late one does not count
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

    def test_round_evidence_sorts_events_and_rejects_unverified_kill_credits(self):
        played = [
            NS(number=n, start_tick=n * 4000, end_tick=n * 4000 + 3999, t_players=["me", "friend"], ct_players=["enemy", "enemy2"])
            for n in (2, 1, 3)
        ]
        kill = {"round": 1, "tick": 4050, "attacker": "me", "victim": "enemy", "attacker_team": "T", "victim_team": "CT"}
        events = [
            {**kill, "tick": 4100, "attacker": "friend", "assister": "me"},
            kill, kill, {**kill, "victim": "enemy2"},
            {**kill, "tick": 4070, "victim": "unknown:4070"},
            {**kill, "tick": 4071, "victim": "friend", "victim_team": "T"},
            {**kill, "tick": 4072, "victim": "foe-without-team", "victim_team": ""},
            {**kill, "tick": 4080, "attacker": "enemy", "victim": "enemy2", "attacker_team": "CT", "assister": "me"},
            {**kill, "tick": 4081, "attacker": "enemy", "victim": "friend", "attacker_team": "CT", "victim_team": "T", "assister": "me", "round": 2},
            {**kill, "tick": 4101, "attacker": "enemy", "victim": "friend", "attacker_team": "CT", "victim_team": "T", "assister": "enemy2"},
            {**kill, "tick": 4102, "attacker": "enemy", "victim": "friend", "attacker_team": "CT", "victim_team": "T"},
            {**kill, "tick": 9600, "round": 2, "victim": "me"},
            {**kill, "tick": 9601, "round": 2, "victim": "me", "attacker": None},
            {**kill, "tick": 11999, "round": 3, "victim": "me"},
            {**kill, "tick": 16000, "round": 3, "victim": "me"},
            {**kill, "tick": "12030", "round": 3, "victim": "me"},
            {**kill, "tick": False, "round": True},
            {**kill, "tick": 16050, "round": 4},
            {"round": 3, "attacker": "me", "tick": 12100},
            None,
        ]
        analysis, early = round_evidence(NS(kills=events, tickrate=64), "me", played)
        self.assertEqual(early, {2})
        self.assertEqual(analysis, [
            {"round": 1, "review": "multi_kill", "events": [
                {"kind": "kill", "tick": 4050, "seconds": 0.781},
                {"kind": "kill", "tick": 4050, "seconds": 0.781},
                {"kind": "assist", "tick": 4100, "seconds": 1.562},
            ]},
            {"round": 2, "review": "early_death", "events": [
                {"kind": "death", "tick": 9600, "seconds": 25.0},
                {"kind": "death", "tick": 9601, "seconds": 25.016},
            ]},
            {"round": 3, "review": "insufficient", "events": []},
        ])

    def test_round_evidence_uses_roster_fallback_and_handles_missing_time(self):
        played = NS(number=1, start_tick=1000, end_tick=2000, t_players=["me"], ct_players=["enemy", "ambiguous"])
        played.t_players.append("ambiguous")
        event = {"tick": 1100, "round": 1, "attacker": "me", "victim": "enemy"}
        for rate in (None, 0, -64, True, float("nan"), float("inf")):
            with self.subTest(rate=rate):
                match = NS(kills=[event, {**event, "victim": "ambiguous"}], tickrate=rate)
                analysis, early = round_evidence(match, "me", [played])
                self.assertEqual(early, set())
                self.assertEqual(analysis, [{"round": 1, "review": "review", "events": [
                    {"kind": "kill", "tick": 1100, "seconds": None},
                ]}])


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
        other_user = User.objects.create_user("nope", email="n@example.com", password="x" * 12)
        other.force_authenticate(other_user)
        self.assertEqual(other.get(f"/api/v1/matches/{m.id}/coach").status_code, 404)
        DemoUpload.objects.create(user=other_user, demo=m.demo)
        self.assertEqual(other.get(f"/api/v1/matches/{m.id}/coach").status_code, 404)

    def test_match_coach_round_evidence_keeps_existing_query_budget(self):
        match = self.make("1-evidence.dem", 40.0)
        Round.objects.create(match=match, number=1, start_tick=100, end_tick=4099, t_players=[STEAM], ct_players=["foe"])
        match.kills = [{"round": 1, "tick": 164, "attacker": STEAM, "victim": "foe"}]
        match.save(update_fields=["kills"])
        request = APIRequestFactory().get(f"/api/v1/matches/{match.id}/coach")
        force_authenticate(request, user=self.u)
        with self.assertNumQueries(5):
            response = MatchCoachView.as_view()(request, match_id=match.id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertTrue(response.data["has_utility"])
        self.assertEqual(response.data["round_analysis"], [
            {"round": 1, "review": "review", "events": [{"kind": "kill", "tick": 164, "seconds": 1.0}]},
        ])

    def test_training_progress_is_idempotent_and_only_current_plan_ids_are_returned(self):
        for i in range(3):
            self.make(f"1-progress-{i}.dem", 45.0)
        url = "/api/v1/coach/progress"
        first = self.c.post(url, {"id": "low_kast", "completed": True}, format="json")
        self.assertEqual(first.status_code, 200)
        saved = self.u.coach_drills.get(drill="low_kast")
        duplicate = self.c.post(url, first.json(), format="json")
        self.assertEqual(duplicate.json(), first.json())
        self.assertEqual(duplicate["Cache-Control"], "private, no-store")
        self.assertEqual(self.u.coach_drills.get(drill="low_kast").completed_at, saved.completed_at)
        self.assertEqual(self.c.post(url, {"id": "team_kills", "completed": True}, format="json").status_code, 200)

        career = self.c.get("/api/v1/coach")
        self.assertEqual(career["Cache-Control"], "private, no-store")
        self.assertEqual(career.json()["plan"], [{"id": "low_kast", "matches": 3, "of": 3}])
        self.assertEqual(career.json()["completed_drills"], ["low_kast"])

        for _ in range(2):
            response = self.c.post(url, {"id": "low_kast", "completed": False}, format="json")
            self.assertEqual(response.json(), {"id": "low_kast", "completed": False})
        self.assertEqual(self.c.get("/api/v1/coach").json()["completed_drills"], [])

    def test_training_progress_validates_and_isolates_accounts_and_privacy_export(self):
        from accounts.privacy import build_export

        url = "/api/v1/coach/progress"
        valid = {"id": "low_kast", "completed": True}
        self.assertIn(APIClient().post(url, valid, format="json").status_code, (401, 403))
        for body in (
            [], {}, {"id": ["low_kast"], "completed": True},
            {"id": "low_kast", "completed": "false"}, {"id": "low_kast", "completed": 1},
            {"id": "high_kast", "completed": True}, {**valid, "user_id": self.u.pk},
        ):
            with self.subTest(body=body):
                self.assertEqual(self.c.post(url, body, format="json").status_code, 400)
        self.assertFalse(self.u.coach_drills.exists())
        self.assertEqual(self.c.post(url, valid, format="json").status_code, 200)
        other = User.objects.create_user("unrelated")
        client = APIClient()
        client.force_authenticate(other)
        self.assertEqual(client.post(url, {**valid, "completed": False}, format="json").status_code, 200)
        self.assertEqual([row["id"] for row in build_export(self.u)["coach_drills"]], ["low_kast"])
        self.assertEqual(build_export(other)["coach_drills"], [])
        self.u.delete()
        self.assertFalse(CoachDrillCompletion.objects.exists())

    def test_career_coach_batches_utility_rounds_and_lobby_stats(self):
        for i in range(3):
            match = self.make(f"1-lobby-{i}.dem", 70.0)
            positions = match.positions
            positions.data = {
                "rounds": {"discarded_position_samples": [1, 2, 3]},
                "utility": {STEAM: {"flashes": 10, "enemies_blinded": 2}},
            }
            positions.save(update_fields=["data"])
        request = APIRequestFactory().get("/api/v1/coach")
        force_authenticate(request, user=self.u)
        with self.assertNumQueries(5):
            response = CareerCoachView.as_view()(request)
        self.assertEqual(response.data["plan"], [{"id": "flash_waste", "matches": 3, "of": 3}])
