"""Plan entitlements (spec §7). Billing comes later (§7.2), so a plan is just the account's `role`: user = Free, pro/admin = Pro.
This module is the single place that says what each plan may do, so a payment provider can later flip the role and nothing else
changes. The numbers below are PLACEHOLDERS: the spec leaves exact limits to storage-cost and legal review (§7.4).

Quotas never delete anything: when one is reached the action is refused with a clear message and the data stays."""
from __future__ import annotations

from django.conf import settings
from django.db.models import Sum
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User

GB = 1024 ** 3
WARN_AT = 0.8

PLANS = {
    "free": {"api_keys": 3, "webhooks": 2, "ai_budget_x": 1, "storage_bytes": 5 * GB},
    "pro": {"api_keys": 10, "webhooks": 5, "ai_budget_x": 5, "storage_bytes": 50 * GB},
}


def plan_of(user) -> str:
    return "pro" if user.role in (User.Role.PRO, User.Role.ADMIN) else "free"


def limit(user, key: str):
    return PLANS[plan_of(user)][key]


def ai_budget_usd(user) -> float:
    return float(settings.AI_MONTHLY_BUDGET_USD) * limit(user, "ai_budget_x")


def storage_used(user) -> int:
    """Raw-demo bytes of every demo this user uploaded or imported (a demo shared with others counts for each uploader)."""
    from matches.models import Demo

    return Demo.objects.filter(uploads__user=user).exclude(file="").exclude(file__isnull=True).aggregate(n=Sum("size_bytes"))["n"] or 0


def storage_check(user, incoming: int) -> str | None:
    """None if `incoming` more bytes fit, else the message to show."""
    quota = limit(user, "storage_bytes")
    if storage_used(user) + incoming > quota:
        return (f"Your storage is full ({storage_used(user) / GB:.1f} of {quota / GB:.0f} GB). Nothing was deleted; "
                "remove demos you no longer need or upgrade to Pro for more space.")
    return None


def _meter(used: float, quota: float) -> dict:
    return {"used": used, "limit": quota, "warn": quota > 0 and used / quota >= WARN_AT, "full": used >= quota}


class EntitlementsView(APIView):
    """GET → my plan, its limits and my current usage, with a warning flag at 80% (spec §7.3/§7.4: transparent usage)."""

    def get(self, request):
        from aigw import gateway

        u = request.user
        return Response({
            "plan": plan_of(u),
            "storage": _meter(storage_used(u), limit(u, "storage_bytes")),
            "api_keys": _meter(u.api_keys.filter(revoked_at__isnull=True).count(), limit(u, "api_keys")),
            "webhooks": _meter(u.webhooks.count(), limit(u, "webhooks")),
            "ai_usd": _meter(float(gateway.month_spend(u)), ai_budget_usd(u)),
            "credits": u.credits,
            "billing": "not_available",  # honest: no payment provider is integrated (spec §7.2)
        })
