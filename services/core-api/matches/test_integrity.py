from types import SimpleNamespace as NS

from django.test import TestCase

from . import integrity


def player(**kw):
    base = dict(name="p", steamid="1", rounds=24, kills=15, deaths=15, headshot_kills=6, rating=1.0, adr=75.0)
    return NS(**{**base, **kw})


def match(**kw):
    base = dict(teams=[{"players": list("abcde"), "score": 13}, {"players": list("fghij"), "score": 11}],
                rounds_played=24, provenance={}, warnings=[], review_status="none", verification="verified", risk_score=0)
    return NS(**{**base, **kw})


def codes(m, ps):
    return {f["code"] for f in integrity.assess(m, ps)[1]}


class IntegrityTests(TestCase):
    def test_a_normal_match_scores_zero(self):
        self.assertEqual(integrity.assess(match(), [player(), player(steamid="2")]), (0, []))

    def test_rules_fire_on_their_conditions(self):
        self.assertIn("roster", codes(match(teams=[{"players": list("abcde"), "score": 13}]), []))
        self.assertIn("score_mismatch", codes(match(rounds_played=30), []))
        self.assertIn("unfinished", codes(match(teams=[{"players": list("abcde"), "score": 8}, {"players": list("fghij"), "score": 6}], rounds_played=14), []))
        self.assertIn("kill_death_mismatch", codes(match(), [player(kills=30, deaths=10)]))
        self.assertIn("impossible_stats", codes(match(), [player(deaths=40)]))
        self.assertIn("extreme_hs", codes(match(), [player(kills=20, headshot_kills=19)]))
        self.assertIn("extreme_performance", codes(match(), [player(rating=2.5)]))
        self.assertIn("stats_disagree_with_source", codes(match(provenance={"faceit_check": {"diff": 9}}), []))
        self.assertIn("parser_warnings", codes(match(warnings=["x"]), []))
        self.assertNotIn("parser_warnings", codes(match(warnings=["dropped 1 pre-live round(s) before begin_new_match"]), []))

    def test_small_source_differences_are_not_flagged(self):
        self.assertNotIn("stats_disagree_with_source", codes(match(provenance={"faceit_check": {"diff": 1}}), []))

    def test_score_is_capped(self):
        m = match(rounds_played=30, warnings=["w"], provenance={"faceit_check": {"diff": 9}},
                  teams=[{"players": list("abcde"), "score": 13}])
        self.assertLessEqual(integrity.assess(m, [player(deaths=99, kills=2, rating=3.0)])[0], integrity.MAX_SCORE)

    def test_leaderboard_policy(self):
        ok = match(risk_score=10)
        self.assertTrue(integrity.leaderboard_eligible(ok))
        self.assertFalse(integrity.leaderboard_eligible(match(verification="unverified")))  # not fraud, just not ranked
        self.assertFalse(integrity.leaderboard_eligible(match(risk_score=60)))
        self.assertTrue(integrity.leaderboard_eligible(match(risk_score=60, review_status="cleared")))  # reviewer overrides
        self.assertFalse(integrity.leaderboard_eligible(match(review_status="flagged", risk_score=0)))
