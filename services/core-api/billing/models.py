from django.conf import settings
from django.db import models


class Subscription(models.Model):
    """A user's Pro access period. No payment provider is connected (spec §7.2): access comes from promo codes or an admin grant, and
    `source` records which. A provider adapter would create/extend the same row, so nothing else has to change."""
    class Source(models.TextChoices):
        PROMO = "promo"
        ADMIN = "admin"
        PROVIDER = "provider"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscription")
    period_end = models.DateTimeField()
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.ADMIN)
    cancel_at_period_end = models.BooleanField(default=False)  # nothing renews today; the flag is what a provider would honour
    created_at = models.DateTimeField(auto_now_add=True)


class PromoCode(models.Model):
    code = models.CharField(max_length=32, unique=True)  # stored upper-case
    days = models.PositiveSmallIntegerField(help_text="Days of Pro it grants")
    max_uses = models.PositiveIntegerField(default=1)
    used = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code


class LedgerEntry(models.Model):
    """Payment/grant history shown to the user (spec §7.2: payment history). `amount_minor` is 0 for free grants; a provider would
    record real amounts with its reference, unique so a repeated webhook cannot credit twice."""
    class Kind(models.TextChoices):
        PROMO = "promo"
        ADMIN = "admin"
        PAYMENT = "payment"
        REFUND = "refund"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ledger")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    days = models.IntegerField(default=0)
    amount_minor = models.BigIntegerField(default=0)
    currency = models.CharField(max_length=3, blank=True)
    note = models.CharField(max_length=200, blank=True)
    provider_ref = models.CharField(max_length=100, null=True, blank=True, unique=True)
    refunded_payment = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="refunds",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class PromoRedemption(models.Model):
    code = models.ForeignKey(PromoCode, on_delete=models.CASCADE, related_name="redemptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["code", "user"], name="one_redemption_per_user")]


class TeamRenderGrantQuerySet(models.QuerySet):
    def active(self, at):
        return self.filter(expires_at__gt=at, revoked_at__isnull=True, user_id=models.F("membership__user_id"))


class TeamRenderGrant(models.Model):
    """An explicit shared-operator render priority grant for a team member."""

    membership = models.OneToOneField(
        "accounts.TeamMembership", on_delete=models.CASCADE, related_name="render_grant",
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    objects = TeamRenderGrantQuerySet.as_manager()
