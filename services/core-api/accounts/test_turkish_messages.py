from collections import Counter
from datetime import UTC, datetime, timedelta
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


class TurkishMessageCatalogTests(SimpleTestCase):
    def test_supported_region_tags_and_invalid_codes(self):
        for code, expected in (
            ("ru-RU", "ru"), ("uz-UZ", "uz"), ("uz-Latn-UZ", "uz"), ("en-US", "en"),
            ("tr-TR", "tr"), ("tr-CY", "tr"), ("TR-tr", "tr"), ("tr", "tr"),
            (None, "en"), ("", "en"), (["tr"], "en"), ("tr-!", "en"), ("tr--TR", "en"), ("ja-JP", "en"),
        ):
            with self.subTest(code=code):
                self.assertEqual(emails.notification_language(code), expected)

    def test_translations_preserve_keys_and_placeholders(self):
        for catalog in (digest.TEXT, emails.TEXT, telegram.REPLY, emailverify.TEXT, security.TEXT):
            english, turkish = catalog["en"], catalog["tr"]
            if isinstance(english, dict):
                self.assertEqual(english.keys(), turkish.keys())
                pairs = ((text, turkish[key]) for key, text in english.items())
            else:
                self.assertEqual(len(english), len(turkish))
                pairs = zip(english, turkish, strict=True)
            for original, translated in pairs:
                with self.subTest(original=original):
                    self.assertTrue(translated.strip())
                    self.assertEqual(placeholders(original), placeholders(translated))


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="https://app.example.com",
    TELEGRAM_BOT_TOKEN="test-token",
    TELEGRAM_BOT_USERNAME="DemoLensBot",
)
class TurkishMessageDeliveryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("tr-player", email="tr@example.com", language="tr", steam_id=STEAM)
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
        self.assertIn("e-posta adresinizi doğrulayın", mail.outbox[0].subject)
        self.assertIn("parolanızı sıfırlayın", mail.outbox[1].subject)

    def test_notifications_and_weekly_summary_deliver_in_turkish(self):
        self.user.email_notifications = self.user.email_verified = self.user.weekly_digest = True
        self.user.save(update_fields=["email_notifications", "email_verified", "weekly_digest"])
        now = datetime(2026, 12, 14, 9, 30, tzinfo=UTC)
        match = make_match(self.user, "tr-digest.dem", (13, 5, 1))
        Match.objects.filter(pk=match.pk).update(created_at=now - timedelta(days=2))
        event = Notification.objects.create(
            user=self.user, kind="analysis_done", data={"map": "de_mirage"}, url=f"/matches/{match.pk}",
        )
        self.assertTrue(emails.send_for(self.user, event))
        self.assertEqual(digest.send_due(now), 1)
        self.assertIn("mirage haritasındaki maçınız analiz edildi", mail.outbox[0].subject)
        self.assertIn("DemoLens haftanız: 1 maç", mail.outbox[1].subject)
        for message in mail.outbox:
            self.assertEqual(message.to, [self.user.email])
            self.assertIn(f"https://app.example.com/matches/{match.pk}", message.body)

    def test_digest_locale_changes_display_without_moving_window(self):
        self.user.language = "tr-CY"
        self.user.region = "CY"
        self.user.timezone = "Europe/Istanbul"
        self.user.timezone_auto = False
        now = datetime(2026, 12, 13, 22, 30, tzinfo=UTC)
        week = now - timedelta(days=7)
        match = make_match(self.user, "tr-boundary.dem", (13, 5, 1))
        Match.objects.filter(pk=match.pk).update(created_at=week)
        summary = digest.summary(self.user, now)
        self.assertEqual((summary["from"], summary["to"], summary["n"]), (week, now, 1))
        summary.update(rating=1.25, delta=-0.1, kd=1.54, adr=82.4, hs=42)
        subject, body = digest.render(self.user, summary)
        self.assertIn("DemoLens haftanız: 1 maç", subject)
        self.assertIn("(07.12.2026 – 14.12.2026)", body)
        self.assertIn("1,25 (önceki haftaya göre -0,1)", body)
        self.assertIn("K/D: 1,54   ADR: 82,4   Kafa vuruşu: %42", body)
        self.assertFalse(digest.due(self.user, now))
        monday = datetime(2026, 12, 14, 6, tzinfo=UTC)
        self.assertTrue(digest.due(self.user, monday))

        self.user.timezone_auto = True
        _, body = digest.render(self.user, summary)
        self.assertIn("(06.12.2026 – 13.12.2026)", body)
        self.assertFalse(digest.due(self.user, monday))

    def test_telegram_regional_language_and_english_fallback(self):
        def update(command, language):
            telegram.handle_update({
                "message": {
                    "text": command, "chat": {"id": 555, "type": "private"}, "from": {"language_code": language},
                },
            })

        with patch.object(telegram, "api") as api:
            update("/start", "tr-TR")
            self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY["tr"]["hello"])
            update("/start", "ja-JP")
            self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY["en"]["hello"])
            url = self.client.post("/api/v1/auth/telegram/link").json()["url"]
            update(f"/start {url.split('start=')[1]}", "en")
            self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY["tr"]["linked"])
            self.user.refresh_from_db()
            self.user.language = "tr-TR"
            event = Notification(user=self.user, kind="analysis_done", data={"map": "de_mirage"}, url="/matches/7")
            self.assertTrue(telegram.send_for(self.user, event))
            self.assertIn("mirage haritasındaki maçınız analiz edildi", api.call_args.args[1]["text"])
            self.assertIn("https://app.example.com/matches/7", api.call_args.args[1]["text"])

    def test_unknown_account_language_falls_back_to_english(self):
        self.user.language = "ja-JP"
        self.assertEqual(
            emails.text_for(self.user, "analysis_done", {"map": "de_mirage"}),
            "Your mirage match has been analysed.",
        )
