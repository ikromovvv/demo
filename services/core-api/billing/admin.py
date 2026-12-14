from django.contrib import admin, messages

from . import service
from .models import LedgerEntry, PromoCode, Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "period_end", "source", "cancel_at_period_end")
    search_fields = ("user__username", "user__email")
    actions = ["add_30_days", "add_365_days"]

    def _add(self, request, queryset, days):
        for s in queryset:
            service.grant(s.user, days, s.Source.ADMIN, LedgerEntry.Kind.ADMIN, note=f"Granted by {request.user.username}")
        self.message_user(request, f"Added {days} days to {queryset.count()} subscription(s).", messages.SUCCESS)

    @admin.action(description="Add 30 days of Pro")
    def add_30_days(self, request, queryset):
        self._add(request, queryset, 30)

    @admin.action(description="Add 365 days of Pro")
    def add_365_days(self, request, queryset):
        self._add(request, queryset, 365)


@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "days", "used", "max_uses", "expires_at", "active", "note")
    readonly_fields = ("used",)

    def save_model(self, request, obj, form, change):
        obj.code = obj.code.strip().upper()
        super().save_model(request, obj, form, change)


@admin.register(LedgerEntry)
class LedgerAdmin(admin.ModelAdmin):
    """Read-only: a payment history that can be edited is not one."""
    list_display = ("user", "kind", "days", "amount_minor", "currency", "note", "created_at")
    search_fields = ("user__username",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
