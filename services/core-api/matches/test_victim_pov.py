from types import SimpleNamespace

from django.test import SimpleTestCase

from . import pricing
from .clips import _victim_views


class VictimViewTests(SimpleTestCase):
    def test_views_follow_my_enemy_kills_inside_the_clip(self):
        def kill(tick, attacker, victim, teams=("a", "b")):
            return {"tick": tick, "attacker": attacker, "victim": victim, "attacker_team": teams[0], "victim_team": teams[1]}

        players = [SimpleNamespace(steamid="v1", name="one"), SimpleNamespace(steamid="v2", name="two")]
        match = SimpleNamespace(tickrate=64, players=SimpleNamespace(all=lambda: players),
                                kills=[kill(900, "me", "v2"), kill(500, "me", "v1"), kill(600, "me", "v1", ("a", "a")),
                                       kill(700, "other", "v1"), kill(5000, "me", "v1")])
        views = _victim_views(match, "me", [[300, 1000]])
        self.assertEqual([(v["player"], v["tick"], v["start"], v["end"]) for v in views], [("one", 500, 308, 548), ("two", 900, 708, 948)])

    def test_old_clips_keep_their_key(self):
        plain = pricing.normalize({})
        without = {k: v for k, v in plain.items() if k != "victim_pov"}
        self.assertEqual(pricing.key(plain), pricing.key(without))
        self.assertNotEqual(pricing.key(plain), pricing.key(pricing.normalize({"victim_pov": True})))
        self.assertEqual(pricing.cost("moment", pricing.normalize({"victim_pov": True})) - pricing.cost("moment", plain), 2)
