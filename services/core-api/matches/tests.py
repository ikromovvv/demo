import hashlib
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from kombu.exceptions import OperationalError
from rest_framework.test import APIClient

from accounts.models import User
from demolens_parser.pipeline import analyze
from demolens_parser.schema import CT, T, Kill, MatchData, Player, Round

from .models import Demo, Highlight, Match

TMP_MEDIA = tempfile.mkdtemp()
DEMO_BYTES = b"PBDEMS2\x00" + b"fake-cs2-demo-body" * 50


def fake_result(path):
    ts, cts = ["a1", "a2"], ["b1", "b2"]
    m = MatchData(
        "de_inferno", 64.0, [Player(s, s.upper()) for s in ts + cts],
        [Round(1, 100, 900, T, "ct_killed", ts, cts)],
        [Kill(200, 1, "b1", CT, "a1", T, headshot=True), Kill(300, 1, "b2", CT, "a1", T)],
        [],
    )
    out = analyze(m)
    with open(path, "rb") as f:
        out["provenance"] = {"sha256": hashlib.sha256(f.read()).hexdigest(), "parser_version": "0.1.0"}
    return out


@override_settings(MEDIA_ROOT=TMP_MEDIA, REST_FRAMEWORK={
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
})
class DemoFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def client_for(self, username, steam_id=None):
        c = APIClient()
        r = c.post("/api/v1/auth/register", {"username": username, "email": f"{username}@example.test",
                                              "password": "a-long-test-password-1"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        if steam_id:
            User.objects.filter(username=username).update(steam_id=steam_id)
        c.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")
        return c

    def upload(self, c, data=DEMO_BYTES, name="match.dem"):
        with self.captureOnCommitCallbacks(execute=True):
            return c.post("/api/v1/demos/upload", {"file": SimpleUploadedFile(name, data)}, format="multipart")

    @mock.patch("matches.tasks.run_parser", side_effect=fake_result)
    def test_upload_parse_and_read_match(self, _):
        c = self.client_for("alice", steam_id="a1")
        r = self.upload(c)
        self.assertEqual(r.status_code, 201, r.content)
        demo = Demo.objects.get()
        self.assertEqual(demo.status, Demo.Status.ANALYZED)
        self.assertEqual(demo.sha256, hashlib.sha256(DEMO_BYTES).hexdigest())

        match = Match.objects.get()
        self.assertEqual(match.verification, "unverified")  # manual upload: integrity, not provenance
        d = c.get(f"/api/v1/matches/{match.id}").json()
        self.assertEqual(d["map_name"], "de_inferno")
        a1 = next(p for p in d["players"] if p["steamid"] == "a1")
        self.assertEqual((a1["kills"], a1["hs_pct"], a1["is_me"]), (2, 50.0, True))
        self.assertTrue(any(h["type"] == "multi_kill" for h in d["highlights"]))

        stats = c.get("/api/v1/me/stats").json()
        self.assertTrue(stats["available"])
        self.assertEqual(stats["matches"], 1)

    @mock.patch("matches.tasks.run_parser", side_effect=fake_result)
    def test_duplicate_upload_is_deduped_and_shared(self, parser):
        alice, bob = self.client_for("alice"), self.client_for("bob")
        self.assertEqual(self.upload(alice).status_code, 201)
        r = self.upload(bob, name="renamed.dem")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Demo.objects.count(), 1)
        self.assertEqual(parser.call_count, 1)  # parsed once
        self.assertEqual(len(bob.get("/api/v1/matches").json()["results"]), 1)

    def test_upload_recovers_after_broker_dispatch_fails(self):
        from .tasks import process_demo, recover_parses

        client = self.client_for("alice")
        with mock.patch.object(process_demo, "delay", side_effect=OperationalError("broker unavailable")):
            self.assertEqual(self.upload(client).status_code, 201)
        demo = Demo.objects.get()
        self.assertEqual(demo.status, Demo.Status.DOWNLOADED)
        self.assertEqual(recover_parses(), 0)

        Demo.objects.filter(pk=demo.pk).update(created_at=timezone.now() - timedelta(minutes=2))
        with mock.patch("matches.tasks.run_parser", side_effect=fake_result), mock.patch.object(
            process_demo, "apply_async", side_effect=lambda args, **kwargs: process_demo(*args),
        ) as dispatch:
            self.assertEqual(recover_parses(), 1)
            dispatch.assert_called_once_with(args=(demo.pk, 0), expires=60)
        demo.refresh_from_db()
        self.assertEqual(demo.status, Demo.Status.ANALYZED)
        self.assertEqual(demo.attempts, 1)

    @mock.patch("matches.tasks.run_parser", side_effect=fake_result)
    def test_users_cannot_see_others_matches(self, _):
        alice, eve = self.client_for("alice"), self.client_for("eve")
        self.upload(alice)
        mid = Match.objects.get().id
        self.assertEqual(eve.get(f"/api/v1/matches/{mid}").status_code, 404)
        self.assertEqual(eve.get("/api/v1/matches").json()["results"], [])

    def test_rejects_non_cs2_files(self):
        c = self.client_for("alice")
        self.assertEqual(self.upload(c, data=b"HL2DEMO\x00old-csgo").status_code, 400)
        self.assertEqual(self.upload(c, name="x.txt").status_code, 400)
        self.assertEqual(Demo.objects.count(), 0)

    @mock.patch("matches.tasks.run_parser", side_effect=RuntimeError("corrupt demo"))
    def test_parser_failure_is_visible_and_retryable(self, _):
        c = self.client_for("alice")
        r = self.upload(c)
        demo = Demo.objects.get()
        self.assertEqual(demo.status, Demo.Status.FAILED)
        self.assertIn("corrupt demo", demo.error)
        with mock.patch("matches.tasks.run_parser", side_effect=fake_result):
            r = c.post(f"/api/v1/demos/{demo.id}/reprocess")
        self.assertEqual(r.json()["status"], "analyzed")
        self.assertEqual(Demo.objects.get().attempts, 2)

    @mock.patch("matches.tasks.run_parser", side_effect=fake_result)
    def test_reprocess_keeps_match_id(self, _):
        from .tasks import save_result
        c = self.client_for("alice")
        self.upload(c)
        demo, before = Demo.objects.get(), Match.objects.get()
        save_result(demo, fake_result(demo.file.path))
        after = Match.objects.get()
        self.assertEqual(before.id, after.id)  # shared links keep working
        self.assertEqual(after.players.count(), 4)
        self.assertEqual(after.teams[0]["score"] + after.teams[1]["score"], 1)

    @mock.patch("matches.tasks.run_parser", side_effect=fake_result)
    def test_highlight_feedback(self, _):
        c = self.client_for("alice")
        self.upload(c)
        h = Highlight.objects.first()
        r = c.patch(f"/api/v1/highlights/{h.id}", {"feedback": "wrong", "type": "ace"}, format="json")
        self.assertEqual(r.status_code, 200)
        h.refresh_from_db()
        self.assertEqual(h.feedback, "wrong")
        self.assertNotEqual(h.type, "ace")  # only feedback is writable

    def test_auth_required_and_weak_password_rejected(self):
        self.assertEqual(APIClient().get("/api/v1/matches").status_code, 401)
        r = APIClient().post("/api/v1/auth/register", {"username": "x", "email": "x@example.test", "password": "123"}, format="json")
        self.assertEqual(r.status_code, 400)
