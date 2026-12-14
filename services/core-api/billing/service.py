"""Pro access periods. Everything that changes a plan goes through here, so a payment provider only has to call `grant`."""
from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.notifications import notify

from .models import LedgerEntry, Subscription

MAX_DAYS = 3660


def active(sub: Subscription | None) -> bool:
    return bool(sub and sub.period_end > timezone.now())


@transaction.atomic
def grant(user, days: int, source: str, kind: str, note: str = "", amount_minor: int = 0, currency: str = "", provider_ref: str | None = None):
    """Extend (or start) the user's Pro period by `days` from the later of now and the current end, record it, and make the account Pro.
    A repeated `provider_ref` is ignored (returns None), so a retried webhook cannot credit twice."""
    if not 0 < days <= MAX_DAYS:
        raise ValueError("days out of range")
    if provider_ref and LedgerEntry.objects.filter(provider_ref=provider_ref).exists():
        return None
    now = timezone.now()
    sub = Subscription.objects.select_for_update().filter(user=user).first()
    base = max(now, sub.period_end) if sub else now
    end = base + timedelta(days=days)
    if sub:
        sub.period_end, sub.source, sub.cancel_at_period_end = end, source, False
        sub.save(update_fields=["period_end", "source", "cancel_at_period_end"])
    else:
        sub = Subscription.objects.create(user=user, period_end=end, source=source)
    LedgerEntry.objects.create(user=user, kind=kind, days=days, note=note[:200], amount_minor=amount_minor, currency=currency, provider_ref=provider_ref)
    if user.role == User.Role.USER:
        User.objects.filter(pk=user.pk).update(role=User.Role.PRO)
        user.role = User.Role.PRO  # keep the caller's in-memory object in step
    return sub


def expire_due() -> int:
    """Back to Free for accounts whose period ended. Only accounts that have a subscription row are touched: a Pro or admin role
    given by hand (no row) stays. Nothing the user stored is deleted; quotas just refuse new uploads (accounts/entitlements.py)."""
    n = 0
    for sub in Subscription.objects.filter(period_end__lte=timezone.now(), user__role=User.Role.PRO).select_related("user"):
        User.objects.filter(pk=sub.user_id, role=User.Role.PRO).update(role=User.Role.USER)
        notify(sub.user, "pro_ended", url="/pro", dedupe_key=f"pro-ended-{sub.pk}-{sub.period_end:%Y%m%d}")
        n += 1
    return n
