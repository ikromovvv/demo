from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from . import telegram
from .models import Notification, TelegramLinkCode, User
from .notifications import notify

ON = dict(TELEGRAM_BOT_TOKEN="123:secret-token", TELEGRAM_BOT_USERNAME="DemoLensBot", TELEGRAM_WEBHOOK_SECRET="hook-secret")


def update(text, chat=555, kind="private", lang="en"):
    return {"update_id": 1, "message": {"text": text, "chat": {"id": chat, "type": kind}, "from": {"language_code": lang}}}


@override_settings(**ON)
class TelegramTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("tg", email="tg@example.com", password="x" * 12, language="uz")
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        p = mock.patch("accounts.telegram.api", return_value={"ok": True})
        self.api = p.start()
        self.addCleanup(p.stop)

    def link(self, chat=555):
        url = self.c.post("/api/v1/auth/telegram/link").json()["url"]
        code = url.split("start=")[1]
        telegram.handle_update(update(f"/start {code}", chat))
        self.u.refresh_from_db()
        return code

    def test_link_flow_connects_the_chat_once(self):
        self.assertEqual(self.c.get("/api/v1/auth/telegram/status").json(), {"enabled": True, "bot": "DemoLensBot", "linked": False})
        r = self.c.post("/api/v1/auth/telegram/link").json()
        self.assertTrue(r["url"].startswith("https://t.me/DemoLensBot?start="))
        self.link()
        self.assertEqual(self.u.telegram_chat_id, 555)
        self.assertTrue(self.c.get("/api/v1/auth/telegram/status").json()["linked"])
        self.assertIn("ulandi", self.api.call_args.args[1]["text"])  # confirmation in the account's language (uz)
        self.assertFalse(TelegramLinkCode.objects.exists())  # codes are single-use

    def test_delivery_probe_requires_own_linked_chat_and_redacts_provider_failure(self):
        self.assertEqual(self.c.post("/api/v1/auth/telegram/test", {"chat_id": 1234}, format="json").status_code, 409)
        self.link(chat=555)
        response = self.c.post("/api/v1/auth/telegram/test", {"chat_id": 1234}, format="json")
        self.assertEqual(response.json(), {"sent": True})
        self.assertEqual(self.api.call_args.args[1]["chat_id"], 555)
        self.api.side_effect = RuntimeError("private-provider-details")
        response = self.c.post("/api/v1/auth/telegram/test")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn(b"private-provider-details", response.content)

    def test_bad_and_expired_codes_do_not_link(self):
        telegram.handle_update(update("/start nonsense"))
        self.c.post("/api/v1/auth/telegram/link")
        TelegramLinkCode.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        code = TelegramLinkCode.objects.get().code
        telegram.handle_update(update(f"/start {code}"))
        self.u.refresh_from_db()
        self.assertIsNone(self.u.telegram_chat_id)

    def test_only_private_chats_and_start_with_code_matter(self):
        self.c.post("/api/v1/auth/telegram/link")
        code = TelegramLinkCode.objects.get().code
        telegram.handle_update(update(f"/start {code}", kind="group"))
        telegram.handle_update(update("hello"))
        telegram.handle_update({"message": {"text": "/start x", "chat": {"id": "str", "type": "private"}}})
        self.u.refresh_from_db()
        self.assertIsNone(self.u.telegram_chat_id)

    def test_a_chat_belongs_to_one_account(self):
        self.link(555)
        other = User.objects.create_user("tg2", email="tg2@example.com", password="x" * 12)
        c2 = APIClient()
        c2.force_authenticate(other)
        code = c2.post("/api/v1/auth/telegram/link").json()["url"].split("start=")[1]
        telegram.handle_update(update(f"/start {code}", 555))
        self.u.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((self.u.telegram_chat_id, other.telegram_chat_id), (None, 555))

    def test_stop_command_and_unlink_endpoint(self):
        self.link()
        telegram.handle_update(update("/stop"))
        self.u.refresh_from_db()
        self.assertIsNone(self.u.telegram_chat_id)
        self.link()
        self.assertFalse(self.c.post("/api/v1/auth/telegram/unlink").json()["linked"])

    def test_revoke_invalidates_pending_links(self):
        for via_chat in (True, False):
            self.link()
            code = self.c.post("/api/v1/auth/telegram/link").json()["url"].split("start=")[1]
            if via_chat:
                telegram.handle_update(update("/stop"))
            else:
                self.c.post("/api/v1/auth/telegram/unlink")
            telegram.handle_update(update(f"/start {code}", 999))
            self.u.refresh_from_db()
            self.assertIsNone(self.u.telegram_chat_id)

    def test_polling_never_removes_the_bots_webhook(self):
        self.api.return_value = {"ok": True, "result": {"url": "https://example.test/private"}}
        with self.assertRaisesMessage(CommandError, "without a webhook"):
            call_command("telegram_poll")
        self.api.assert_called_once_with("getWebhookInfo", {})

    def test_notification_goes_to_the_chat_with_an_in_app_link_only(self):
        self.link()
        self.api.reset_mock()
        notify(self.u, "analysis_done", url="/matches/9", map="de_mirage")
        sent = self.api.call_args
        self.assertEqual((sent.args[0], sent.args[1]["chat_id"]), ("sendMessage", 555))
        self.assertIn("mirage", sent.args[1]["text"])
        self.assertTrue(sent.args[1]["text"].endswith("/matches/9"))
        self.api.reset_mock()
        n = Notification.objects.create(user=self.u, kind="analysis_done", data={"map": "de_x"}, url="https://evil.example/")
        telegram.send_for(self.u, n)
        self.assertNotIn("evil.example", self.api.call_args.args[1]["text"])

    def test_blocked_bot_unlinks_and_cap_applies(self):
        self.link()
        n = Notification.objects.create(user=self.u, kind="analysis_done", data={"map": "de_x"})
        self.api.reset_mock()
        for _ in range(telegram.MAX_PER_HOUR + 3):
            telegram.send_for(self.u, n)
        self.assertEqual(self.api.call_count, telegram.MAX_PER_HOUR)
        cache.clear()
        self.api.side_effect = RuntimeError("telegram 403")
        self.assertFalse(telegram.send_for(self.u, n))
        self.u.refresh_from_db()
        self.assertIsNone(self.u.telegram_chat_id)

    def test_webhook_needs_the_secret(self):
        anon = APIClient()
        body = update("/start hello")
        self.assertEqual(anon.post("/api/v1/telegram/webhook", body, format="json").status_code, 404)
        self.assertEqual(anon.post("/api/v1/telegram/webhook", body, format="json", HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="wrong").status_code, 404)
        self.assertEqual(anon.post("/api/v1/telegram/webhook", body, format="json", HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="hook-secret").status_code, 200)
        with override_settings(TELEGRAM_WEBHOOK_SECRET=""):
            self.assertEqual(anon.post("/api/v1/telegram/webhook", body, format="json", HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="").status_code, 404)

    def test_switched_off_without_a_token_and_errors_never_leak_it(self):
        with override_settings(TELEGRAM_BOT_TOKEN=""):
            self.assertFalse(self.c.get("/api/v1/auth/telegram/status").json()["enabled"])
            self.assertEqual(self.c.post("/api/v1/auth/telegram/link").json()["code"], "telegram_off")
            self.assertEqual(APIClient().post("/api/v1/telegram/webhook", update("/start"), format="json",
                                             HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="hook-secret").status_code, 404)
            self.api.assert_not_called()


@override_settings(**ON)
class BotApiErrors(TestCase):
    def test_error_message_does_not_contain_the_token(self):
        import urllib.error
        err = urllib.error.HTTPError("https://api.telegram.org/bot123:secret-token/sendMessage", 403, "Forbidden", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(RuntimeError) as cm:
                telegram.api("sendMessage", {})
        self.assertEqual(str(cm.exception), "telegram 403")
        with mock.patch("urllib.request.urlopen", side_effect=OSError("dial https://api.telegram.org/bot123:secret-token/x")):
            with self.assertRaises(RuntimeError) as cm:
                telegram.api("sendMessage", {})
        self.assertNotIn("secret-token", str(cm.exception))
