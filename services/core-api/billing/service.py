"""Manage Pro access periods and record confirmed provider ledger events."""
from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from accounts.models import User
from accounts.notifications import notify

from .models import LedgerEntry, Subscription

MAX_DAYS = 3660
MAX_AMOUNT_MINOR = 2**63 - 1
GRANT_KINDS = {
    Subscription.Source.ADMIN: LedgerEntry.Kind.ADMIN,
    Subscription.Source.PROMO: LedgerEntry.Kind.PROMO,
    Subscription.Source.PROVIDER: LedgerEntry.Kind.PAYMENT,
}


def _valid_currency(currency: str) -> bool:
    return (
        isinstance(currency, str) and len(currency) == 3
        and currency.isascii() and currency.isalpha() and currency.isupper()
    )


def _valid_provider_ref(reference: str | None) -> bool:
    return (
        isinstance(reference, str) and 1 <= len(reference) <= 100
        and all(char.isprintable() and not char.isspace() for char in reference)
    )


def _check_ledger_replay(entry: LedgerEntry, fields: dict) -> None:
    if any(getattr(entry, field) != value for field, value in fields.items()):
        raise ValueError("provider reference conflicts with an existing ledger entry")


def active(sub: Subscription | None) -> bool:
    return bool(sub and sub.period_end > timezone.now())


@transaction.atomic
def grant(user, days: int, source: str, kind: str, note: str = "", amount_minor: int = 0, currency: str = "", provider_ref: str | None = None):
    """Extend Pro access once per provider reference and atomically record the grant."""
    if type(days) is not int or not 0 < days <= MAX_DAYS:
        raise ValueError("days out of range")
    if type(amount_minor) is not int or not 0 <= amount_minor <= MAX_AMOUNT_MINOR:
        raise ValueError("amount_minor out of range")
    if not isinstance(source, str) or source not in GRANT_KINDS or GRANT_KINDS[source] != kind:
        raise ValueError("invalid grant source and kind")
    if currency != "" and not _valid_currency(currency):
        raise ValueError("invalid currency code")
    if source == Subscription.Source.PROVIDER:
        if not _valid_provider_ref(provider_ref):
            raise ValueError("invalid provider reference")
        if amount_minor and not currency:
            raise ValueError("currency is required for paid grants")
    elif provider_ref is not None or amount_minor or currency:
        raise ValueError("free grants cannot include payment fields")

    owner = User.objects.select_for_update().get(pk=user.pk)
    sub = Subscription.objects.select_for_update().filter(user=owner).first()
    ledger_fields = dict(user_id=owner.pk, kind=kind, days=days, amount_minor=amount_minor, currency=currency)
    if provider_ref is not None:
        entry, created = LedgerEntry.objects.get_or_create(
            provider_ref=provider_ref, defaults={**ledger_fields, "note": note[:200]},
        )
        if not created:
            _check_ledger_replay(entry, ledger_fields)
            user.role = owner.role
            return None
    else:
        LedgerEntry.objects.create(**ledger_fields, note=note[:200])

    now = timezone.now()
    base = max(now, sub.period_end) if sub else now
    end = base + timedelta(days=days)
    if sub:
        sub.period_end, sub.source, sub.cancel_at_period_end = end, source, False
        sub.save(update_fields=["period_end", "source", "cancel_at_period_end"])
    else:
        sub = Subscription.objects.create(user=owner, period_end=end, source=source)
    if owner.role == User.Role.USER:
        owner.role = User.Role.PRO
        owner.save(update_fields=["role"])
    user.role = owner.role
    return sub


@transaction.atomic
def record_refund(
    user, payment_ref: str, refund_ref: str, amount_minor: int, currency: str,
) -> LedgerEntry | None:
    """Record a refund already confirmed by the provider. Return None for an exact replay."""
    if not _valid_provider_ref(payment_ref) or not _valid_provider_ref(refund_ref) or refund_ref == payment_ref:
        raise ValueError("invalid refund references")
    if type(amount_minor) is not int or not 0 < amount_minor <= MAX_AMOUNT_MINOR:
        raise ValueError("refund amount out of range")
    if not _valid_currency(currency):
        raise ValueError("invalid currency code")

    owner = User.objects.select_for_update().get(pk=user.pk)
    payment = LedgerEntry.objects.select_for_update().filter(
        user=owner, provider_ref=payment_ref, kind=LedgerEntry.Kind.PAYMENT,
        amount_minor__gt=0, currency=currency,
    ).first()
    if payment is None:
        raise ValueError("matching payment is unavailable")

    fields = dict(
        user_id=owner.pk, kind=LedgerEntry.Kind.REFUND, days=0, amount_minor=amount_minor,
        currency=currency, refunded_payment_id=payment.pk,
    )
    existing = LedgerEntry.objects.filter(provider_ref=refund_ref).first()
    if existing is not None:
        _check_ledger_replay(existing, fields)
        return None

    # A legacy or orphaned refund might already count against this payment.
    if LedgerEntry.objects.filter(user=owner, kind=LedgerEntry.Kind.REFUND, refunded_payment__isnull=True).exists():
        raise ValueError("refund history must be reconciled")

    refunded = payment.refunds.filter(kind=LedgerEntry.Kind.REFUND).aggregate(
        total=Sum("amount_minor", default=0),
    )["total"]
    if refunded + amount_minor > payment.amount_minor:
        raise ValueError("refund exceeds original payment")

    entry, created = LedgerEntry.objects.get_or_create(provider_ref=refund_ref, defaults=fields)
    if not created:
        # Another account can claim the same provider reference while this owner is locked.
        _check_ledger_replay(entry, fields)
        return None
    return entry


@transaction.atomic
def _expire_subscription(user_id: int) -> bool:
    owner = User.objects.select_for_update().filter(pk=user_id, role=User.Role.PRO).first()
    if owner is None:
        return False
    sub = Subscription.objects.select_for_update().filter(user_id=user_id).first()
    if sub is None or active(sub):
        return False
    owner.role = User.Role.USER
    owner.save(update_fields=["role"])
    notify(owner, "pro_ended", url="/pro", dedupe_key=f"pro-ended-{sub.pk}-{sub.period_end:%Y%m%d}",
           enqueue_delivery=True)
    return True


def expire_due() -> int:
    """Downgrade expired subscriptions after rechecking each account under the grant lock order."""
    candidates = Subscription.objects.filter(period_end__lte=timezone.now(), user__role=User.Role.PRO)
    return sum(_expire_subscription(user_id) for user_id in candidates.values_list("user_id", flat=True).iterator())
