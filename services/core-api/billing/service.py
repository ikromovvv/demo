"""Pro access periods. Everything that changes a plan goes through here, so a payment provider only has to call `grant`."""
from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.notifications import notify

from .models import LedgerEntry, Subscription

MAX_DAYS = 3660
MAX_AMOUNT_MINOR = 2**63 - 1


def active(sub: Subscription | None) -> bool:
    return bool(sub and sub.period_end > timezone.now())


@transaction.atomic
def grant(user, days: int, source: str, kind: str, note: str = "", amount_minor: int = 0, currency: str = "", provider_ref: str | None = None):
    """Extend Pro access once per provider reference and atomically record the grant."""
    if type(days) is not int or not 0 < days <= MAX_DAYS:
        raise ValueError("days out of range")
    if type(amount_minor) is not int or not 0 <= amount_minor <= MAX_AMOUNT_MINOR:
        raise ValueError("amount_minor out of range")
    if not isinstance(currency, str) or (currency and not (
        len(currency) == 3 and currency.isascii() and currency.isalpha() and currency.isupper()
    )):
        raise ValueError("invalid currency code")
    if source == Subscription.Source.PROVIDER:
        if kind != LedgerEntry.Kind.PAYMENT:
            raise ValueError("only provider payments can grant Pro access")
        if (not isinstance(provider_ref, str) or not 1 <= len(provider_ref) <= 100
                or any(char.isspace() or not char.isprintable() for char in provider_ref)):
            raise ValueError("invalid provider reference")
    elif provider_ref is not None:
        raise ValueError("provider reference is reserved for provider grants")

    owner = User.objects.select_for_update().get(pk=user.pk)
    sub = Subscription.objects.select_for_update().filter(user=owner).first()
    ledger_fields = dict(user_id=owner.pk, kind=kind, days=days, amount_minor=amount_minor, currency=currency)
    if provider_ref is not None:
        entry, created = LedgerEntry.objects.get_or_create(
            provider_ref=provider_ref, defaults={**ledger_fields, "note": note[:200]},
        )
        if not created:
            if any(getattr(entry, field) != value for field, value in ledger_fields.items()):
                raise ValueError("provider reference conflicts with an existing grant")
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
