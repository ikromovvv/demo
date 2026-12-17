from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from matches.models import Match
from matches.test_analytics import STEAM, make_match

from . import digest, emails, emailverify, security, telegram
from .models import Notification, User
from .test_spanish_messages import placeholders


class LocalizedMessageCatalogTests(SimpleTestCase):
    def test_all_languages_preserve_keys_and_placeholders(self):
        for catalog in (digest.TEXT, emails.TEXT, telegram.REPLY, emailverify.TEXT, security.TEXT):
            self.assertEqual(set(catalog), {"en", "uz", "ru", "tr", "es", "pt", "de", "fr"})
            english = catalog["en"]
            for language, translations in catalog.items():
                with self.subTest(language=language, catalog=next(iter(english))):
                    if isinstance(english, dict):
                        self.assertEqual(english.keys(), translations.keys())
                        pairs = ((source, translations[key]) for key, source in english.items())
                    else:
                        pairs = zip(english, translations, strict=True)
                    for source, translation in pairs:
                        self.assertTrue(translation.strip())
                        self.assertEqual(placeholders(source), placeholders(translation))

    def test_supported_tags_and_invalid_codes(self):
        for code, expected in (
            ("pt-BR", "pt"), ("de-CH", "de"), ("FR-ca", "fr"),
            ("fr--CA", "en"), ("ja-JP", "en"), (None, "en"),
        ):
            with self.subTest(code=code):
                self.assertEqual(emails.notification_language(code), expected)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FRONTEND_URL="https://app.example.com",
    TELEGRAM_BOT_TOKEN="test-token",
    TELEGRAM_BOT_USERNAME="DemoLensBot",
)
class LocalizedMessageDeliveryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("localized-player", email="player@example.com", steam_id=STEAM)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_password_reset_and_email_verification(self):
        for index, (tag, verification, reset) in enumerate((
            ("pt-BR", "confirme seu endereço", "redefina sua senha"),
            ("de-DE", "Bestätige deine E-Mail-Adresse", "Setze dein Passwort zurück"),
            ("fr-FR", "confirmez votre adresse", "réinitialisez votre mot de passe"),
        )):
            with self.subTest(tag=tag):
                user = User.objects.create_user(f"recipient-{index}", email=f"user{index}@example.com", language=tag)
                self.client.force_authenticate(user)
                self.client.post("/api/v1/auth/email/verify-request")
                APIClient().post("/api/v1/auth/password/forgot", {"email": user.email}, format="json")
                first, second = mail.outbox[-2:]
                self.assertIn(verification, first.subject)
                self.assertIn(reset, second.subject)
                for message in (first, second):
                    self.assertEqual(message.to, [user.email])
                    self.assertIn("https://app.example.com/", message.body)
                    self.assertIn("token=", message.body)

    def test_notification_and_digest_email_delivery(self):
        now = datetime(2026, 12, 14, 9, 30, tzinfo=UTC)
        self.user.email_notifications = self.user.email_verified = self.user.weekly_digest = True
        match = make_match(self.user, "localized-digest.dem", (13, 5, 1))
        Match.objects.filter(pk=match.pk).update(created_at=now - timedelta(days=2))
        event = Notification.objects.create(
            user=self.user, kind="analysis_done", data={"map": "de_mirage"}, url=f"/matches/{match.pk}",
        )
        for tag, expected, weekly in (
            ("pt-BR", "Sua partida em mirage foi analisada.", "Sua semana no DemoLens"),
            ("de-CH", "Dein Match auf mirage wurde analysiert.", "Deine Woche in DemoLens"),
            ("fr-CA", "Votre match sur mirage a été analysé.", "Votre semaine dans DemoLens"),
        ):
            with self.subTest(tag=tag):
                self.user.language = tag
                self.user.last_digest_at = None
                self.user.save(update_fields=[
                    "language", "email_notifications", "email_verified", "weekly_digest", "last_digest_at",
                ])
                self.assertTrue(emails.send_for(self.user, event))
                self.assertEqual(digest.send_due(now), 1)
                first, second = mail.outbox[-2:]
                self.assertIn(expected, first.subject)
                self.assertIn(weekly, second.subject)
                for message in (first, second):
                    self.assertEqual(message.to, [self.user.email])
                    self.assertIn(f"https://app.example.com/matches/{match.pk}", message.body)

    def test_digest_region_and_timezone_override_preserve_match_window(self):
        now = datetime(2026, 12, 13, 23, 30, tzinfo=UTC)
        week = now - timedelta(days=7)
        self.user.timezone_auto = False
        self.user.timezone = "Europe/Paris"
        match = make_match(self.user, "localized-boundary.dem", (13, 5, 1))
        Match.objects.filter(pk=match.pk).update(created_at=week)
        summary = digest.summary(self.user, now)
        self.assertEqual((summary["from"], summary["to"], summary["n"]), (week, now, 1))
        summary.update(rating=1.25, delta=-0.1, kd=1.54, adr=82.4, hs=42)
        for tag, region, date_range, rating in (
            ("pt-BR", "", "07/12/2026 – 14/12/2026", "1,25"),
            ("de-DE", "", "7.12.2026 – 14.12.2026", "1,25"),
            ("de-CH", "", "7.12.2026 – 14.12.2026", "1.25"),
            ("de-DE", "LI", "7.12.2026 – 14.12.2026", "1.25"),
            ("de-CH", "DE", "7.12.2026 – 14.12.2026", "1,25"),
            ("fr-CA", "", "2026-12-07 – 2026-12-14", "1,25"),
            ("fr-CA", "FR", "07/12/2026 – 14/12/2026", "1,25"),
            ("fr-CA", "CH", "07.12.2026 – 14.12.2026", "1,25"),
        ):
            with self.subTest(tag=tag, region=region):
                self.user.language = tag
                self.user.region = region
                _, body = digest.render(self.user, summary)
                self.assertIn(f"({date_range})", body)
                self.assertIn(rating, body)
        monday = datetime(2026, 12, 14, 8, tzinfo=UTC)
        self.assertTrue(digest.due(self.user, monday))
        self.user.language, self.user.region, self.user.timezone_auto = "fr-CA", "", True
        _, body = digest.render(self.user, summary)
        self.assertIn("(2026-12-06 – 2026-12-13)", body)
        self.assertFalse(digest.due(self.user, monday))

    def test_telegram_uses_account_and_client_languages(self):
        with patch.object(telegram, "api") as api:
            for tag, language in (("pt-BR", "pt"), ("de-CH", "de"), ("fr-CA", "fr")):
                with self.subTest(tag=tag):
                    update = {"text": "/start", "chat": {"id": 555, "type": "private"}, "from": {"language_code": tag}}
                    telegram.handle_update({"message": update})
                    self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY[language]["hello"])
                    self.user.language = tag
                    self.user.save(update_fields=["language"])
                    url = self.client.post("/api/v1/auth/telegram/link").json()["url"]
                    update["text"] = f"/start {url.split('start=')[1]}"
                    update["from"]["language_code"] = "en"
                    telegram.handle_update({"message": update})
                    self.assertEqual(api.call_args.args[1]["text"], telegram.REPLY[language]["linked"])
                    self.user.refresh_from_db()
                    event = Notification(user=self.user, kind="analysis_done", data={"map": "de_mirage"}, url="/matches/7")
                    self.assertTrue(telegram.send_for(self.user, event))
                    self.assertIn(
                        emails.TEXT[language]["analysis_done"].format(map="mirage"), api.call_args.args[1]["text"],
                    )
