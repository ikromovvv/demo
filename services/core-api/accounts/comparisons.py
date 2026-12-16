"""Private player and team comparisons over an identical UTC playing window."""

import re
from datetime import timedelta

from django.db.models import Avg, Count, Exists, OuterRef, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from matches.models import DemoUpload, PlayerMatchStat

from .friends import blocked_ids
from .models import TeamMembership

FORMULA = "hltv_1_0"
WINDOWS = {"7", "30", "90"}
R = TeamMembership.Role


def _id(params, field):
    value = params.get(field, "")
    if not re.fullmatch(r"[1-9][0-9]{0,18}", value) or int(value) >= 2**63:
        raise ValidationError({field: "Use a valid ID."})
    return int(value)


def _managed_team(user, team_id):
    membership = get_object_or_404(
        TeamMembership.objects.select_related("team").only("team__name", "role"),
        user=user, team_id=team_id,
    )
    if membership.role not in (R.OWNER, R.COACH):
        raise PermissionDenied("Only the owner and coaches can compare team statistics.")
    return membership.team


def _roster(team_id, blocked):
    return (
        TeamMembership.objects.filter(team_id=team_id, share_stats=True, user__is_active=True)
        .exclude(role=R.COACH).exclude(user_id__in=blocked)
    )


def _ratio(numerator, denominator, places, scale=1):
    return round(scale * numerator / denominator, places) if denominator else None


def _average(value):
    return round(value, 2) if value is not None else None


def _side(entity_id, name, roster, start, end):
    """Aggregate only indexed Steam participants with their own upload of the same demo."""
    linked = roster.exclude(user__steam_id__isnull=True).exclude(user__steam_id="").order_by()
    own_demo = DemoUpload.objects.filter(
        demo_id=OuterRef("match__demo_id"),
        user_id__in=linked.values("user_id"),
        user__steam_id=OuterRef("steamid"),
    )
    stats = PlayerMatchStat.objects.filter(
        steamid__in=linked.values("user__steam_id"),
        rating_formula=FORMULA,
        match__rating_formula=FORMULA,
        match__played_at__gte=start,
        match__played_at__lt=end,
    ).filter(Exists(own_demo))
    totals = stats.aggregate(
        matches=Count("match_id", distinct=True), players=Count("steamid", distinct=True),
        kills=Sum("kills"), deaths=Sum("deaths"), rounds=Sum("rounds"), damage=Sum("damage"),
        headshots=Sum("headshot_kills"), rating=Avg("rating"), kast=Avg("kast_pct"),
    )
    return {
        "id": entity_id,
        "name": name,
        "matches": totals["matches"],
        "players": totals["players"],
        "kd": _ratio(totals["kills"], totals["deaths"], 2),
        "adr": _ratio(totals["damage"], totals["rounds"], 1),
        "rating": _average(totals["rating"]),
        "kast_pct": _average(totals["kast"]),
        "hs_pct": _ratio(totals["headshots"], totals["kills"], 1, scale=100),
    }


class TeamComparisonView(APIView):
    def get(self, request, team_id):
        team = _managed_team(request.user, team_id)
        params = request.query_params
        kind = params.get("kind")
        if kind not in ("players", "teams"):
            raise ValidationError({"kind": "Choose players or teams."})
        raw_days = params.get("days", "30")
        if raw_days not in WINDOWS:
            raise ValidationError({"days": "Choose 7, 30, or 90 days."})
        days = int(raw_days)
        right_id = _id(params, "right")
        blocked = blocked_ids(request.user)
        roster = _roster(team_id, blocked)

        if kind == "players":
            left_id = _id(params, "left")
            if left_id == right_id:
                raise ValidationError({"right": "Choose two different players."})
            sides = []
            for player_id in (left_id, right_id):
                member = get_object_or_404(
                    roster.values("user__username", "user__faceit_nickname"), user_id=player_id,
                )
                sides.append((player_id, member["user__faceit_nickname"] or member["user__username"],
                              roster.filter(user_id=player_id)))
        else:
            if "left" in params or team_id == right_id:
                raise ValidationError({"right": "Choose a different team to compare with this team."})
            other = _managed_team(request.user, right_id)
            sides = [(team_id, team.name, roster), (right_id, other.name, _roster(right_id, blocked))]

        end = timezone.now()
        start = end - timedelta(days=days)
        left, right = (_side(*side, start, end) for side in sides)
        response = Response({
            "kind": kind, "days": days, "start": start, "end": end, "formula": FORMULA,
            "left": left, "right": right,
        })
        response["Cache-Control"] = "private, no-store"
        return response
