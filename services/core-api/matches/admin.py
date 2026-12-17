from django.contrib import admin, messages

from .models import AuditLog, Clip, Demo, DemoUpload, Highlight, Match, PlayerMatchStat


class UploadInline(admin.TabularInline):
    model = DemoUpload
    extra = 0
    raw_id_fields = ("user",)
    readonly_fields = ("created_at",)


@admin.register(Demo)
class DemoAdmin(admin.ModelAdmin):
    list_display = ("id", "original_name", "status", "source", "size_bytes", "attempts", "parser_version", "created_at")
    list_filter = ("status", "source", "parser_version")
    search_fields = ("original_name", "sha256")
    readonly_fields = ("sha256", "created_at", "processed_at", "error", "parse_attempts", "parse_lease_until",
                       "parse_retry_at", "parse_notification_pending")
    inlines = [UploadInline]
    actions = ["reprocess"]

    @admin.action(description="Reprocess selected demos with the current parser")
    def reprocess(self, request, queryset):
        from .tasks import dispatch_demo

        n = 0
        for demo in queryset:
            Demo.objects.filter(pk=demo.pk).update(status=Demo.Status.DOWNLOADED)
            dispatch_demo(demo.pk)
            n += 1
        self.message_user(request, f"Queued {n} demo(s) for reprocessing.", messages.SUCCESS)


class PlayerInline(admin.TabularInline):
    model = PlayerMatchStat
    extra = 0
    fields = ("name", "steamid", "user", "kills", "deaths", "assists", "adr", "rating")
    readonly_fields = fields
    can_delete = False
    show_change_link = True


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("id", "map_name", "rounds_played", "verification", "risk_score", "review_status", "demo", "created_at")
    list_filter = ("verification", "review_status", "map_name")
    readonly_fields = ("risk_score", "risk_flags")
    actions = ["clear_review", "flag_review", "rescore"]

    def _review(self, request, queryset, status_):
        for m in queryset:
            AuditLog.objects.create(actor=request.user, action=f"review:{status_}", match=m,
                                    detail={"from": m.review_status, "risk_score": m.risk_score, "flags": [f["code"] for f in m.risk_flags]})
            Match.objects.filter(pk=m.pk).update(review_status=status_)
        self.message_user(request, f"{queryset.count()} match(es) marked {status_}.", messages.SUCCESS)

    @admin.action(description="Review: mark as cleared (genuine)")
    def clear_review(self, request, queryset):
        self._review(request, queryset, "cleared")

    @admin.action(description="Review: flag as suspicious")
    def flag_review(self, request, queryset):
        self._review(request, queryset, "flagged")

    @admin.action(description="Recompute risk score")
    def rescore(self, request, queryset):
        from . import integrity

        for m in queryset:
            integrity.refresh(m)
        self.message_user(request, f"Rescored {queryset.count()} match(es).", messages.SUCCESS)
    search_fields = ("demo__original_name", "demo__sha256", "players__name", "players__steamid")
    raw_id_fields = ("demo",)
    exclude = ("kills",)  # large event list; inspect through the API instead
    inlines = [PlayerInline]


@admin.register(PlayerMatchStat)
class PlayerMatchStatAdmin(admin.ModelAdmin):
    list_display = ("name", "steamid", "match", "user", "kills", "deaths", "adr", "rating")
    search_fields = ("name", "steamid")
    raw_id_fields = ("match", "user")


@admin.register(Highlight)
class HighlightAdmin(admin.ModelAdmin):
    list_display = ("type", "match", "round_number", "steamid", "label", "feedback")
    list_filter = ("type", "feedback")
    search_fields = ("steamid", "label")
    raw_id_fields = ("match",)


admin.site.register(DemoUpload, list_display=("demo", "user", "created_at"), raw_id_fields=("demo", "user"))


@admin.register(Clip)
class ClipAdmin(admin.ModelAdmin):
    list_display = ["id", "match", "kind", "round_number", "player_name", "status", "attempts", "agent", "created_at"]
    list_filter = ["status", "kind"]
    search_fields = ["player_name", "steamid"]
    raw_id_fields = ["match", "requested_by"]
    readonly_fields = ["created_at", "finished_at", "claimed_at"]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: an audit trail that can be edited is not one."""
    list_display = ("created_at", "actor", "action", "match")
    list_filter = ("action",)
    raw_id_fields = ("match",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
