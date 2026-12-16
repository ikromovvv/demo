import json
import tempfile

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from matches.models import Clip, Demo, DemoUpload, Match, PlayerMatchStat
from matches.test_analytics import STEAM, make_match

from .models import ApiKey, Friendship, Notification, Team, TeamMembership, User, Webhook

PW = "x" * 12


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), DEFAULT_FILE_STORAGE="django.core.files.storage.FileSystemStorage",
                   STORAGES={"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class PrivacyTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("gone", email="g@example.com", password=PW, steam_id=STEAM)
        self.other = User.objects.create_user("stay", email="s@example.com", password=PW)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def stored(self, demo, name):
        demo.file.save(name, ContentFile(b"PBDEMS2\0data"), save=True)
        return demo.file.name

    def test_export_has_my_data_and_no_secrets(self):
        m = make_match(self.u, "1-x.dem", (15, 10, 2))
        key = self.c.post("/api/v1/auth/api-keys", {"name": "k", "scopes": ["stats:read"]}, format="json").json()
        Friendship.objects.create(requester=self.u, addressee=self.other, accepted=True)
        r = self.c.get("/api/v1/auth/me/export")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        text = r.content.decode()
        data = json.loads(text)
        self.assertEqual(data["profile"]["username"], "gone")
        self.assertEqual(data["match_stats"][0]["match_id"], m.id)
        self.assertEqual(data["friends"], ["stay"])
        self.assertEqual(data["api_keys"][0]["prefix"], key["secret"][:9])
        for secret in (key["secret"], "pbkdf2", self.u.password):
            self.assertNotIn(secret, text)
        o = APIClient()
        o.force_authenticate(self.other)
        self.assertNotIn("1-x.dem", o.get("/api/v1/auth/me/export").content.decode())  # nobody else's data
        self.assertEqual(APIClient().get("/api/v1/auth/me/export").status_code, 401)

    def test_only_my_own_block_list_is_exported(self):
        from .models import UserBlock

        UserBlock.objects.create(blocker=self.u, blocked=self.other)
        self.assertEqual(self.c.get("/api/v1/auth/me/export").json()["blocked_users"], ["stay"])
        self.c.force_authenticate(self.other)
        self.assertEqual(self.c.get("/api/v1/auth/me/export").json()["blocked_users"], [])

    def test_confirmation_is_required(self):
        d = lambda **kw: self.c.post("/api/v1/auth/me/delete", kw, format="json")  # noqa: E731
        self.assertEqual(d().status_code, 400)
        self.assertEqual(d(username="wrong", password=PW).status_code, 400)
        wrong = d(username="gone", password="nope")
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.json()["code"], "invalid_password")
        self.assertEqual(d(username="gone").status_code, 400)  # password account must give its password
        self.assertTrue(User.objects.filter(pk=self.u.pk).exists())

    def test_my_own_data_and_files_are_removed_everywhere(self):
        m = make_match(self.u, "1-mine.dem", (15, 10, 2))
        demo_file = self.stored(m.demo, "mine.dem")
        clip = Clip.objects.create(match=m, requested_by=self.u, kind="moment", round_number=1, steamid=STEAM, player_name="me",
                                   start_tick=0, end_tick=10, status="ready")
        clip.file.save("c.mp4", ContentFile(b"mp4"), save=True)
        clip_file = clip.file.name
        Notification.objects.create(user=self.u, kind="analysis_done")
        Friendship.objects.create(requester=self.other, addressee=self.u, accepted=True)
        self.c.post("/api/v1/auth/api-keys", {"name": "k", "scopes": ["stats:read"]}, format="json")
        Token.objects.get_or_create(user=self.u)
        self.assertTrue(default_storage.exists(demo_file) and default_storage.exists(clip_file))
        with self.captureOnCommitCallbacks(execute=True):
            r = self.c.post("/api/v1/auth/me/delete", {"username": "GONE", "password": PW}, format="json")
        self.assertEqual((r.status_code, r.json()["demos_removed"]), (200, 1), r.content)
        self.assertFalse(User.objects.filter(pk=self.u.pk).exists())
        for model in (Demo, Match, PlayerMatchStat, Clip, DemoUpload, ApiKey, Notification, Friendship, Token):
            self.assertEqual(model.objects.count(), 0, model.__name__)
        self.assertFalse(default_storage.exists(demo_file))
        self.assertFalse(default_storage.exists(clip_file))
        self.assertTrue(User.objects.filter(pk=self.other.pk).exists())

    def test_a_demo_someone_else_also_uploaded_stays_for_them(self):
        m = make_match(self.u, "1-shared.dem", (15, 10, 2))
        DemoUpload.objects.create(user=self.other, demo=m.demo)
        shared_file = self.stored(m.demo, "shared.dem")
        r = self.c.post("/api/v1/auth/me/delete", {"username": "gone", "password": PW}, format="json").json()
        self.assertEqual((r["demos_removed"], r["demos_kept_for_others"]), (0, 1))
        self.assertTrue(Match.objects.filter(pk=m.pk).exists())
        self.assertTrue(default_storage.exists(shared_file))
        self.assertTrue(DemoUpload.objects.filter(user=self.other, demo=m.demo).exists())
        self.assertFalse(DemoUpload.objects.filter(demo=m.demo, user_id=self.u.pk).exists())
        self.assertIsNone(PlayerMatchStat.objects.get(match=m).user_id)  # unlinked from any account

    def test_a_team_others_belong_to_blocks_deletion_a_solo_team_does_not(self):
        t = Team.objects.create(name="Squad", created_by=self.u)
        TeamMembership.objects.create(team=t, user=self.u, role="owner")
        TeamMembership.objects.create(team=t, user=self.other, role="member")
        r = self.c.post("/api/v1/auth/me/delete", {"username": "gone", "password": PW}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Squad", r.content.decode())
        self.assertEqual(r.json()["code"], "team_owner")
        self.assertTrue(User.objects.filter(pk=self.u.pk).exists())  # nothing was touched
        TeamMembership.objects.filter(user=self.other).delete()
        self.assertEqual(self.c.post("/api/v1/auth/me/delete", {"username": "gone", "password": PW}, format="json").status_code, 200)
        self.assertEqual(Team.objects.count(), 0)

    def test_steam_only_account_confirms_with_username_alone(self):
        s = User.objects.create_user("steamer")
        s.set_unusable_password()
        s.save()
        c = APIClient()
        c.force_authenticate(s)
        self.assertEqual(c.post("/api/v1/auth/me/delete", {"username": "steamer"}, format="json").status_code, 200)
        self.assertFalse(User.objects.filter(username="steamer").exists())

    def test_webhooks_and_other_users_are_untouched(self):
        Webhook.objects.create(user=self.other, url="https://example.com/x", secret="s", events=["clip.ready"])
        self.c.post("/api/v1/auth/me/delete", {"username": "gone", "password": PW}, format="json")
        self.assertEqual(Webhook.objects.count(), 1)


class StorageOutboxTests(TestCase):
    def test_rollback_and_outage(self):
        from unittest.mock import patch
        from django.db import transaction
        from django.utils import timezone
        from .tasks import PendingFileDeletion, drain_deletions, enqueue_deletions

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            with transaction.atomic():
                enqueue_deletions(["keep.dem"])
                transaction.set_rollback(True)
        self.assertFalse(callbacks)
        self.assertFalse(PendingFileDeletion.objects.exists())
        with patch.object(default_storage, "delete", side_effect=OSError("offline")), self.assertLogs("accounts.tasks"):
            with self.captureOnCommitCallbacks(execute=True):
                enqueue_deletions(["gone.dem", "gone.dem"])
        item = PendingFileDeletion.objects.get()
        self.assertEqual(item.attempts, 1)
        self.assertEqual(drain_deletions(), 0)
        PendingFileDeletion.objects.update(next_try=timezone.now())
        with patch.object(default_storage, "delete") as delete:
            self.assertEqual(drain_deletions(), 1)
            self.assertEqual(drain_deletions(), 0)
            delete.assert_called_once_with("gone.dem")
