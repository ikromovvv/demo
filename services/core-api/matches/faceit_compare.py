"""Compare the linked account and one public FACEIT CS2 player. Return aggregates only."""
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, quote
from urllib.request import Request
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .faceit_history import BASE, TTL, _count, _open_faceit, history


class LookupThrottle(UserRateThrottle):
    scope = "faceit_lookup"
    rate = "12/min"


def _player(fid=None, nickname=None):
    suffix = quote(fid, safe="") if fid else "?" + urlencode({"nickname": nickname})
    url = BASE + suffix if fid else BASE.rstrip("/") + suffix
    key = "faceit-cs2:" + suffix
    cached = cache.get(key)
    if cached:
        return cached
    req = Request(url, headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
    with _open_faceit(req, timeout=6) as response:
        data = json.load(response)
    player_id = str(UUID(data["player_id"]))
    name = data["nickname"]
    if not isinstance(name, str) or not name or (fid and player_id != fid):
        raise ValueError()
    if nickname and name.casefold() != nickname.casefold():
        raise NotFound()
    game = data.get("games", {}).get("cs2")
    if not isinstance(game, dict):
        raise NotFound()
    summary = (player_id, name, _count(game.get("faceit_elo")), _count(game.get("skill_level")))
    cache.set(key, summary, TTL)
    return summary


def _summary(player):
    fid, name, elo, level = player
    rows = history(fid)[:100]

    def average(field, scale=1):
        values = [row[field] for row in rows if row.get(field) is not None]
        return round(sum(values) * scale / len(values), 2) if values else None

    paired = [row for row in rows if row.get("kills") is not None and row.get("deaths") is not None]
    deaths = sum(row["deaths"] for row in paired)
    return {"name": name, "matches": len(rows), "elo": elo, "level": level,
            "kd": round(sum(row["kills"] for row in paired) / deaths, 2) if deaths else None,
            "win_rate": average("won", 100), "kills": average("kills"), "deaths": average("deaths"),
            "assists": average("assists"), "adr": average("adr")}


class FaceitCompareView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [UserRateThrottle, LookupThrottle]

    def get(self, request):
        fid = request.user.faceit_id
        nick = request.query_params.get("nickname", "").strip()
        if not fid or (nick and not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", nick)):
            raise ValidationError()
        if not settings.FACEIT_API_KEY:
            return Response(status=503)
        try:
            me = _player(fid=fid)
            other = _player(nickname=nick) if nick else None
            if other and other[0] == me[0]:
                raise ValidationError()
            response = Response({"left": _summary(me), "right": _summary(other) if other else None})
        except HTTPError as error:
            return Response(status=404 if error.code == 404 else 503)
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            return Response(status=503)
        response["Cache-Control"] = "private, no-store"
        return response
