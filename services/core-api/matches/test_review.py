from concurrent.futures import ThreadPoolExecutor
from threading import Event

from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient

from accounts.models import Notification, User

from .models import Appeal, AuditLog, Match
from .test_analytics import STEAM, make_match


def client(u=None):
    c = APIClient()
    if u:
        c.force_authenticate(u)
    return c


class ReviewFlow(TestCase):
    def setUp(self):
        self.p = User.objects.create_user("pl", email="pl@example.com", password="x" * 12, steam_id=STEAM)
        self.other = User.objects.create_user("ot", email="ot@example.com", password="x" * 12, steam_id="76561198000000099")
        self.staff = User.objects.create_user("st", email="st@example.com", password="x" * 12, is_staff=True)
        self.m = make_match(self.p, "1-rv.dem", (13, 5, 1))
        self.cp, self.cs = client(self.p), client(self.staff)

    def hold(self, **kw):
        Match.objects.filter(pk=self.m.pk).update(verification="verified", risk_score=55, review_status="none", **kw)

    def appeal(self, text="I played this match legitimately, please check."):
        return self.cp.post(f"/api/v1/matches/{self.m.id}/appeal", {"message": text}, format="json")

    def test_status_is_shown_to_the_player_without_flag_details(self):
        Match.objects.filter(pk=self.m.pk).update(verification="verified", risk_score=5, review_status="none")
        self.assertEqual(self.cp.get(f"/api/v1/matches/{self.m.id}/integrity").json()["status"], "ok")
        self.hold(risk_flags=[{"code": "extreme_hs", "weight": 30, "detail": "x"}])
        r = self.cp.get(f"/api/v1/matches/{self.m.id}/integrity").json()
        self.assertEqual((r["status"], r["can_appeal"]), ("held", True))
        self.assertNotIn("extreme_hs", str(r))
        Match.objects.filter(pk=self.m.pk).update(review_status="flagged")
        self.assertEqual(self.cp.get(f"/api/v1/matches/{self.m.id}/integrity").json()["status"], "flagged")

    def test_unverified_matches_have_nothing_to_appeal(self):
        Match.objects.filter(pk=self.m.pk).update(verification="unverified", risk_score=80, review_status="none")
        r = self.appeal()
        self.assertEqual((r.status_code, r.json()["code"]), (400, "nothing_to_appeal"))

    def test_only_players_in_the_match_can_see_or_appeal(self):
        self.hold()
        c = client(self.other)
        self.assertEqual(c.get(f"/api/v1/matches/{self.m.id}/integrity").status_code, 404)  # not even visible to non-owners
        self.assertEqual(c.post(f"/api/v1/matches/{self.m.id}/appeal", {"message": "not my match but let me in"}, format="json").status_code, 404)

    def test_appeal_rules_one_open_limit_and_message_length(self):
        self.hold()
        self.assertEqual(self.appeal("short").status_code, 400)
        self.assertEqual(self.appeal().status_code, 201)
        self.assertEqual(self.appeal().json()["code"], "already_open")
        self.assertTrue(AuditLog.objects.filter(action="appeal:opened", match=self.m).exists())
        Appeal.objects.update(status="rejected")
        self.assertEqual(self.appeal().status_code, 201)
        Appeal.objects.update(status="rejected")
        self.assertEqual(self.appeal().status_code, 201)
        Appeal.objects.update(status="rejected")
        self.assertEqual(self.appeal().json()["code"], "limit")

    def test_staff_accepts_an_appeal_and_the_match_is_cleared_with_notice_and_audit(self):
        self.hold()
        aid = self.appeal().json()["id"]
        q = self.cs.get("/api/v1/staff/review").json()
        self.assertEqual((len(q["appeals"]), q["appeals"][0]["user"], q["appeals"][0]["match"]["risk_score"]), (1, "pl", 55))
        self.assertEqual(self.cs.post(f"/api/v1/staff/appeals/{aid}/decide", {"decision": "accept"}, format="json").status_code, 400)  # note needed
        r = self.cs.post(f"/api/v1/staff/appeals/{aid}/decide", {"decision": "accept", "note": "Stats match the FACEIT record."}, format="json")
        self.assertEqual(r.json()["status"], "accepted")
        self.m.refresh_from_db()
        self.assertEqual(self.m.review_status, "cleared")
        self.assertTrue(Notification.objects.filter(user=self.p, kind="appeal_accepted").exists())
        self.assertTrue(AuditLog.objects.filter(action="appeal:accepted", actor=self.staff).exists())
        self.assertEqual(self.cs.post(f"/api/v1/staff/appeals/{aid}/decide", {"decision": "reject", "note": "again please"}, format="json").status_code, 400)
        mine = self.cp.get(f"/api/v1/matches/{self.m.id}/integrity").json()
        self.assertEqual((mine["status"], mine["appeals"][0]["decision_note"]), ("ok", "Stats match the FACEIT record."))

    def test_rejection_leaves_the_match_as_it_was_and_tells_the_player(self):
        self.hold()
        aid = self.appeal().json()["id"]
        self.cs.post(f"/api/v1/staff/appeals/{aid}/decide", {"decision": "reject", "note": "Flags still unexplained."}, format="json")
        self.m.refresh_from_db()
        self.assertEqual(self.m.review_status, "none")
        self.assertTrue(Notification.objects.filter(user=self.p, kind="appeal_rejected").exists())
        self.assertEqual(self.cp.get(f"/api/v1/matches/{self.m.id}/integrity").json()["status"], "held")

    def test_staff_can_review_matches_directly_and_it_is_audited(self):
        self.hold()
        url = f"/api/v1/staff/matches/{self.m.id}/review"
        self.assertEqual(self.cs.post(url, {"status": "flagged"}, format="json").status_code, 400)
        self.assertEqual(self.cs.post(url, {"status": "banned", "note": "nope nope"}, format="json").status_code, 400)
        self.assertEqual(self.cs.post(url, {"status": "flagged", "note": "Aim data inconsistent."}, format="json").status_code, 200)
        self.m.refresh_from_db()
        self.assertEqual(self.m.review_status, "flagged")
        log = AuditLog.objects.get(action="review:flagged")
        self.assertEqual((log.actor, log.detail["note"]), (self.staff, "Aim data inconsistent."))

    def test_queue_lists_unreviewed_risky_matches_and_is_staff_only(self):
        Match.objects.filter(pk=self.m.pk).update(risk_score=70, review_status="none")
        self.assertEqual([m["id"] for m in self.cs.get("/api/v1/staff/review").json()["unreviewed"]], [self.m.id])
        Match.objects.filter(pk=self.m.pk).update(review_status="cleared")
        self.assertEqual(self.cs.get("/api/v1/staff/review").json()["unreviewed"], [])
        for c in (self.cp, client()):
            self.assertIn(c.get("/api/v1/staff/review").status_code, (401, 403))
        self.assertEqual(self.cp.post("/api/v1/staff/appeals/1/decide", {"decision": "accept", "note": "xxxxxx"}, format="json").status_code, 403)


class ConcurrentAppealTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_clearance_committed_while_waiting_prevents_stale_appeal(self):
        player = User.objects.create_user("player", steam_id=STEAM, email="player@example.test")
        match = make_match(player, "appeal-race.dem", (13, 5, 1))
        Match.objects.filter(pk=match.pk).update(verification="verified", risk_score=55, review_status="none")
        locking = Event()

        def submit():
            def observe(execute, sql, params, many, context):
                if "FOR UPDATE" in sql and Match._meta.db_table in sql:
                    locking.set()
                return execute(sql, params, many, context)

            try:
                with connection.execute_wrapper(observe):
                    return client(player).post(
                        f"/api/v1/matches/{match.pk}/appeal",
                        {"message": "Please review this result."}, format="json",
                    )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                Match.objects.filter(pk=match.pk).update(review_status="cleared")
                pending = pool.submit(submit)
                self.assertTrue(locking.wait(10))
            response = pending.result(timeout=10)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "nothing_to_appeal")
        self.assertFalse(Appeal.objects.filter(match=match).exists())
        self.assertFalse(AuditLog.objects.filter(match=match, action="appeal:opened").exists())
