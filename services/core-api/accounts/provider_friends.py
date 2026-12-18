"""Read only the signed-in account's friends from official provider APIs."""
import http.client
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.parse import urlencode
from uuid import UUID

from django.conf import settings
from django.db.models import Q
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .friends import blocked_ids, friend_ids
from .models import User

STEAM_HOST = "api.steampowered.com"
FACEIT_HOST = "open.faceit.com"
MAX_RESPONSE_BYTES = 1024 * 1024


class ProviderUnavailable(Exception):
    pass


class ProviderFriendsThrottle(UserRateThrottle):
    scope = "provider_friends"
    rate = "12/min"


def _get_json(host, path, headers):
    # A fixed HTTPS connection never redirects credentials to another host.
    connection = http.client.HTTPSConnection(host, timeout=5)
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            return response.status, {}
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ProviderUnavailable
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ProviderUnavailable
        return response.status, data
    except (OSError, http.client.HTTPException, ValueError):
        # Provider errors can contain URLs, headers or IDs. Only return a generic state.
        raise ProviderUnavailable from None
    finally:
        connection.close()


def _steam_id(value):
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{16,19}", value) and int(value) < 2**64:
        return value
    return None


def _faceit_id(value):
    if not isinstance(value, str):
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


def _steam_list(account_id, key):
    query = urlencode({"steamid": account_id, "relationship": "friend"})
    status, data = _get_json(STEAM_HOST, f"/ISteamUser/GetFriendList/v1/?{query}", {"x-webapi-key": key})
    if status != 200:
        return "private" if status == 401 else "absent" if status == 404 else "unavailable", []
    wrapper = data.get("friendslist")
    rows = wrapper.get("friends") if isinstance(wrapper, dict) else None
    if not isinstance(rows, list):
        return "absent", []
    return "ready", [_steam_id(row.get("steamid")) for row in rows
                     if isinstance(row, dict) and row.get("relationship") == "friend"]


def _steam_profiles(ids, key):
    query = urlencode({"steamids": ",".join(ids)})
    status, data = _get_json(STEAM_HOST, f"/ISteamUser/GetPlayerSummaries/v2/?{query}", {"x-webapi-key": key})
    wrapper = data.get("response")
    players = wrapper.get("players") if isinstance(wrapper, dict) else None
    if status != 200 or not isinstance(players, list):
        raise ProviderUnavailable
    by_id = {}
    wanted = set(ids)
    for player in players:
        if not isinstance(player, dict):
            continue
        steamid, name = _steam_id(player.get("steamid")), player.get("personaname")
        if steamid in wanted and isinstance(name, str) and name.strip():
            by_id[steamid] = {"id": steamid, "name": name.strip()[:100],
                              "profile_url": f"https://steamcommunity.com/profiles/{steamid}", "can_compare": False}
    return [by_id[steamid] for steamid in ids if steamid in by_id]


def _faceit_details(account_id, key):
    return _get_json(FACEIT_HOST, f"/data/v4/players/{account_id}", {"Authorization": f"Bearer {key}"})


def _faceit_by_steam(steam_id, key):
    query = urlencode({"game": "cs2", "game_player_id": steam_id})
    status, data = _get_json(FACEIT_HOST, f"/data/v4/players?{query}", {"Authorization": f"Bearer {key}"})
    if status == 404:
        return None
    if status != 200:
        raise ProviderUnavailable
    faceit_id, nickname = _faceit_id(data.get("player_id")), data.get("nickname")
    games = data.get("games")
    game = games.get("cs2") if isinstance(games, dict) else None
    if (not faceit_id or not isinstance(nickname, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", nickname)
            or not isinstance(game, dict) or _steam_id(game.get("game_player_id")) != steam_id):
        return None
    return faceit_id, nickname, game


def _faceit_list(account_id, key):
    status, data = _faceit_details(account_id, key)
    if status != 200:
        return "absent" if status == 404 else "unavailable", []
    ids = data.get("friends_ids")
    if _faceit_id(data.get("player_id")) != account_id or not isinstance(ids, list):
        return "absent", []
    return "ready", [_faceit_id(friend) for friend in ids]


def _faceit_profiles(ids, key):
    def profile(account_id):
        status, data = _faceit_details(account_id, key)
        if status in (403, 404):
            return None
        if status != 200:
            raise ProviderUnavailable
        nickname = data.get("nickname")
        if (_faceit_id(data.get("player_id")) != account_id or not isinstance(nickname, str)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", nickname)):
            return None
        games = data.get("games")
        return {"id": account_id, "name": nickname, "profile_url": f"https://www.faceit.com/en/players/{nickname}",
                "can_compare": isinstance(games, dict) and isinstance(games.get("cs2"), dict)}

    # The official API returns IDs, then serves one public player profile per request.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return [row for row in pool.map(profile, ids) if row is not None]


def _steam_career_targets(viewer, rows):
    """Only disclose a linked local profile when the Steam ID and stats are already visible."""
    if not rows:
        return rows
    accepted = friend_ids(viewer)
    blocked = blocked_ids(viewer)
    candidates = User.objects.filter(steam_id__in=[row["id"] for row in rows],
                                     is_active=True, show_steam_id=True).exclude(pk__in=blocked)
    for field in ("profile_visibility", "stats_visibility"):
        candidates = candidates.filter(Q(**{field: User.Visibility.PUBLIC}) |
                                       Q(pk__in=accepted, **{field: User.Visibility.FRIENDS}))
    usernames = dict(candidates.values_list("steam_id", "username"))
    return [{**row, "can_compare": True, "compare_username": usernames[row["id"]]}
            if row["id"] in usernames else row for row in rows]


class ProviderFriendsView(APIView):
    throttle_classes = [UserRateThrottle, ProviderFriendsThrottle]

    def get(self, request, provider):
        if provider == "steam":
            field, normalize, key = "steam_id", _steam_id, settings.STEAM_WEB_API_KEY
            members, profiles, page_size = _steam_list, _steam_profiles, 100
        elif provider == "faceit":
            field, normalize, key = "faceit_id", _faceit_id, settings.FACEIT_API_KEY
            members, profiles, page_size = _faceit_list, _faceit_profiles, 8
        else:
            raise NotFound()

        raw_offset = request.query_params.get("offset", "0")
        if not re.fullmatch(r"[0-9]{1,6}", raw_offset):
            raise ValidationError({"offset": "Use a non-negative offset."})
        offset = int(raw_offset)
        viewer = request.user
        linked_id = getattr(viewer, field)
        account_id = normalize(linked_id)

        def reply(state, rows=(), next_offset=None):
            previous_offset = max(0, offset - page_size) if offset else None
            return Response({"provider": provider, "state": state, "results": list(rows),
                             "next_offset": next_offset, "previous_offset": previous_offset},
                            headers={"Cache-Control": "private, no-store"})

        if not linked_id:
            return reply("unlinked")
        if not account_id:
            return reply("absent")
        if not isinstance(key, str) or not key.strip():
            return reply("not_configured")
        try:
            state, ids = members(account_id, key.strip())
            if state != "ready":
                return reply(state)
            linked_blocks = User.objects.filter(pk__in=blocked_ids(viewer)).values_list(field, flat=True)
            hidden = {normalize(value) for value in linked_blocks} | {None, account_id}
            visible = [value for value in dict.fromkeys(ids) if value not in hidden]
            page = visible[offset:offset + page_size]
            rows = profiles(page, key.strip()) if page else []
        except ProviderUnavailable:
            return reply("unavailable")
        if not User.objects.filter(pk=viewer.pk, is_active=True, **{field: linked_id}).exists():
            return reply("unlinked")
        if provider == "steam":
            rows = _steam_career_targets(viewer, rows)
        next_offset = offset + page_size if offset + page_size < len(visible) else None
        return reply("absent" if page and not rows else "ready", rows, next_offset)


class SteamFriendFaceitView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [UserRateThrottle, ProviderFriendsThrottle]

    def post(self, request):
        from matches.faceit_compare import _player, _summary
        from matches.faceit_history import _count

        steam_id = request.data.get("steam_id") if isinstance(request.data, dict) else None
        viewer = request.user
        linked_steam, linked_faceit = viewer.steam_id, viewer.faceit_id
        owner_steam, owner_faceit = _steam_id(linked_steam), _faceit_id(linked_faceit)
        steam_key = (settings.STEAM_WEB_API_KEY or "").strip()
        faceit_key = (settings.FACEIT_API_KEY or "").strip()

        def reply(state, **data):
            return Response({"state": state, **data}, headers={"Cache-Control": "private, no-store"})

        def owner_unchanged():
            return User.objects.filter(pk=viewer.pk, is_active=True,
                                       steam_id=linked_steam, faceit_id=linked_faceit).exists()

        def blocked(faceit_id=None):
            target = Q(steam_id=steam_id)
            if faceit_id:
                target |= Q(faceit_id__iexact=faceit_id)
            return User.objects.filter(pk__in=blocked_ids(viewer)).filter(target).exists()

        if not owner_steam or not owner_faceit or not owner_unchanged():
            return reply("unlinked")
        if not _steam_id(steam_id) or steam_id == owner_steam or blocked():
            return reply("absent")
        if not steam_key or not faceit_key:
            return reply("not_configured")
        try:
            state, ids = _steam_list(owner_steam, steam_key)
            if state != "ready":
                return reply(state)
            if steam_id not in ids or not _steam_profiles([steam_id], steam_key) or blocked():
                return reply("absent")
            if not owner_unchanged():
                return reply("unlinked")
            match = _faceit_by_steam(steam_id, faceit_key)
            if match is None:
                return reply("absent")
            faceit_id, nickname, game = match
            if faceit_id == owner_faceit or blocked(faceit_id):
                return reply("absent")
            if not owner_unchanged():
                return reply("unlinked")
            left = _summary(_player(fid=owner_faceit))
            right = _summary((faceit_id, nickname, _count(game.get("faceit_elo")), _count(game.get("skill_level"))))
        except (NotFound, HTTPError) as error:
            status = error.code if isinstance(error, HTTPError) else error.status_code
            return reply("absent" if status == 404 else "unavailable")
        except (ProviderUnavailable, OSError, KeyError, ValueError, TypeError, AttributeError):
            return reply("unavailable")
        if not owner_unchanged():
            return reply("unlinked")
        if blocked(faceit_id):
            return reply("absent")
        return reply("ready", left=left, right=right)
