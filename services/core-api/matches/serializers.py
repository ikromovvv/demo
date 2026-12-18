from rest_framework import serializers

from .models import Clip, Demo, Highlight, Match, PlayerMatchStat, Round


HEADLINE_HIGHLIGHT_TYPES = ("ace", "4k", "3k", "clutch")


def public_demo_error(status):
    return "Demo analysis failed. Please retry or contact support." if status == Demo.Status.FAILED else ""


class DemoSerializer(serializers.ModelSerializer):
    original_name = serializers.CharField(source="public_name", read_only=True)
    error = serializers.SerializerMethodField()

    def get_error(self, obj):
        return public_demo_error(obj.status)

    match_id = serializers.SerializerMethodField()

    class Meta:
        model = Demo
        fields = ["id", "original_name", "size_bytes", "sha256", "source", "status", "error", "parser_version",
                  "created_at", "processed_at", "match_id"]

    def get_match_id(self, obj):
        return getattr(getattr(obj, "match", None), "id", None)


class PlayerStatSerializer(serializers.ModelSerializer):
    is_me = serializers.SerializerMethodField()

    class Meta:
        model = PlayerMatchStat
        exclude = ["match", "user"]

    def get_is_me(self, obj):
        req = self.context.get("request")
        return bool(req and obj.user_id and obj.user_id == req.user.id)


class RoundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Round
        exclude = ["match", "id"]


class HighlightSerializer(serializers.ModelSerializer):
    class Meta:
        model = Highlight
        exclude = ["match"]
        read_only_fields = [f.name for f in Highlight._meta.fields if f.name != "feedback"]


class MatchListSerializer(serializers.ModelSerializer):
    demo = DemoSerializer(read_only=True)

    class Meta:
        model = Match
        fields = ["id", "map_name", "rounds_played", "side_round_wins", "teams", "duration_seconds",
                  "verification", "played_at", "created_at", "demo", "top_highlights", "mine", "clips"]

    top_highlights = serializers.SerializerMethodField()
    mine = serializers.SerializerMethodField()
    clips = serializers.SerializerMethodField()

    def get_mine(self, obj):
        """The requesting user's own line in this match (null if they are not in it)."""
        req = self.context.get("request")
        if not req or not req.user.is_authenticated:
            return None
        players = getattr(obj, "list_players", None)
        if players is None:
            players = obj.players.all()
        for p in players:
            if p.user_id == req.user.id or (req.user.steam_id and p.steamid == req.user.steam_id):
                return {"steamid": p.steamid, "kills": p.kills, "deaths": p.deaths, "assists": p.assists, "rating": p.rating}
        return None

    def get_clips(self, obj):
        req = self.context.get("request")
        if not req or not req.user.is_authenticated:
            return 0
        if hasattr(obj, "list_clip_count"):
            return obj.list_clip_count
        return obj.clips.filter(requested_by_id=req.user.pk, status=Clip.Status.READY).count()

    def get_top_highlights(self, obj):
        """Counts of the headline moment types, for list cards."""
        if hasattr(obj, "list_highlight_counts"):
            return obj.list_highlight_counts
        counts = {}
        for h in obj.highlights.all():
            if h.type in HEADLINE_HIGHLIGHT_TYPES:
                counts[h.type] = counts.get(h.type, 0) + 1
        return counts


class MatchDetailSerializer(MatchListSerializer):
    players = PlayerStatSerializer(many=True, read_only=True)
    rounds = RoundSerializer(many=True, read_only=True)
    highlights = HighlightSerializer(many=True, read_only=True)

    class Meta(MatchListSerializer.Meta):
        fields = MatchListSerializer.Meta.fields + [
            "tickrate", "server_name", "rating_formula", "warnings", "provenance", "players", "rounds", "highlights",
            "kills",
        ]
