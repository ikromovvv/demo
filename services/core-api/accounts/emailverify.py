"""Email address verification. Notification emails go only to an address the account owner proved they control, so nobody can
make us mail a stranger by typing their address at sign-up. The link carries a signed token (user id + the address it was sent to,
valid 2 days); if the address changes later the old link stops working."""
from __future__ import annotations

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .emails import notification_language, require_delivery

from .models import User

SALT = "email-verify"
MAX_AGE = 2 * 24 * 3600
MAX_REQUESTS_PER_HOUR = 3

TEXT = {
    "en": ("DemoLens: confirm your email address", "Confirm that this email address belongs to you by opening this link (valid 2 days):\n\n{link}\n\nIf you did not ask for this, ignore this message."),
    "uz": ("DemoLens: email manzilingizni tasdiqlang", "Bu email manzil sizniki ekanini tasdiqlash uchun havolani oching (2 kun amal qiladi):\n\n{link}\n\nAgar siz soʻramagan boʻlsangiz, bu xatga eʼtibor bermang."),
    "ru": (
        "DemoLens: подтвердите адрес электронной почты",
        "Перейдите по ссылке, чтобы подтвердить, что этот адрес электронной почты принадлежит вам. Ссылка действует два дня.\n\n{link}\n\nЕсли вы этого не запрашивали, проигнорируйте письмо.",
    ),
    "tr": (
        "DemoLens: e-posta adresinizi doğrulayın",
        "Bu e-posta adresinin size ait olduğunu doğrulamak için bağlantıyı açın. Bağlantı iki gün geçerlidir:\n\n{link}\n\nBu isteği siz göndermediyseniz e-postayı yok sayın.",
    ),
    "es": (
        "DemoLens: confirma tu dirección de correo",
        "Abre este enlace para confirmar que la dirección de correo te pertenece. El enlace es válido durante dos días.\n\n{link}\n\nSi no lo solicitaste, ignora este mensaje.",
    ),
    "pt": (
        "DemoLens: confirme seu endereço de e-mail",
        "Abra o link para confirmar que este endereço pertence a você. O link é válido por 2 dias.\n\n{link}\n\nSe você não fez esta solicitação, ignore este e-mail.",
    ),
    "de": (
        "DemoLens: Bestätige deine E-Mail-Adresse",
        "Öffne den Link, um deine E-Mail-Adresse zu bestätigen. Er ist 2 Tage gültig.\n\n{link}\n\nWenn du das nicht angefordert hast, ignoriere diese E-Mail.",
    ),
    "fr": (
        "DemoLens : confirmez votre adresse e-mail",
        "Ouvrez le lien pour confirmer que cette adresse vous appartient. Le lien est valable 2 jours.\n\n{link}\n\nSi vous n’avez pas fait cette demande, ignorez cet e-mail.",
    ),
}


def make_token(user) -> str:
    return signing.dumps({"u": user.pk, "e": user.email.lower()}, salt=SALT)


class VerifyRequestView(APIView):
    """POST → email a confirmation link to the account's own address."""

    def post(self, request):
        u = request.user
        if not u.email:
            raise ValidationError({"detail": "This account has no email address.", "code": "no_email"})
        if u.email_verified:
            return Response({"verified": True})
        require_delivery()
        key = f"email-verify-req:{u.pk}"
        n = cache.get(key, 0)
        if n >= MAX_REQUESTS_PER_HOUR:
            return Response({"detail": "Too many requests. Try again later.", "code": "rate_limited"}, status=429)
        cache.set(key, n + 1, 3600)
        subject, body = TEXT[notification_language(u.language)]
        link = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={make_token(u)}"
        try:
            if send_mail(subject, body.format(link=link), settings.DEFAULT_FROM_EMAIL, [u.email], fail_silently=False):
                return Response({"verified": False, "sent": True})
        except Exception:  # noqa: BLE001
            pass
        raise ValidationError({"detail": "The email could not be sent right now.", "code": "send_failed"})


class VerifyConfirmView(APIView):
    """POST {token} → mark the address verified. Open to anyone holding a valid token (the link may open in another browser)."""
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        try:
            data = signing.loads(str(request.data.get("token") or ""), salt=SALT, max_age=MAX_AGE)
            u = User.objects.get(pk=data["u"], is_active=True)
        except (signing.BadSignature, User.DoesNotExist, KeyError, TypeError):
            raise ValidationError({"detail": "This link is invalid or has expired.", "code": "bad_token"})
        if u.email.lower() != data["e"]:
            raise ValidationError({"detail": "This link is invalid or has expired.", "code": "bad_token"})
        if not u.email_verified:
            u.email_verified = True
            u.save(update_fields=["email_verified"])
        return Response({"verified": True})
