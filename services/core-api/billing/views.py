from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.entitlements import PLANS, plan_of

from . import service
from .models import LedgerEntry, PromoCode, PromoRedemption, Subscription, TeamRenderGrant


def _state(user) -> dict:
    sub = Subscription.objects.filter(user=user).first()
    plan = plan_of(user)
    operator_queue_tier = None
    if getattr(settings, "RENDER_QUEUE_AGING_SECONDS", 0) > 0:
        has_team_grant = (
            TeamRenderGrant.objects.active(timezone.now()).filter(user_id=user.pk).exists()
        )
        operator_queue_tier = "team" if has_team_grant else plan
    return {
        "plan": plan,
        "operator_queue_tier": operator_queue_tier,
        "subscription": ({"active": service.active(sub), "period_end": sub.period_end, "source": sub.source,
                          "cancel_at_period_end": sub.cancel_at_period_end} if sub else None),
        "history": [{"id": e.id, "kind": e.kind, "days": e.days, "amount_minor": e.amount_minor, "currency": e.currency,
                     "note": e.note, "created_at": e.created_at} for e in LedgerEntry.objects.filter(user=user)[:50]],
        "plans": PLANS,
        "provider": None,  # honest: no payment provider is connected, so there is nothing to buy yet (spec §7.2)
    }


class BillingView(APIView):
    def get(self, request):
        return Response(_state(request.user))


class RedeemView(APIView):
    """POST billing/promo {code} → Pro days. One use per person per code; failed guesses are rate-limited by the throttle."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "promo"

    def post(self, request):
        code = str(request.data.get("code") or "").strip().upper()
        if not 3 <= len(code) <= 32:
            raise ValidationError({"detail": "Enter a promo code.", "code": "promo_invalid"})
        with transaction.atomic():
            p = PromoCode.objects.select_for_update().filter(code=code).first()
            bad = (p is None or not p.active or p.used >= p.max_uses or (p.expires_at and p.expires_at <= timezone.now()))
            if bad:  # one message for every reason, so codes cannot be probed
                raise ValidationError({"detail": "This code is not valid.", "code": "promo_invalid"})
            if PromoRedemption.objects.filter(code=p, user=request.user).exists():
                raise ValidationError({"detail": "You already used this code.", "code": "promo_used"})
            PromoRedemption.objects.create(code=p, user=request.user)
            PromoCode.objects.filter(pk=p.pk).update(used=F("used") + 1)
            service.grant(request.user, p.days, Subscription.Source.PROMO, LedgerEntry.Kind.PROMO, note=f"Promo {p.code}")
        return Response(_state(request.user))


class CancelView(APIView):
    """POST billing/cancel | billing/resume {…}: stop or restore renewal. Access always runs to the end of the paid period."""
    resume = False

    def post(self, request):
        sub = Subscription.objects.filter(user=request.user).first()
        if not service.active(sub):
            raise ValidationError({"detail": "You have no active Pro period.", "code": "no_subscription"})
        Subscription.objects.filter(pk=sub.pk).update(cancel_at_period_end=not self.resume)
        return Response(_state(request.user))
