from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db import transaction

from .models import OAuthApp, Team, TeamMembership, User


@admin.register(User)
class DemoLensUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "steam_id", "faceit_nickname", "is_active", "date_joined")
    list_filter = ("role", "is_active", "language")
    search_fields = ("username", "email", "steam_id", "faceit_id", "faceit_nickname")
    fieldsets = UserAdmin.fieldsets + (
        ("DemoLens", {"fields": ("role", "steam_id", "faceit_id", "faceit_nickname", "show_steam_id", "language", "timezone",
                                  "profile_visibility", "match_visibility", "highlight_visibility",
                                  "stats_visibility", "ai_training_opt_in")}),
    )


class MembershipInlineForm(forms.ModelForm):
    class Meta:
        model = TeamMembership
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and "user" in self.fields:
            self.fields["user"].disabled = True


class MembershipInline(admin.TabularInline):
    model = TeamMembership
    form = MembershipInlineForm
    extra = 0


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "tag", "created_at")
    inlines = [MembershipInline]


@admin.register(OAuthApp)
class OAuthAppAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "client_id", "disabled", "created_at")
    list_filter = ("disabled",)
    search_fields = ("name", "client_id", "owner__username")
    fields = readonly_fields = ("name", "owner", "client_id", "redirect_uris", "disabled", "created_at")
    actions = ("disable_apps", "enable_apps")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_moderate_permission(self, request):
        return request.user.is_staff and request.user.has_perm("accounts.change_oauthapp")

    @transaction.atomic
    def _set_disabled(self, request, queryset, disabled):
        for app in queryset.filter(disabled=not disabled).order_by("pk").select_for_update():
            app.disabled = disabled
            app.save(update_fields=["disabled"])
            if disabled:
                app.invalidate_authorizations()
            self.log_change(request, app, "OAuth application disabled." if disabled else "OAuth application enabled.")

    @admin.action(permissions=["moderate"], description="Disable selected OAuth apps and revoke authorizations")
    def disable_apps(self, request, queryset):
        self._set_disabled(request, queryset, True)

    @admin.action(permissions=["moderate"], description="Enable selected OAuth apps")
    def enable_apps(self, request, queryset):
        self._set_disabled(request, queryset, False)
