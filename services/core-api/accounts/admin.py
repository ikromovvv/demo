from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Team, TeamMembership, User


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


class MembershipInline(admin.TabularInline):
    model = TeamMembership
    extra = 0


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "tag", "created_at")
    inlines = [MembershipInline]
