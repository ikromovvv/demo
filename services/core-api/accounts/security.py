"""Password reset, password change and two-factor sign-in (spec §5.1).

* Reset: a one-hour signed link emailed to the account's address. The token is tied to the current password hash, so it works once
  and dies as soon as the password changes. The request always answers the same way, so it cannot be used to find out who has an
  account. A reset ends every login session of the account.
* Two-factor: authenticator-app codes (TOTP) plus 8 single-use recovery codes. When enabled, password sign-in and
  exchanges after Steam, FACEIT, Google or Discord sign-in require a second factor before creating a session.
"""
from __future__ import annotations

import hashlib
import secrets

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import sessions, totp
from .emails import notification_language, require_delivery

from .models import RecoveryCode, User

SALT = "password-reset"
MAX_AGE = 3600
PER_EMAIL_PER_HOUR = 3

TEXT = {
    "en": ("DemoLens: reset your password", "Someone (hopefully you) asked to reset the password of your DemoLens account.\nOpen this link within an hour to choose a new one:\n\n{link}\n\nIf it was not you, ignore this message: your password stays as it is."),
    "uz": ("DemoLens: parolni tiklash", "Kimdir (umid qilamizki, siz) DemoLens akkauntingiz parolini tiklashni soʻradi.\nYangi parol tanlash uchun bir soat ichida havolani oching:\n\n{link}\n\nAgar bu siz boʻlmasangiz, bu xatga eʼtibor bermang: parolingiz oʻzgarmaydi."),
    "ru": (
        "DemoLens: сброс пароля",
        "Получен запрос на сброс пароля вашего аккаунта DemoLens. Перейдите по ссылке в течение часа, чтобы задать новый пароль.\n\n{link}\n\nЕсли вы этого не запрашивали, проигнорируйте письмо. Пароль останется прежним.",
    ),
    "tr": (
        "DemoLens: parolanızı sıfırlayın",
        "DemoLens hesabınız için parola sıfırlama isteği alındı. Yeni parola belirlemek için bağlantıyı bir saat içinde açın:\n\n{link}\n\nBu isteği siz göndermediyseniz e-postayı yok sayın. Parolanız değişmez.",
    ),
    "es": (
        "DemoLens: restablece tu contraseña",
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta de DemoLens. Abre este enlace en el plazo de una hora para elegir una contraseña nueva.\n\n{link}\n\nSi no lo solicitaste, ignora este mensaje. Tu contraseña seguirá igual.",
    ),
    "pt": (
        "DemoLens: redefina sua senha",
        "Recebemos uma solicitação para redefinir a senha da sua conta DemoLens. Abra o link em até uma hora para escolher uma nova senha.\n\n{link}\n\nSe você não fez esta solicitação, ignore este e-mail. Sua senha continuará a mesma.",
    ),
    "de": (
        "DemoLens: Setze dein Passwort zurück",
        "Für dein DemoLens-Konto wurde ein neues Passwort angefordert. Öffne den Link innerhalb einer Stunde, um ein neues Passwort zu wählen.\n\n{link}\n\nWenn du das nicht angefordert hast, ignoriere diese E-Mail. Dein Passwort bleibt wie bisher.",
    ),
    "fr": (
        "DemoLens : réinitialisez votre mot de passe",
        "Nous avons reçu une demande de réinitialisation du mot de passe de votre compte DemoLens. Ouvrez le lien dans l’heure pour choisir un nouveau mot de passe.\n\n{link}\n\nSi vous n’avez pas fait cette demande, ignorez cet e-mail. Votre mot de passe restera le même.",
    ),
}


def _fingerprint(user) -> str:
    return hashlib.sha256((user.password or "").encode()).hexdigest()[:16]


def make_reset_token(user) -> str:
    return signing.dumps({"u": user.pk, "p": _fingerprint(user)}, salt=SALT)


def _check_password(user, password: str) -> None:
    try:
        validate_password(password, user)
    except DjangoValidationError as e:
        raise ValidationError({"password": list(e.messages)})


def _end_sessions(user) -> None:
    sessions.end_all(user)


class ForgotPasswordView(APIView):
    """POST {email} → identical responses for all addresses, even when email is disabled."""
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reset"

    def post(self, request):
        require_delivery()
        email = str(request.data.get("email") or "").strip().lower()
        if email and "@" in email:
            key = f"pw-reset:{email}"
            n = cache.get(key, 0)
            u = User.objects.filter(email__iexact=email, is_active=True).first()
            if u and n < PER_EMAIL_PER_HOUR:
                cache.set(key, n + 1, 3600)
                subject, body = TEXT[notification_language(u.language)]
                link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={make_reset_token(u)}"
                try:
                    send_mail(subject, body.format(link=link), settings.DEFAULT_FROM_EMAIL, [u.email], fail_silently=False)
                except Exception:  # noqa: BLE001  never reveal (or fail) based on what happened here
                    pass
        return Response({"sent": True})


class ResetPasswordView(APIView):
    """POST {token, password} → set a new password, end all sessions."""
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reset"

    def post(self, request):
        bad = ValidationError({"detail": "This link is invalid or has expired.", "code": "bad_token"})
        try:
            data = signing.loads(str(request.data.get("token") or ""), salt=SALT, max_age=MAX_AGE)
            u = User.objects.get(pk=data["u"], is_active=True)
        except (signing.BadSignature, User.DoesNotExist, KeyError, TypeError):
            raise bad
        if data.get("p") != _fingerprint(u):
            raise bad  # already used, or the password changed since
        password = str(request.data.get("password") or "")
        _check_password(u, password)
        u.set_password(password)
        fields = ["password"]
        if u.email and not u.email_verified:
            u.email_verified, fields = True, fields + ["email_verified"]  # they just proved they read that mailbox
        u.save(update_fields=fields)
        _end_sessions(u)
        return Response({"reset": True})


class ChangePasswordView(APIView):
    """POST {current, password} → change it; other sessions end, this one gets a fresh token."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"

    def post(self, request):
        u = request.user
        if not u.has_usable_password() or not u.check_password(str(request.data.get("current") or "")):
            raise ValidationError({"detail": "The current password is wrong.", "code": "bad_password"})
        password = str(request.data.get("password") or "")
        _check_password(u, password)
        u.set_password(password)
        u.save(update_fields=["password"])
        _end_sessions(u)
        return Response({"changed": True, "token": sessions.issue(request, u)})


# ------------------------------------------------------------------ two-factor

def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def new_recovery_codes(user, n: int = 8) -> list[str]:
    RecoveryCode.objects.filter(user=user).delete()
    codes = [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(n)]
    RecoveryCode.objects.bulk_create([RecoveryCode(user=user, code_hash=_hash(c)) for c in codes])
    return codes


def check_second_factor(user, code: str) -> bool:
    """A current authenticator code (each time step usable once) or an unused recovery code (burned when used)."""
    code = str(code or "").strip().lower()
    secret = totp.unseal(user.totp_secret) if user.totp_secret else None
    if secret:
        with transaction.atomic():
            locked = User.objects.select_for_update().get(pk=user.pk)
            step = totp.verify(secret, code, after_step=locked.totp_last_step)
            if step:
                User.objects.filter(pk=user.pk).update(totp_last_step=step)
                return True
    return bool(code) and RecoveryCode.objects.filter(user=user, code_hash=_hash(code), used_at__isnull=True).update(used_at=timezone.now()) == 1


def login_check(user, otp) -> None:
    """Check the second factor after password or external identity verification."""
    if not user.totp_enabled:
        return
    if not otp:
        raise ValidationError({"detail": "Enter the code from your authenticator app.", "code": "otp_required"})
    key = f"otp-fail:{user.pk}"
    fails = cache.get(key, 0)
    if fails >= 5:
        raise ValidationError({"detail": "Too many wrong codes. Try again in 15 minutes.", "code": "otp_locked"})
    if not check_second_factor(user, otp):
        cache.set(key, fails + 1, 900)
        raise ValidationError({"detail": "That code is not right.", "code": "otp_invalid"})
    cache.delete(key)


class TwoFactorStatusView(APIView):
    def get(self, request):
        u = request.user
        return Response({"enabled": u.totp_enabled, "recovery_left": RecoveryCode.objects.filter(user=u, used_at__isnull=True).count() if u.totp_enabled else 0,
                         "has_password": u.has_usable_password()})


class TwoFactorSetupView(APIView):
    """POST → a new secret (not active until confirmed with a code)."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"

    def post(self, request):
        u = request.user
        if u.totp_enabled:
            raise ValidationError({"detail": "Two-factor sign-in is already on.", "code": "already_enabled"})
        secret = totp.new_secret()
        User.objects.filter(pk=u.pk).update(totp_secret=totp.seal(secret))
        return Response({"secret": secret, "uri": totp.uri(secret, u.email or u.username)})


class TwoFactorEnableView(APIView):
    """POST {code} → turn it on and hand out the recovery codes (shown only now)."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"

    def post(self, request):
        u = request.user
        secret = totp.unseal(u.totp_secret) if u.totp_secret else None
        if u.totp_enabled or not secret:
            raise ValidationError({"detail": "Start the setup first.", "code": "no_setup"})
        step = totp.verify(secret, request.data.get("code"))
        if not step:
            raise ValidationError({"detail": "That code is not right.", "code": "otp_invalid"})
        User.objects.filter(pk=u.pk).update(totp_enabled=True, totp_last_step=step)
        return Response({"enabled": True, "recovery_codes": new_recovery_codes(u)})


class TwoFactorDisableView(APIView):
    """POST {password, code} → turn it off. Needs the password (when the account has one) and a valid code, so a stolen session cannot."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"

    def post(self, request):
        u = request.user
        if not u.totp_enabled:
            return Response({"enabled": False})
        if u.has_usable_password() and not authenticate(username=u.username, password=str(request.data.get("password") or "")):
            raise ValidationError({"detail": "The password is wrong.", "code": "bad_password"})
        if not check_second_factor(u, request.data.get("code")):
            raise ValidationError({"detail": "That code is not right.", "code": "otp_invalid"})
        User.objects.filter(pk=u.pk).update(totp_enabled=False, totp_secret="", totp_last_step=0)
        RecoveryCode.objects.filter(user=u).delete()
        return Response({"enabled": False})
