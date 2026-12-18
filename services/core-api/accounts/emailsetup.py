"""Authenticated mailbox proof and first-password setup for linked accounts."""

from datetime import timedelta
from hashlib import sha256
from math import ceil
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import serializers
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import sessions
from .emails import notification_language, require_delivery
from .emailverify import TEXT as VERIFY_TEXT
from .models import EmailSetupChallenge, LoginSession, User
from .security import _check_password
from .serializers import MeSerializer

CODE_LIFETIME = timedelta(minutes=10)
RESEND_DELAY = timedelta(minutes=1)
SEND_WINDOW = timedelta(hours=1)
MAX_SENDS = 3
MAX_ATTEMPTS = 5

CODE_TEXT = {
    "en": "Your DemoLens verification code is {code}. It expires in 10 minutes. If you did not request it, ignore this email.",
    "uz": "DemoLens tasdiqlash kodingiz: {code}. Kod 10 daqiqa amal qiladi. Agar siz so‘ramagan bo‘lsangiz, bu xatga eʼtibor bermang.",
    "ru": "Ваш код подтверждения DemoLens: {code}. Он действует 10 минут. Если вы не запрашивали код, проигнорируйте письмо.",
    "tr": "DemoLens doğrulama kodunuz: {code}. Kod 10 dakika geçerlidir. Kodu siz istemediyseniz bu e-postayı yok sayın.",
    "es": "Tu código de verificación de DemoLens es {code}. Caduca en 10 minutos. Si no lo solicitaste, ignora el correo.",
    "pt": "O seu código de verificação do DemoLens é {code}. Expira em 10 minutos. Se não o solicitou, ignore este e-mail.",
    "de": "Dein DemoLens-Bestätigungscode lautet {code}. Er ist 10 Minuten gültig. Ignoriere die E-Mail, wenn du keinen Code angefordert hast.",
    "fr": "Votre code de vérification DemoLens est {code}. Il expire dans 10 minutes. Si vous ne l’avez pas demandé, ignorez ce message.",
}


def _locked_account_and_session(request):
    owner = User.objects.select_for_update().filter(pk=request.user.pk, is_active=True).first()
    if owner is not None:
        auth = request.auth
        if isinstance(auth, LoginSession) and LoginSession.objects.filter(pk=auth.pk, user=owner).exists():
            return owner, auth.key_hash
        if isinstance(auth, Token) and Token.objects.filter(pk=auth.pk, user=owner).exists():
            return owner, sha256(auth.key.encode()).hexdigest()
    raise NotAuthenticated()


def _code_hash(challenge, code):
    value = f"{challenge.user_id}:{challenge.email}:{challenge.sent_at.isoformat()}:{code}"
    return salted_hmac("email-setup-code", value, algorithm="sha256").hexdigest()


def _fresh_challenge(owner, session_key):
    return EmailSetupChallenge.objects.filter(
        user=owner, session_key=session_key, sent_at__gt=timezone.now() - CODE_LIFETIME,
    ).first()


def _address_unavailable():
    return ValidationError({"detail": "This address cannot be used for this account.", "code": "address_unavailable"})


def _address_taken(owner, email):
    return User.objects.filter(email__iexact=email).exclude(pk=owner.pk).exists()


class AccountSetupView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "account"


class EmailSetupRequestView(AccountSetupView):
    def post(self, request):
        email = serializers.EmailField(max_length=254).run_validation(request.data.get("email")).lower()
        require_delivery()
        with transaction.atomic():
            owner, session_key = _locked_account_and_session(request)
            if (owner.email and owner.email.lower() != email) or _address_taken(owner, email):
                raise _address_unavailable()
            if owner.email_verified and owner.has_usable_password():
                raise ValidationError({"detail": "This email is already verified.", "code": "already_verified"})
            now = timezone.now()
            challenge = EmailSetupChallenge.objects.filter(user=owner).first()
            code = f"{secrets.randbelow(1_000_000):06d}"
            if challenge is None:
                challenge = EmailSetupChallenge(user=owner, window_started_at=now, send_count=0)
            else:
                next_send = challenge.sent_at + RESEND_DELAY
                if challenge.window_started_at + SEND_WINDOW <= now:
                    challenge.window_started_at, challenge.send_count = now, 0
                elif challenge.send_count >= MAX_SENDS:
                    next_send = max(next_send, challenge.window_started_at + SEND_WINDOW)
                if next_send > now:
                    return Response({"detail": "Wait before requesting another code.", "code": "email_setup_rate_limited"},
                                    status=429, headers={"Retry-After": str(ceil((next_send - now).total_seconds()))})
                while constant_time_compare(challenge.code_hash, _code_hash(challenge, code)):
                    code = f"{secrets.randbelow(1_000_000):06d}"
            challenge.email = email
            challenge.session_key = session_key
            challenge.sent_at = now
            challenge.send_count += 1
            challenge.failed_attempts = 0
            challenge.confirmed = False
            challenge.code_hash = _code_hash(challenge, code)
            challenge.save()
        language = notification_language(owner.language)
        try:
            if send_mail(VERIFY_TEXT[language][0], CODE_TEXT[language].format(code=code), settings.DEFAULT_FROM_EMAIL,
                         [owner.email or email], fail_silently=False):
                return Response({"sent": True, "retry_after": int(RESEND_DELAY.total_seconds())})
        except Exception:
            pass
        EmailSetupChallenge.objects.filter(pk=challenge.pk, code_hash=challenge.code_hash).update(code_hash="")
        raise ValidationError({"detail": "The email could not be sent right now.", "code": "send_failed"})


class EmailSetupConfirmView(AccountSetupView):
    def post(self, request):
        code = request.data.get("code")
        if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdecimal():
            raise ValidationError({"detail": "Enter the six-digit code.", "code": "bad_code"})
        try:
            with transaction.atomic():
                owner, session_key = _locked_account_and_session(request)
                challenge = _fresh_challenge(owner, session_key)
                if challenge is None or not challenge.code_hash or challenge.confirmed:
                    raise ValidationError({"detail": "Request a new confirmation code.", "code": "code_expired"})
                if challenge.failed_attempts >= MAX_ATTEMPTS:
                    return Response({"detail": "Too many attempts. Request a new code.", "code": "code_locked"}, status=429)
                if not constant_time_compare(challenge.code_hash, _code_hash(challenge, code)):
                    challenge.failed_attempts += 1
                    challenge.save(update_fields=["failed_attempts"])
                    return Response({"detail": "That code is incorrect.", "code": "bad_code"}, status=400)
                if (owner.email and owner.email.lower() != challenge.email) or _address_taken(owner, challenge.email):
                    raise _address_unavailable()
                owner.email = owner.email or challenge.email
                owner.email_verified = True
                owner.save(update_fields=["email", "email_verified"])
                challenge.confirmed = True
                challenge.code_hash = ""
                challenge.save(update_fields=["confirmed", "code_hash"])
        except IntegrityError:
            raise _address_unavailable() from None
        return Response({"user": MeSerializer(owner).data, "password_setup": not owner.has_usable_password()})


class PasswordSetupView(AccountSetupView):
    def post(self, request):
        password = request.data.get("password")
        if not isinstance(password, str) or not 1 <= len(password) <= 128:
            raise ValidationError({"password": "Enter a password up to 128 characters."})
        with transaction.atomic():
            owner, session_key = _locked_account_and_session(request)
            if owner.has_usable_password():
                raise ValidationError({"detail": "Change your password in Security.", "code": "already_has_password"})
            challenge = _fresh_challenge(owner, session_key)
            if (not owner.email or not owner.email_verified or challenge is None or not challenge.confirmed
                    or challenge.email != owner.email.lower()):
                raise ValidationError({"detail": "Confirm your email with a new code first.", "code": "email_setup_required"})
            _check_password(owner, password)
            owner.set_password(password)
            owner.save(update_fields=["password"])
            challenge.delete()
            sessions.end_all(owner)
            token = sessions.issue(request, owner)
        return Response({"token": token, "user": MeSerializer(owner).data})
