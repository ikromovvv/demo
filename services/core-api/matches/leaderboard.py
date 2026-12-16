"""Rank the visible uploaders without fetching per-user histories or replay payloads."""

from itertools import chain, groupby
from operator import attrgetter

from django.db.models import Exists, F, OuterRef, Q
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Friendship, User, UserBlock

from .integrity import leaderboard_eligible
from .models import PlayerMatchStat

MIN_LEADERBOARD_MATCHES = 3
MAX_OFFSET = 1_000_000


def _lineup(viewer):
    other = OuterRef("uploader_id")
    friends = Friendship.objects.filter(accepted=True).filter(
        Q(requester=viewer, addressee_id=other) | Q(requester_id=other, addressee=viewer),
    )
    blocks = UserBlock.objects.filter(
        Q(blocker=viewer, blocked_id=other) | Q(blocker_id=other, blocked=viewer),
    )
    # The user/demo uniqueness constraint means a row can match both identity branches
    # without counting twice. Both branches must refer to the very same uploader.
    return (
        PlayerMatchStat.objects.annotate(
            uploader_id=F("match__demo__uploads__user_id"),
            username=F("match__demo__uploads__user__username"),
            nickname=F("match__demo__uploads__user__faceit_nickname"),
            visibility=F("match__demo__uploads__user__stats_visibility"),
            verification=F("match__verification"),
            review_status=F("match__review_status"),
            risk_score=F("match__risk_score"),
        )
        .alias(
            linked_steam_id=F("match__demo__uploads__user__steam_id"),
            uploader_active=F("match__demo__uploads__user__is_active"),
            is_friend=Exists(friends),
        )
        .filter(
            Q(user_id=F("uploader_id")) | (Q(steamid=F("linked_steam_id")) & ~Q(linked_steam_id="")),
            Q(uploader_id=viewer.pk) | Q(visibility=User.Visibility.PUBLIC)
            | Q(visibility=User.Visibility.FRIENDS, is_friend=True),
            ~Exists(blocks),
            uploader_active=True,
        )
        .order_by("uploader_id", "match__played_at", "match__created_at", "match_id", "pk")
        .values_list(
            "uploader_id", "username", "nickname", "visibility", "verification", "review_status", "risk_score",
            "kills", "deaths", "rounds", "damage", "rating", "kast_pct", named=True,
        )
        .iterator(chunk_size=256)
    )


def _excluded():
    return {"unverified": 0, "risk": 0, "flagged": 0}


def _mean(values):
    return round(sum(values) / len(values), 2) if values else None


def _standing(rows, my_id):
    first = next(rows)
    mine = first.uploader_id == my_id
    matches = kills = deaths = rounds = damage = 0
    ratings, kasts = [], []
    excluded = _excluded()
    for row in chain((first,), rows):
        if leaderboard_eligible(row):
            matches += 1
            kills += row.kills
            deaths += row.deaths
            rounds += row.rounds
            damage += row.damage
            if row.rating is not None:
                ratings.append(row.rating)
            if row.kast_pct is not None:
                kasts.append(row.kast_pct)
        elif mine:
            # Preserve the exclusion precedence for rows that fail multiple checks.
            reason = "flagged" if row.review_status == "flagged" else "unverified" if row.verification == "unverified" else "risk"
            excluded[reason] += 1
    return {
        "user": first.nickname or first.username, "matches": matches, "me": mine,
        "kd": round(kills / max(deaths, 1), 2) if matches else None,
        "adr": round(damage / rounds, 1) if rounds else None,
        "rating": _mean(ratings), "kast_pct": _mean(kasts),
    }, excluded, first.visibility


def _page(params):
    if "limit" not in params and "offset" not in params:
        return None
    for field in ("limit", "offset"):
        if len(params.getlist(field)) > 1:
            raise ValidationError({field: "Provide this parameter once."})
    raw_limit, raw_offset = params.get("limit", "25"), params.get("offset", "0")
    if not raw_limit.isascii() or not raw_limit.isdecimal() or len(raw_limit) > 3 or not 1 <= int(raw_limit) <= 100:
        raise ValidationError({"limit": "Choose a limit from 1 to 100."})
    if not raw_offset.isascii() or not raw_offset.isdecimal() or len(raw_offset) > 7 or int(raw_offset) > MAX_OFFSET:
        raise ValidationError({"offset": f"Choose an offset from 0 to {MAX_OFFSET}."})
    return int(raw_limit), int(raw_offset)


class LeaderboardView(APIView):
    def get(self, request):
        viewer = request.user
        page = _page(request.query_params)
        mine = {
            "user": viewer.faceit_nickname or viewer.username, "matches": 0, "me": True,
            "kd": None, "adr": None, "rating": None, "kast_pct": None,
            "excluded": _excluded(), "needs": MIN_LEADERBOARD_MATCHES, "public": viewer.stats_visibility == User.Visibility.PUBLIC,
        }
        board = []
        for _, rows in groupby(_lineup(viewer), key=attrgetter("uploader_id")):
            entry, excluded, visibility = _standing(rows, viewer.pk)
            if entry["me"]:
                mine = {
                    **entry, "excluded": excluded, "needs": max(0, MIN_LEADERBOARD_MATCHES - entry["matches"]),
                    "public": visibility == User.Visibility.PUBLIC,
                }
            if entry["matches"] >= MIN_LEADERBOARD_MATCHES and entry["rating"] is not None:
                board.append(entry)

        # Stable sort retains uploader PK order for ties in the rounded ratings.
        board.sort(key=lambda entry: -entry["rating"])
        my_rank = None
        for rank, entry in enumerate(board, 1):
            entry["rank"] = rank
            if entry["me"]:
                my_rank = rank
        payload = {"min_matches": MIN_LEADERBOARD_MATCHES, "results": board, "me": mine}
        if page is not None:
            limit, offset = page
            payload.update(total=len(board), results=board[offset:offset + limit])
            mine["rank"] = my_rank
        response = Response(payload)
        response["Cache-Control"] = "private, no-store"
        return response
