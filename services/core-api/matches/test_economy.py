from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import User

from . import economy
from .models import MatchPositions
from .test_analytics import STEAM, make_match


def side(equip, bank=1000, spent=None, players=5):
    return {"players": players, "equip": equip, "bank": bank, "spent": equip if spent is None else spent}


class BuyTypes(SimpleTestCase):
    def test_classification(self):
        self.assertEqual(economy.buy_type(1, 5, 2400), "pistol")
        self.assertEqual(economy.buy_type(13, 5, 15000), "pistol")
        self.assertEqual(economy.buy_type(2, 5, 1300), "eco")
        self.assertEqual(economy.buy_type(3, 5, 9000), "force")
        self.assertEqual(economy.buy_type(4, 5, 15250), "full")
        self.assertEqual(economy.buy_type(4, 0, 0), "eco")

    def test_record_and_upsets(self):
        eco = [{"round": 1, "T": side(2400), "CT": side(1950)},
               {"round": 2, "T": side(15250), "CT": side(1300)},
               {"round": 3, "T": side(20000), "CT": side(9000)},   # CT force-buy beats a full buy -> upset
               {"round": 4, "T": side(15000), "CT": side(15500)}]
        out = economy.analyse(eco, {1: "T", 2: "T", 3: "CT", 4: "CT"})
        self.assertEqual(out["record"]["T"]["pistol"], {"rounds": 1, "won": 1})
        self.assertEqual(out["record"]["CT"]["eco"], {"rounds": 1, "won": 0})
        self.assertEqual(out["record"]["CT"]["force"], {"rounds": 1, "won": 1})
        self.assertEqual(out["record"]["T"]["full"], {"rounds": 3, "won": 1})
        self.assertEqual(out["upsets"], [3])
        self.assertEqual(out["rounds"][1]["T"]["start_money"], 1000 + 15250)


class EconomyApi(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("ec", email="ec@example.com", password="x" * 12, steam_id=STEAM)
        self.m = make_match(self.u, "1-ec.dem", (13, 5, 1))
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def test_returns_analysis_when_recorded(self):
        w = {r.number: r.winner for r in self.m.rounds.all()}
        n = min(w) if w else 1
        MatchPositions.objects.create(match=self.m, data={"economy": [{"round": 2, "T": side(15000), "CT": side(1000)}]})
        r = self.c.get(f"/api/v1/matches/{self.m.id}/economy")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["rounds"][0]["CT"]["type"], "eco")
        self.assertEqual(r.json()["thresholds"]["full_from"], economy.FULL_FROM)

    def test_missing_data_is_a_clear_404_and_other_users_cannot_see_it(self):
        self.assertEqual(self.c.get(f"/api/v1/matches/{self.m.id}/economy").status_code, 404)
        other = User.objects.create_user("ec2", email="ec2@example.com", password="x" * 12)
        c2 = APIClient()
        c2.force_authenticate(other)
        MatchPositions.objects.create(match=self.m, data={"economy": [{"round": 1, "T": side(1), "CT": side(1)}]})
        self.assertEqual(c2.get(f"/api/v1/matches/{self.m.id}/economy").status_code, 404)
