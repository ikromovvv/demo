"""Telegram as a notification channel (spec §5.10): the same events as the in-app bell, sent by the DemoLens bot to a chat that the
account owner connected. Connecting needs the owner to press Start in the bot with a one-time code from their signed-in session, so
nobody can attach someone else's chat. The bot token comes only from the server environment; the Bot API host is fixed."""
from __future__ import annotations

import json
import logging
import secrets
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .emails import notification_language, text_for
from .models import TelegramLinkCode, User

log = logging.getLogger(__name__)
CODE_TTL = timedelta(minutes=15)
MAX_PER_HOUR = 20
TIMEOUT_S = 8

REPLY = {
    "en": {"linked": "DemoLens is connected. You will get your notifications here. Send /stop to disconnect.",
           "bad_code": "This link code is invalid or has expired. Open DemoLens → Settings and press Connect Telegram again.",
           "stopped": "Disconnected. You will no longer get DemoLens notifications here.",
           "hello": "This is the DemoLens notification bot. Connect it from DemoLens → Settings → Notifications."},
    "uz": {"linked": "DemoLens ulandi. Bildirishnomalaringiz shu yerga keladi. Uzish uchun /stop yuboring.",
           "bad_code": "Bu ulanish kodi yaroqsiz yoki muddati tugagan. DemoLens → Sozlamalarda “Telegramni ulash” ni qayta bosing.",
           "stopped": "Uzildi. Endi DemoLens bildirishnomalari bu yerga kelmaydi.",
           "hello": "Bu DemoLens bildirishnoma boti. Uni DemoLens → Sozlamalar → Bildirishnomalar orqali ulang."},
    "ru": {
        "linked": "DemoLens подключён. Здесь будут приходить ваши уведомления. Чтобы отключиться, отправьте /stop.",
        "bad_code": "Код подключения недействителен или просрочен. Откройте DemoLens → Настройки и снова нажмите «Подключить Telegram».",
        "stopped": "Бот отключён. Уведомления DemoLens больше не будут приходить сюда.",
        "hello": "Это бот уведомлений DemoLens. Чтобы его подключить, откройте DemoLens → Настройки → Уведомления.",
    },
    "tr": {
        "linked": "DemoLens bağlandı. Bildirimleriniz buraya gelecek. Bağlantıyı kesmek için /stop gönderin.",
        "bad_code": "Bağlantı kodu geçersiz veya süresi dolmuş. DemoLens'in ayarlarından Telegram'ı tekrar bağlayın.",
        "stopped": "Bağlantı kesildi. DemoLens bildirimleri artık buraya gelmeyecek.",
        "hello": "Bu, DemoLens bildirim botudur. Bağlamak için DemoLens → Ayarlar → Bildirimler bölümünü açın.",
    },
    "es": {
        "linked": "DemoLens se vinculó correctamente. Recibirás las notificaciones aquí. Envía /stop para desvincularlo.",
        "bad_code": "El código de vinculación no es válido o caducó. Vuelve a vincular Telegram desde los ajustes de DemoLens.",
        "stopped": "Se quitó la vinculación. Ya no recibirás notificaciones de DemoLens aquí.",
        "hello": "Soy el bot de notificaciones de DemoLens. Para vincularlo, abre DemoLens → Ajustes → Notificaciones.",
    },
    "pt": {
        "linked": "DemoLens vinculado. As notificações chegarão aqui. Para desvincular, envie /stop.",
        "bad_code": "O código de vínculo é inválido ou expirou. Vincule o Telegram novamente nas configurações do DemoLens.",
        "stopped": "Vínculo removido. Você não receberá mais notificações do DemoLens nesta conversa.",
        "hello": "Sou o bot de notificações do DemoLens. Para vincular, abra DemoLens → Configurações → Notificações.",
    },
    "de": {
        "linked": "DemoLens ist verbunden. Deine Benachrichtigungen kommen hier an. Sende /stop, um die Verbindung zu trennen.",
        "bad_code": "Der Verbindungscode ist ungültig oder abgelaufen. Verbinde Telegram erneut in den DemoLens-Einstellungen.",
        "stopped": "Verbindung getrennt. Du erhältst hier keine Benachrichtigungen von DemoLens mehr.",
        "hello": "Ich bin der Benachrichtigungsbot von DemoLens. Öffne zum Verbinden DemoLens → Einstellungen → Benachrichtigungen.",
    },
    "fr": {
        "linked": "DemoLens est associé. Vous recevrez vos notifications ici. Pour le dissocier, envoyez /stop.",
        "bad_code": "Le code d’association est invalide ou a expiré. Associez à nouveau Telegram dans les paramètres de DemoLens.",
        "stopped": "Association supprimée. Vous ne recevrez plus de notifications de DemoLens ici.",
        "hello": "Je suis le bot de notifications de DemoLens. Pour l’associer, ouvrez DemoLens → Paramètres → Notifications.",
    },
}


def enabled() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_BOT_USERNAME)


def api(method: str, payload: dict, timeout: int = TIMEOUT_S) -> dict:
    """Call the Bot API. Raises RuntimeError("telegram <code>") without ever putting the token in the message."""
    req = urllib.request.Request(f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"telegram {e.code}") from None
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"telegram {type(e).__name__}") from None


def _say(chat_id: int, text: str) -> None:
    try:
        api("sendMessage", {"chat_id": chat_id, "text": text, "disable_web_page_preview": True})
    except RuntimeError as e:
        log.warning("telegram reply failed: %s", e)


def send_for(user, n) -> bool:
    """Send this notification to the user's connected chat. Never raises."""
    if not enabled() or not user.telegram_chat_id or not user.is_active:
        return False
    key = f"tg-rate:{user.pk}"
    sent = cache.get(key, 0)
    if sent >= MAX_PER_HOUR:
        return False
    text = text_for(user, n.kind, n.data or {})
    if not text:
        return False
    if (n.url or "").startswith("/"):
        text += f"\n{settings.FRONTEND_URL.rstrip('/')}{n.url}"  # in-app paths only
    try:
        api("sendMessage", {"chat_id": user.telegram_chat_id, "text": text, "disable_web_page_preview": True})
    except RuntimeError as e:
        if str(e) in ("telegram 403", "telegram 400"):  # the user blocked the bot or deleted the chat: stop trying
            User.objects.filter(pk=user.pk).update(telegram_chat_id=None)
        log.warning("telegram send failed: %s", e)
        return False
    cache.set(key, sent + 1, 3600)
    return True


def handle_update(update: dict) -> None:
    """Process one Bot API update: only private-chat messages `/start <code>` and `/stop` do anything."""
    msg = update.get("message") or {}
    chat = msg.get("chat") or {}
    text = str(msg.get("text") or "").strip()
    if chat.get("type") != "private" or not text.startswith("/") or not isinstance(chat.get("id"), int):
        return
    chat_id = chat["id"]
    language = notification_language((msg.get("from") or {}).get("language_code"))
    replies = REPLY[language]
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    if cmd == "/start" and arg.strip():
        with transaction.atomic():
            found = TelegramLinkCode.objects.select_for_update().filter(
                code=arg.strip(), created_at__gte=timezone.now() - CODE_TTL, user__is_active=True,
            ).select_related("user").first()
            if found:
                user = found.user
                User.objects.filter(telegram_chat_id=chat_id).exclude(pk=user.pk).update(telegram_chat_id=None)
                User.objects.filter(pk=user.pk).update(telegram_chat_id=chat_id)
                user.telegram_codes.all().delete()
        if not found:
            return _say(chat_id, replies["bad_code"])
        _say(chat_id, REPLY[notification_language(found.user.language)]["linked"])
    elif cmd == "/stop":
        with transaction.atomic():
            TelegramLinkCode.objects.filter(user__telegram_chat_id=chat_id).delete()
            User.objects.filter(telegram_chat_id=chat_id).update(telegram_chat_id=None)
        _say(chat_id, replies["stopped"])
    elif cmd == "/start":
        _say(chat_id, replies["hello"])


class TelegramStatusView(APIView):
    def get(self, request):
        return Response({"enabled": enabled(), "bot": settings.TELEGRAM_BOT_USERNAME if enabled() else "", "linked": bool(request.user.telegram_chat_id)})


class TelegramLinkView(APIView):
    """POST → a one-time t.me link; opening it and pressing Start connects that chat to this account."""

    def post(self, request):
        if not enabled():
            return Response({"detail": "Telegram is not enabled on this server.", "code": "telegram_off"}, status=400)
        TelegramLinkCode.objects.filter(created_at__lt=timezone.now() - CODE_TTL).delete()
        request.user.telegram_codes.all().delete()
        code = secrets.token_urlsafe(18)
        TelegramLinkCode.objects.create(user=request.user, code=code)
        return Response({"url": f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={code}", "expires_minutes": int(CODE_TTL.total_seconds() // 60)})


class TelegramTestThrottle(UserRateThrottle):
    scope = "telegram_test"
    rate = "4/hour"


class TelegramTestView(APIView):
    throttle_classes = [TelegramTestThrottle]

    def post(self, request):
        chat = request.user.telegram_chat_id
        if not enabled() or not chat:
            return Response({"code": "telegram_not_linked", "detail": "Connect Telegram first."}, status=409)
        language = notification_language(request.user.language)
        message = {
            "uz": "DemoLens sinov xabari. Telegram bildirishnomalari ishlayapti.",
            "ru": "Тестовое сообщение DemoLens. Уведомления Telegram работают.",
        }.get(language, "DemoLens test message. Telegram notifications are working.")
        try:
            result = api("sendMessage", {"chat_id": chat, "text": message, "disable_web_page_preview": True})
        except RuntimeError:
            result = {}
        if result.get("ok") is not True:
            return Response({"code": "telegram_delivery_failed", "detail": "Telegram did not accept the message."}, status=502)
        return Response({"sent": True}, headers={"Cache-Control": "private, no-store"})


class TelegramUnlinkView(APIView):
    @transaction.atomic
    def post(self, request):
        request.user.telegram_codes.all().delete()
        User.objects.filter(pk=request.user.pk).update(telegram_chat_id=None)
        return Response({"linked": False})


class WebhookView(APIView):
    """Telegram → us. Accepted only with the secret header configured in setWebhook; answers 404 when no secret is set."""
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        secret = settings.TELEGRAM_WEBHOOK_SECRET
        got = request.META.get("HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN", "")
        if not enabled() or not secret or not secrets.compare_digest(got.encode(), secret.encode()):
            return Response(status=404)
        if isinstance(request.data, dict):
            try:
                handle_update(request.data)
            except Exception:  # noqa: BLE001
                log.exception("telegram update failed")
        return Response({"ok": True})
