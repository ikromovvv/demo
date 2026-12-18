import time

from django.core.management.base import BaseCommand, CommandError

from accounts import telegram


class Command(BaseCommand):
    help = ("Receive bot messages by long polling (for servers without a public HTTPS URL). Run it next to the API; stop with Ctrl+C. "
            "The command refuses to start while this bot has an active webhook.")

    def handle(self, *args, **opts):
        if not telegram.enabled():
            raise CommandError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_BOT_USERNAME first.")
        try:
            webhook = telegram.api("getWebhookInfo", {})
        except RuntimeError as e:
            raise CommandError(str(e))
        if not webhook.get("ok") or (webhook.get("result") or {}).get("url") != "":
            raise CommandError("Polling needs a bot without a webhook. The bot configuration was left unchanged.")
        self.stdout.write("Polling for Telegram messages… (Ctrl+C to stop)")
        offset = None
        while True:
            try:
                res = telegram.api("getUpdates", {"timeout": 25, "offset": offset, "allowed_updates": ["message"]}, timeout=40)
            except RuntimeError as e:
                self.stderr.write(str(e))
                time.sleep(5)
                continue
            for u in res.get("result", []):
                offset = u["update_id"] + 1
                try:
                    telegram.handle_update(u)
                except Exception as e:  # noqa: BLE001
                    self.stderr.write(f"update failed: {type(e).__name__}")
