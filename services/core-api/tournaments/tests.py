import random

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import Notification, User

from .bracket import first_round, seed_order, size_for
from .models import Fixture, Tournament


class BracketMaths(SimpleTestCase):
    def test_sizes_and_seed_order(self):
        self.assertEqual([size_for(n) for n in (4, 5, 8, 9, 64)], [4, 8, 8, 16, 64])
        self.assertEqual(seed_order(8), [1, 8, 4, 5, 2, 7, 3, 6])
        self.assertEqual(seed_order(4), [1, 4, 2, 3])

    def test_byes_go_to_top_seeds_and_never_meet(self):
        for n in range(4, 65):
            pairs = first_round(list(range(n)), random.Random(n))
            self.assertEqual(sum(p is not None for _, _, a, b in pairs for p in (a, b)), n)
            self.assertFalse(any(a is None and b is None for _, _, a, b in pairs), n)
            byes = [min(sa, sb) for sa, sb, a, b in pairs if a is None or b is None]
            self.assertEqual(sorted(byes), list(range(1, size_for(n) - n + 1)), n)  # exactly seeds 1..byes sit out


def client(u):
    c = APIClient()
    c.force_authenticate(u)
    return c


class TournamentFlow(TestCase):
    def setUp(self):
        self.users = [User.objects.create_user(f"p{i}", email=f"p{i}@example.com", password="x" * 12) for i in range(6)]
        self.org = self.users[0]
        self.c = client(self.org)

    def create(self, **kw):
        r = self.c.post("/api/v1/tournaments", {"name": "Spring Cup", "max_players": 8, **kw}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def join_all(self, tid, n):
        for u in self.users[1:n]:
            self.assertEqual(client(u).post(f"/api/v1/tournaments/{tid}/join").status_code, 201)

    def test_validation_and_limits(self):
        self.assertEqual(self.c.post("/api/v1/tournaments", {"name": "ab"}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/tournaments", {"name": "Good name", "max_players": 2}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/tournaments", {"name": "Good name", "max_players": "x"}, format="json").status_code, 400)
        for _ in range(3):
            self.create()
        r = self.c.post("/api/v1/tournaments", {"name": "One too many"}, format="json")
        self.assertEqual((r.status_code, r.json()["code"]), (400, "limit"))

    def test_join_leave_full_and_start_rules(self):
        tid = self.create(max_players=4)
        self.assertEqual(self.c.post(f"/api/v1/tournaments/{tid}/start").status_code, 400)  # organiser alone: too few
        self.join_all(tid, 4)
        self.assertEqual(client(self.users[4]).post(f"/api/v1/tournaments/{tid}/join").status_code, 400)  # full
        self.assertEqual(client(self.users[1]).post(f"/api/v1/tournaments/{tid}/join").status_code, 400)  # already in
        self.assertEqual(client(self.users[1]).delete(f"/api/v1/tournaments/{tid}/join").status_code, 200)
        self.assertEqual(client(self.users[4]).post(f"/api/v1/tournaments/{tid}/join").status_code, 201)
        self.assertEqual(client(self.users[1]).post(f"/api/v1/tournaments/{tid}/start").status_code, 403)  # not the organiser
        self.assertEqual(self.c.post(f"/api/v1/tournaments/{tid}/start").status_code, 200)
        self.assertEqual(client(self.users[5]).post(f"/api/v1/tournaments/{tid}/join").status_code, 400)  # closed
        self.assertEqual(client(self.users[2]).delete(f"/api/v1/tournaments/{tid}/join").status_code, 400)  # cannot leave

    def test_full_bracket_with_byes_to_a_champion(self):
        tid = self.create()
        self.join_all(tid, 6)  # six players in a bracket of eight: two byes
        d = self.c.post(f"/api/v1/tournaments/{tid}/start").json()
        self.assertEqual([len(r["fixtures"]) for r in d["rounds"]], [4, 2, 1])
        self.assertEqual(sum(f["bye"] for f in d["rounds"][0]["fixtures"]), 2)
        self.assertEqual(sorted(e["seed"] for e in d["entries"]), [1, 2, 3, 4, 5, 6])
        self.assertEqual(Notification.objects.filter(kind="tournament_start").count(), 6)
        # byes already advanced their player into round 2
        self.assertEqual(sum(1 for f in d["rounds"][1]["fixtures"] for p in (f["a"], f["b"]) if p), 2)

        def play(round_no):
            cur = self.c.get(f"/api/v1/tournaments/{tid}").json()
            for f in [x for x in cur["rounds"][round_no - 1]["fixtures"] if x["a"] and x["b"] and not x["winner"]]:
                r = self.c.post(f"/api/v1/tournaments/{tid}/fixtures/{f['id']}/result", {"winner": f["a"]["id"]}, format="json")
                self.assertEqual(r.status_code, 200, r.content)

        # a result on a match whose players are not both known is refused
        waiting = Fixture.objects.filter(tournament_id=tid, round=3).get()
        self.assertEqual(self.c.post(f"/api/v1/tournaments/{tid}/fixtures/{waiting.id}/result", {"winner": 1}, format="json").status_code, 400)
        play(1)
        play(2)
        play(3)
        final = self.c.get(f"/api/v1/tournaments/{tid}").json()
        self.assertEqual(final["status"], "finished")
        self.assertIsNotNone(final["champion"])
        self.assertEqual(Notification.objects.filter(kind="tournament_end").count(), 6)
        self.assertEqual(self.c.post(f"/api/v1/tournaments/{tid}/cancel").status_code, 400)

    def test_result_rules(self):
        tid = self.create(max_players=4)
        self.join_all(tid, 4)
        d = self.c.post(f"/api/v1/tournaments/{tid}/start").json()
        f = d["rounds"][0]["fixtures"][0]
        url = f"/api/v1/tournaments/{tid}/fixtures/{f['id']}/result"
        self.assertEqual(client(self.users[1]).post(url, {"winner": f["a"]["id"]}, format="json").status_code, 403)
        self.assertEqual(self.c.post(url, {"winner": 99999}, format="json").status_code, 400)
        self.assertEqual(self.c.post(url, {}, format="json").status_code, 400)
        self.assertEqual(self.c.post(url, {"winner": f["b"]["id"]}, format="json").status_code, 200)
        self.assertEqual(self.c.post(url, {"winner": f["a"]["id"]}, format="json").status_code, 400)  # already decided

    def test_cancel_and_listing(self):
        tid = self.create()
        self.assertEqual(len(self.c.get("/api/v1/tournaments").json()), 1)
        self.assertEqual(len(client(self.users[3]).get("/api/v1/tournaments?mine=1").json()), 0)
        self.assertEqual(client(self.users[1]).post(f"/api/v1/tournaments/{tid}/cancel").status_code, 403)
        self.assertEqual(self.c.post(f"/api/v1/tournaments/{tid}/cancel").json()["status"], "cancelled")
        self.assertEqual(self.c.get("/api/v1/tournaments").json(), [])
        self.assertEqual(APIClient().get("/api/v1/tournaments").status_code, 401)
        self.assertEqual(Tournament.objects.get().status, "cancelled")
