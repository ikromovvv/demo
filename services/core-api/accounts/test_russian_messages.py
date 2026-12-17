from collections import Counter
from datetime import datetime, timedelta, timezone
from string import Formatter
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from matches.models import Match
from matches.test_analytics import STEAM, make_match

from . import digest, emails, emailverify, security, telegram
from .models import Notification, User


def placeholders(text):
    return Counter(field for _, field, _, _ in Formatter().parse(text) if field is not None)


class RussianMessageCatalogTests(SimpleTestCase):
    def test_keys_and_placeholders_match_english(self):
        for catalog in (digest.TEXT, emails.TEXT, telegram.REPLY, emailverify.TEXT, security.TEXT):
            english = catalog["en"]
            russian = catalog["ru"]
            if isinstance(english, dict):
                self.assertEqual(english.keys(), russian.keys())
                pairs = ((text, russian[key]) for key, text in english.items())
            else:
                self.assertEqual(len(english), len(russian))
                pairs = zip(english, russian)
            for original, translated in pairs:
                with self.subTest(original=original):
                    self.assertEqual(placeholders(original), placeholders(translated))


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="https://app.example.com",
    TELEGRAM_BOT_TOKEN="test-token",
    TELEGRAM_BOT_USERNAME="DemoLensBot",
)
class RussianMessageDeliveryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ru-player", email="ru@example.com", language="ru", steam_id=STEAM)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_password_reset_and_email_verification(self):
        self.client.post("/api/v1/auth/email/verify-request")
        APIClient().post("/api/v1/auth/password/forgot", {"email": self.user.email}, format="json")
        self.assertEqual(len(mail.outbox), 2)
        for message in mail.outbox:
            self.assertEqual(message.to, [self.user.email])
            self.assertIn("https://app.example.com/", message.body)
            self.assertIn("token=", message.body)
        self.assertIn("подтвердите адрес", mail.outbox[0].subject)
        self.assertIn("сброс пароля", mail.outbox[1].subject)

    def test_notification_and_weekly_summary(self):
        self.user.email_notifications = self.user.email_verified = self.user.weekly_digest = True
        self.user.save(update_fields=["email_notifications", "email_verified", "weekly_digest"])
        now = datetime(2026, 12, 14, 9, 30, tzinfo=timezone.utc)
        match = make_match(self.user, "ru-digest.dem", (13, 5, 1))
        Match.objects.filter(pk=match.pk).update(created_at=now - timedelta(days=2))
        event = Notification.objects.create(
            user=self.user, kind="analysis_done", data={"map": "de_mirage"}, url=f"/matches/{match.pk}",
        )
        self.assertTrue(emails.send_for(self.user, event))
        self.assertEqual(digest.send_due(now), 1)
        self.assertIn("Анализ вашего матча", mail.outbox[0].subject)
        self.assertIn("mirage", mail.outbox[0].body)
        self.assertIn("Ваша неделя в DemoLens", mail.outbox[1].subject)
        for message in mail.outbox:
            self.assertEqual(message.to, [self.user.email])
            self.assertIn(f"https://app.example.com/matches/{match.pk}", message.body)

    def test_summary_numbers_and_dates_follow_russian_locale_with_region_override(self):
        self.user.region = "US"  # ru-US retains Russian date and decimal formats, as in the clients.
        self.user.timezone = "Asia/Tashkent"
        self.user.timezone_auto = False
        now = datetime(2026, 12, 13, 22, 30, tzinfo=timezone.utc)
        match = {"match": 7, "map": "mirage", "rating": 1.15, "kills": 17, "deaths": 11}
        summary = {
            "n": 2, "rating": 1.25, "delta": -0.1, "kd": 1.54, "adr": 82.4, "hs": 42,
            "best": match, "worst": None, "from": now - timedelta(days=7), "to": now,
        }
        subject, body = digest.render(self.user, summary)
        self.assertIn("Матчей: 2", subject)
        self.assertIn("(07.12.2026 — 14.12.2026)", body)
        self.assertIn("1,25 (-0,1 к предыдущей неделе)", body)
        self.assertIn("K/D: 1,54   ADR: 82,4", body)
        self.assertIn("рейтинг 1,15 (17/11)", body)

    def test_telegram_locale_and_account_preference(self):
        def update(command, language):
            telegram.handle_update({
                "message": {"text": command, "chat": {"id": 555, "type": "private"}, "from": {"language_code": language}},
            })

        with patch.object(telegram, "api") as api:
            update("/start", "ru-RU")
            self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY["ru"]["hello"])
            update("/start", "ja")
            self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY["en"]["hello"])

            url = self.client.post("/api/v1/auth/telegram/link").json()["url"]
            update(f"/start {url.split('start=')[1]}", "en")
            self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY["ru"]["linked"])

            self.user.refresh_from_db()
            event = Notification(user=self.user, kind="analysis_done", data={"map": "de_mirage"}, url="/matches/7")
            self.assertTrue(telegram.send_for(self.user, event))
            self.assertIn("Анализ вашего матча", api.call_args.args[1]["text"])
            self.assertIn("https://app.example.com/matches/7", api.call_args.args[1]["text"])

    def test_unknown_account_language_uses_english(self):
        self.user.language = "ja"
        self.user.save(update_fields=["language"])
        self.client.post("/api/v1/auth/email/verify-request")
        APIClient().post("/api/v1/auth/password/forgot", {"email": self.user.email}, format="json")
        self.assertIn("confirm your email address", mail.outbox[0].subject)
        self.assertIn("reset your password", mail.outbox[1].subject)
        self.assertEqual(
            emails.text_for(self.user, "analysis_done", {"map": "de_mirage"}),
            "Your mirage match has been analysed.",
        )
