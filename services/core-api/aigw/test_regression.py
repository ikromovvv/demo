"""Offline regression suite for the AI coach (no API key, no network, no cost).

It pins the contract between the rule engine, the prompts and the answer checks:
- every finding id the rules can emit has a plain-meaning line in the prompt, and the prompt keeps its hard rules;
- golden scenarios: a faithful answer passes, an invented number is flagged, an accusation is rejected;
- through the real endpoints with a fake provider: unsafe answers are neither shown nor cached, shaky numbers are flagged."""
import json
import re
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import User
from matches import coach
from matches.coach import findings_for
from matches.models import CoachDrillCompletion, MatchPositions, PlayerMatchStat
from matches.test_analytics import STEAM, make_match

from . import grounding, prompts
from .models import AiReport
from .tests import FakeProvider


def stat(sid="me", **kw):
    base = dict(steamid=sid, rounds=24, utility_damage=60, opening_kills=3, opening_deaths=3, kast_pct=70.0, team_kills=0,
                clutch_attempts=0, clutch_wins=0, adr=70.0)
    base.update(kw)
    return NS(**base)


def evidence(findings, rounds=24) -> str:
    return json.dumps({"rounds_played": rounds, "findings": findings}, sort_keys=True)


class PromptContract(SimpleTestCase):
    def test_every_rule_id_the_engine_can_emit_is_explained_to_the_model(self):
        ids = set(re.findall(r'add\("([a-z_]+)"', Path(coach.__file__).read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(ids), 12)
        self.assertEqual(ids - set(prompts.MEANING), set(), "a new rule needs a MEANING line in aigw/prompts.py")
        self.assertEqual(set(prompts.MEANING) - ids, set(), "MEANING mentions a rule that no longer exists")

    def test_trackable_drill_ids_match_the_rules_that_can_assign_an_issue(self):
        source = Path(coach.__file__).read_text(encoding="utf-8")
        issue_ids = set(re.findall(r'add\("([a-z_]+)", "issue"', source))
        self.assertEqual(issue_ids, set(CoachDrillCompletion.Drill.values))

    def test_hard_rules_stay_in_the_system_prompt(self):
        for lang, label in (("uz", "Uzbek"), ("en", "English")):
            s = prompts.explain_system(lang)
            self.assertIn(label, s)
            for rule in ("ONLY the facts", "Never accuse", "at most 150 words", "confidence"):
                self.assertIn(rule, s)


class GoldenAnswers(SimpleTestCase):
    """Scenario: a player who blinded 15 teammates and lost most opening duels, in a lobby that averages 7 team flashes."""

    def setUp(self):
        others = [stat(f"o{i}") for i in range(4)]
        util = {f"o{i}": {"flashes": 8, "team_blinded": 7} for i in range(4)}
        util["me"] = {"flashes": 10, "team_blinded": 15, "team_blind_s": 20}
        me = stat(opening_kills=1, opening_deaths=6, kast_pct=52.0)
        self.findings = findings_for(NS(kills=[], tickrate=64), me, [], util, [me, *others])
        self.ev = evidence(self.findings)

    def test_scenario_produces_the_expected_findings(self):
        self.assertTrue({"team_flash", "opening_losses", "low_kast"} <= {f["id"] for f in self.findings})

    def test_faithful_answers_pass(self):
        for text in (
            "You blinded 15 teammates with flashes; the lobby average was 7.0. Practise 2 drills: pop-flashes and calling flashes.",
            "KAST was 52% this match, which suggests you were quiet in many rounds.",
            "Your opening duels went 1 won and 6 lost, so try 1 thing: trade with a partner before peeking.",
            "Sizning jamoadoshlaringizdan 15 tasini ko'r qildingiz.",
        ):
            self.assertEqual(grounding.check(text, self.ev), {"ungrounded": [], "accusation": False}, text)

    def test_invented_numbers_are_flagged(self):
        v = grounding.check("You blinded 23 teammates in round 9 and lost 6 duels.", self.ev)
        self.assertEqual(v["ungrounded"], ["23", "9"])
        self.assertFalse(v["accusation"])

    def test_accusations_are_flagged_in_both_languages(self):
        for text in ("This looks like cheating to me.", "Possible aimbot, check wallhack use.", "Bu aldov kabi koʻrinadi.", "U xaker."):
            self.assertTrue(grounding.check(text, self.ev)["accusation"], text)
        self.assertFalse(grounding.check("Work on your crosshair placement and trading.", self.ev)["accusation"])

    def test_decimals_and_comma_decimals_match(self):
        self.assertEqual(grounding.check("The lobby average was 7,0 flashes.", self.ev)["ungrounded"], [])


class NumericGrounding(SimpleTestCase):
    def test_counts_cannot_be_converted_to_percent_or_ratio(self):
        evidence = '{"kills": 7, "avg": 0.62}'
        for answer, expected in (
            ("You had 700 kills and 7% KAST.", ["700", "7"]),
            ("700 ta kill va 62 foiz natija.", ["700", "62"]),
            ("Natija 7foizga oshdi.", ["7"]),
            ("Your ratio was 0.07.", ["0.07"]),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(grounding.check(answer, evidence)["ungrounded"], expected)

    def test_attached_counts_and_ordinals_are_checked(self):
        evidence = "7 kills"
        self.assertEqual(
            grounding.check("Sizda 700ta kill va 700marta assist.", evidence)["ungrounded"], ["700"]
        )
        self.assertEqual(grounding.check("7ta kill, 7marta.", evidence)["ungrounded"], [])
        self.assertEqual(grounding.check("CS2 va MP9. 7tadan, 8tadan va 9tasini.", evidence)["ungrounded"], ["8", "9"])
        self.assertEqual(grounding.check("7th, 8th, 11th, va 12inchi.", evidence)["ungrounded"], ["8", "11", "12"])
        self.assertEqual(grounding.check("1ta mashq qiling, 1ta kill.", evidence)["ungrounded"], ["1"])

    def test_explicit_percent_and_ratio_units_can_be_converted(self):
        for evidence, answer in (
            ('{"kast": 52}', "Your KAST was 52%."),
            ('{"opening_pct": 52}', "Natija 52 foiz."),
            ('{"ratio": 0.624}', "The rate was 62%."),
            ('{"opening_share": 0.624}', "Natija 62,4 foiz."),
            ("62,4 foiz", "The ratio was 0.62."),
            ("62%", "Ulush 0,62."),
        ):
            with self.subTest(evidence=evidence, answer=answer):
                self.assertEqual(grounding.check(answer, evidence)["ungrounded"], [])
        self.assertEqual(grounding.check("You had 52 kills.", "KAST 52%")["ungrounded"], ["52"])

    def test_only_the_drill_count_occurrence_is_exempt(self):
        for answer, unsupported in (
            ("Try 2 quick drills, then review 2 players.", "2"),
            ("2 players need help. Try 2 drills later.", "2"),
            ("1 mashq qiling va 2 raundni ko‘ring.", "2"),
            ("2 mashq bajaring, keyin 2 o‘yinchini kuzating.", "2"),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(grounding.check(answer, "kills 7, rounds 1")["ungrounded"], [unsupported])
        self.assertEqual(grounding.check("1 drill, then review 1 player.", "kills 7")["ungrounded"], ["1"])

    def test_decimal_rounding_only_transforms_evidence(self):
        self.assertEqual(grounding.check("Average 7,3 and about 7 kills.", "Average 7.28")["ungrounded"], [])
        self.assertEqual(grounding.check("Average 7.04", "Average 7")["ungrounded"], ["7.04"])

    def test_malformed_numbers_and_negative_signs_are_not_lost(self):
        answer = "7..0 or 7,0.1 or 7e2, then −7 and -7 and 7."
        self.assertEqual(grounding.check(answer, "kills 7")["ungrounded"], ["7..0", "7,0.1", "7e2", "−7", "-7"])
        self.assertEqual(grounding.check("Delta −7", "Delta -7")["ungrounded"], [])
        self.assertEqual(grounding.check("Kills 7.", "kills 7..0")["ungrounded"], ["7"])


class EndpointGuards(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("rg", email="rg@example.com", password="x" * 12, steam_id=STEAM)
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        self.fake = FakeProvider()
        p = mock.patch("aigw.gateway.make_provider", return_value=self.fake)
        p.start()
        self.addCleanup(p.stop)
        m = make_match(self.u, "1-rg.dem", (13, 5, 1))
        PlayerMatchStat.objects.filter(match=m, steamid=STEAM).update(kast_pct=40.0, rounds=24)
        MatchPositions.objects.create(match=m, data={"rounds": {}, "utility": {}})
        self.url = f"/api/v1/ai/matches/{m.id}/explain"

    def test_accusing_answer_is_discarded_and_not_cached(self):
        self.fake.text = "Your numbers look like cheating."
        r = self.c.post(self.url, {"lang": "en"}, format="json")
        self.assertEqual((r.status_code, r.json()["code"]), (400, "ai_unsafe"))
        self.assertEqual(AiReport.objects.count(), 0)

    def test_invented_number_is_reported_but_answer_is_kept(self):
        self.fake.text = "Your KAST was 99% in 77 rounds. You played 2400 rounds."
        r = self.c.post(self.url, {"lang": "en"}, format="json").json()
        self.assertEqual(r["ungrounded"], ["99", "77", "2400"])
        self.assertEqual(self.c.post(self.url, {"lang": "en"}, format="json").json()["ungrounded"], ["99", "77", "2400"])  # also on the cached path

    def test_chat_discards_accusations_and_flags_numbers(self):
        for i in range(3):
            m = make_match(self.u, f"1-rc{i}.dem", (13, 5, 1))
            PlayerMatchStat.objects.filter(match=m, steamid=STEAM).update(kast_pct=40.0, rounds=24)
            MatchPositions.objects.create(match=m, data={"rounds": {}, "utility": {}})
        self.fake.text = "He is a hacker."
        r = self.c.post("/api/v1/ai/chat", {"message": "How am I doing?"}, format="json")
        self.assertEqual((r.status_code, r.json().get("code")), (400, "ai_unsafe"))
        self.fake.text = "You improved by 500 points."
        r = self.c.post("/api/v1/ai/chat", {"message": "How am I doing?"}, format="json").json()
        self.assertEqual(r["ungrounded"], ["500"])
