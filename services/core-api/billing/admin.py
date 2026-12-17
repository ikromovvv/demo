from django.contrib import admin, messages

from . import service
from .models import LedgerEntry, PromoCode, Subscription, TeamRenderGrant


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "period_end", "source", "cancel_at_period_end")
    search_fields = ("user__username", "user__email")
    actions = ["add_30_days", "add_365_days"]
    readonly_fields = ("user", "period_end", "source", "cancel_at_period_end", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        # Keep the changelist grant actions available to authorized operators.
        return obj is None and super().has_change_permission(request, obj)

    def _add(self, request, queryset, days):
        for s in queryset:
            service.grant(s.user, days, s.Source.ADMIN, LedgerEntry.Kind.ADMIN, note=f"Granted by {request.user.username}")
        self.message_user(request, f"Added {days} days to {queryset.count()} subscription(s).", messages.SUCCESS)

    @admin.action(permissions=["change"], description="Add 30 days of Pro")
    def add_30_days(self, request, queryset):
        self._add(request, queryset, 30)

    @admin.action(permissions=["change"], description="Add 365 days of Pro")
    def add_365_days(self, request, queryset):
        self._add(request, queryset, 365)


@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "days", "used", "max_uses", "expires_at", "active", "note")
    readonly_fields = ("used",)

    def save_model(self, request, obj, form, change):
        obj.code = obj.code.strip().upper()
        if change:
            # A redemption can increment used between form loading and saving.
            obj.save(update_fields=form.changed_data)
        else:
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


@admin.register(TeamRenderGrant)
class TeamRenderGrantAdmin(admin.ModelAdmin):
    list_display = ("user", "membership_team", "expires_at", "revoked_at")
    list_select_related = ("user", "membership__team")
    raw_id_fields = ("membership",)
    search_fields = ("user__username", "membership__team__name")
    exclude = ("user",)

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_readonly_fields(self, request, obj=None):
        return ("membership",) if obj else ()

    @admin.display(description="Team", ordering="membership__team__name")
    def membership_team(self, obj):
        return obj.membership.team

    def save_model(self, request, obj, form, change):
        if not change:
            obj.user_id = obj.membership.user_id
        super().save_model(request, obj, form, change)
