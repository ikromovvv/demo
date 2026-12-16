import random

from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import Notification, User

from .bracket import first_round, round_robin, seed_order, size_for, standings
from .models import Entry, Fixture, Tournament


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


class Formats(TestCase):
    """Whole tournaments played out with random results, checked by what must be true at the end."""

    def play(self, fmt, n, seed):
        rng = random.Random(seed)
        users = [User.objects.create_user(f"{fmt}{n}_{seed}_{i}", email=f"{fmt}{n}_{seed}_{i}@x.test") for i in range(n)]
        t = Tournament.objects.create(owner=users[0], name="Cup", max_players=64, format=fmt)
        for u in users:
            Entry.objects.create(tournament=t, user=u)
        c = client(users[0])
        r = c.post(f"/api/v1/tournaments/{t.id}/start")
        self.assertEqual(r.status_code, 200, r.content)
        losses = {u.pk: 0 for u in users}
        played = 0
        while True:
            open_ = [f for f in Fixture.objects.filter(tournament=t, winner__isnull=True) if f.player_a_id and f.player_b_id]
            if not open_:
                break
            f = rng.choice(open_)
            winner = rng.choice([f.player_a_id, f.player_b_id])
            r = c.post(f"/api/v1/tournaments/{t.id}/fixtures/{f.id}/result", {"winner": winner}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
            losses[f.player_a_id + f.player_b_id - winner] += 1
            played += 1
        t.refresh_from_db()
        self.assertEqual(t.status, "finished", (fmt, n, seed))
        self.assertIsNotNone(t.champion_id)
        return t, losses, played, r.json()

    def test_double_elimination_needs_two_defeats_to_go_out(self):
        for n in (4, 5, 6, 7, 8, 9, 11, 16, 17):
            for seed in range(3):
                t, losses, played, _ = self.play("double", n, seed)
                self.assertLessEqual(losses[t.champion_id], 1, (n, seed))
                self.assertEqual([v for p, v in losses.items() if p != t.champion_id], [2] * (n - 1), (n, seed))
                self.assertIn(played, (2 * n - 2, 2 * n - 1), (n, seed))

    def test_bracket_reset_only_when_the_winners_champion_loses_the_first_final(self):
        seen = set()
        for seed in range(12):
            t, losses, _, _ = self.play("double", 4, 100 + seed)
            finals = list(Fixture.objects.filter(tournament=t, stage="final").order_by("round"))
            reset = len(finals) == 2
            self.assertEqual(reset, finals[0].winner_id == finals[0].player_b_id)
            self.assertEqual(t.champion_id, finals[-1].winner_id)
            seen.add(reset)
        self.assertEqual(seen, {True, False})

    def test_groups_then_playoff(self):
        for n, groups in ((6, 2), (7, 2), (11, 2), (12, 4), (23, 4), (24, 8)):
            t, _, played, body = self.play("groups", n, n)
            self.assertEqual(len(body["standings"]), groups, n)
            sizes = [len(g["rows"]) for g in body["standings"]]
            self.assertEqual(sum(sizes), n)
            self.assertLessEqual(max(sizes) - min(sizes), 1)
            self.assertEqual(played, sum(s * (s - 1) // 2 for s in sizes) + 2 * groups - 1, n)
            qualified = {row["id"] for g in body["standings"] for row in g["rows"][:2]}
            first = Fixture.objects.filter(tournament=t, stage="playoff", round=1)
            self.assertEqual({p for f in first for p in (f.player_a_id, f.player_b_id)}, qualified)
            for g in body["standings"]:  # the two from one group cannot meet before the final
                two = [g["rows"][0]["id"], g["rows"][1]["id"]]
                halves = {f.slot < first.count() / 2 for f in first for p in (f.player_a_id, f.player_b_id) if p in two}
                self.assertEqual(len(halves), 2, n)

    def test_format_rules(self):
        owner = User.objects.create_user("o", password="x" * 12)
        c = client(owner)
        self.assertEqual(c.post("/api/v1/tournaments", {"name": "Cup one", "format": "swiss"}, format="json").status_code, 400)
        self.assertEqual(c.post("/api/v1/tournaments", {"name": "Cup one", "format": "groups", "max_players": 4}, format="json").status_code, 400)
        r = c.post("/api/v1/tournaments", {"name": "Cup one", "format": "groups", "max_players": 8}, format="json")
        self.assertEqual((r.status_code, r.json()["format"]), (201, "groups"))
        for i in range(4):
            client(User.objects.create_user(f"g{i}", email=f"g{i}@x.test", password="x" * 12)).post(f"/api/v1/tournaments/{r.json()['id']}/join")
        r = c.post(f"/api/v1/tournaments/{r.json()['id']}/start")
        self.assertEqual((r.status_code, r.json()["code"]), (400, "too_few"))


class Standings(SimpleTestCase):
    def test_round_robin_and_tie_breaks(self):
        for n in range(3, 9):
            rounds = round_robin(list(range(n)))
            pairs = [frozenset(p) for r in rounds for p in r]
            self.assertEqual(len(set(pairs)), n * (n - 1) // 2, n)
            self.assertEqual(len(pairs), len(set(pairs)), n)
            self.assertTrue(all(len({x for p in r for x in p}) == 2 * len(r) for r in rounds), n)
        # 1 and 2 both have two wins; 2 beat 1. 3 and 4 both have one; 4 beat 3.
        results = [(2, 1), (1, 3), (1, 4), (2, 3), (4, 3)]
        self.assertEqual([p for p, _, _ in standings([1, 2, 3, 4], results, {})], [2, 1, 4, 3])


class Undo(TestCase):
    def make(self, fmt, n):
        users = [User.objects.create_user(f"u{fmt}{n}_{i}", email=f"u{fmt}{n}_{i}@x.test") for i in range(n)]
        t = Tournament.objects.create(owner=users[0], name="Cup", max_players=64, format=fmt)
        for u in users:
            Entry.objects.create(tournament=t, user=u)
        c = client(users[0])
        self.assertEqual(c.post(f"/api/v1/tournaments/{t.id}/start").status_code, 200)
        return t, c, users

    def open_fixtures(self, t):
        return [f for f in Fixture.objects.filter(tournament=t, winner__isnull=True).order_by("id") if f.player_a_id and f.player_b_id]

    def win(self, t, c, f, winner=None):
        r = c.post(f"/api/v1/tournaments/{t.id}/fixtures/{f.id}/result", {"winner": winner or f.player_a_id}, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def undo(self, t, c, f):
        return c.delete(f"/api/v1/tournaments/{t.id}/fixtures/{f.id}/result")

    def state(self, t):
        t.refresh_from_db()
        return t.status, t.champion_id, sorted((f.stage, f.group, f.round, f.slot, f.player_a_id or 0, f.player_b_id or 0, f.winner_id or 0)
                                               for f in Fixture.objects.filter(tournament=t))

    def test_taking_back_the_latest_result_restores_the_previous_state(self):
        for fmt, n in (("single", 5), ("double", 6), ("double", 8), ("groups", 7)):
            t, c, _ = self.make(fmt, n)
            rng = random.Random(n)
            while self.open_fixtures(t):
                before = self.state(t)
                f = rng.choice(self.open_fixtures(t))
                place = (f.stage, f.group, f.round, f.slot)
                winner = rng.choice([f.player_a_id, f.player_b_id])
                self.win(t, c, f, winner)
                last = Fixture.objects.get(tournament=t, stage=place[0], group=place[1], round=place[2], slot=place[3])
                self.assertEqual(self.undo(t, c, last).status_code, 200, (fmt, n, place))
                self.assertEqual(self.state(t), before, (fmt, n, place))
                self.win(t, c, self.open_fixtures(t)[[(x.stage, x.group, x.round, x.slot) for x in self.open_fixtures(t)].index(place)], winner)
            self.assertEqual(self.state(t)[0], "finished")

    def test_refuses_when_later_matches_stand_on_it(self):
        t, c, _ = self.make("single", 4)
        semi_a, semi_b = self.open_fixtures(t)
        self.win(t, c, semi_a)
        self.win(t, c, semi_b)
        self.win(t, c, self.open_fixtures(t)[0])
        before = self.state(t)
        semi = Fixture.objects.get(tournament=t, round=1, slot=0)
        r = self.undo(t, c, semi)
        self.assertEqual((r.status_code, r.json()["code"]), (400, "depends"))
        self.assertEqual(self.state(t), before)  # nothing changed
        self.assertEqual(self.undo(t, c, Fixture.objects.get(tournament=t, round=2, slot=0)).status_code, 200)
        self.assertEqual(self.state(t)[:2], ("running", None))
        self.assertEqual(self.undo(t, c, Fixture.objects.get(tournament=t, round=1, slot=0)).status_code, 200)

    def test_only_the_organiser_and_only_real_results(self):
        t, c, users = self.make("single", 5)
        bye = Fixture.objects.filter(tournament=t, bye=True).first()
        self.assertEqual(self.undo(t, c, bye).status_code, 400)
        f = self.open_fixtures(t)[0]
        self.assertEqual(self.undo(t, c, f).status_code, 400)
        self.win(t, c, f)
        f = Fixture.objects.get(tournament=t, stage=f.stage, round=f.round, slot=f.slot)
        self.assertEqual(self.undo(t, client(users[1]), f).status_code, 403)
