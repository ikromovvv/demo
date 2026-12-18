"""Clip requests from users, and the job API render agents poll (spec §5.7)."""

import hashlib
import hmac
import logging
import math
import re
import time
from datetime import timedelta
from functools import cache as memoize
from threading import Lock

from config.live_events import clip_changed, device_changed
from config.media import clip_url
from config.realtime import redis_client
from django.conf import settings
from django.core.cache import cache
from django.core.files.storage import FileSystemStorage
from django.db import transaction
from django.db.models import Exists, F, Max, Min, OuterRef, Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.entitlements import mp4_storage_rejection
from accounts.models import Device, User

from . import broadcast, montage, pricing, render_capacity, render_queue
from .posters import make_poster, poster_url
from .models import Clip, Highlight, Match, PlayerMatchStat, Round

logger = logging.getLogger(__name__)

PAD_BEFORE_S, PAD_AFTER_S = 3, 2
MAX_ACTIVE_PER_USER = 5
DEVICE_ONLINE_WINDOW = timedelta(seconds=90)
UHD_CAPABILITY_TTL = 90
DEVICE_CLAIM_FLAGS_TTL = 90
OPERATOR_UHD_KEY = "render-uhd:operators:v1"
OPERATOR_HUD_KEY = "render-hud-lang:operators:v1"
RENDER_CAPABILITY_FLAGS = ("studio_v1", "hud_i18n_v1", "hud_palette_v1", "branding_v1", "logo_mark_v1",
                           "uhd_v1", "multi_match_v1", "format_4_3",
                           "stretched_v1", "square_v1", "victim_pov_v1")
LOCALIZED_HUD_FLAGS = frozenset({"studio_v1", "hud_i18n_v1"})
HUD_PALETTE_FLAGS = frozenset({"studio_v1", "hud_palette_v1"})
BRANDING_FLAGS = frozenset({"studio_v1", "branding_v1"})
LOGO_MARK_FLAGS = BRANDING_FLAGS | {"logo_mark_v1"}
MAX_OPERATOR_UHD_AGENTS = 256
_operator_capability_lock = Lock()
CLAIM_TIMEOUT = timedelta(minutes=15)  # a claimed job with no result and no sign of life after this is handed out again
RENDER_OPERATOR_LAST_SEEN_KEY = "render-operator-last-seen"
# An agent renders one job at a time and pings it every minute. So if the same agent asks for work while a job of its own has been
# silent for this long, it was restarted or crashed, and the job can go back at once.
RESTART_GRACE = timedelta(minutes=3)
MAX_ATTEMPTS = 3
MAX_MONTAGE_ROUNDS = montage.MAX_ROUNDS
KILLS_SUFFIX = ":kills"  # options_key marker of a montage that holds every kill of the player, not just highlights


def _round_end(end_tick: int, rate: float, *, last: bool) -> int:
    """Last tick a clip may use in a round. round_end fires on the winning kill, so clamping to it cut the video
    off the instant the kill landed; the demo keeps playing for several seconds afterwards, so allow the normal
    after-padding past it. The final round gets less: the demo may stop soon after its round_end."""
    return end_tick + int((1 if last else PAD_AFTER_S) * rate)


def weapon_of(kill: dict) -> str:
    """The weapon as a player would name it: silencer on or off is one gun, every knife skin is "knife"."""
    w = str(kill.get("weapon") or "")
    return "knife" if w.startswith(("knife", "bayonet")) else w.removesuffix("_off")


def _kill_segments(match: Match, steamid: str, weapon: str = "", only_round: int | None = None) -> tuple[list[int], list[list[int]]]:
    """Every enemy kill of the player, padded and clamped to its round: (rounds with kills, merged spans).
    With a weapon only the kills made with it; with a round only that round's."""
    rate = match.tickrate or 64
    rows = list(match.rounds.values_list("number", "start_tick", "end_tick"))
    last = max((n for n, _, _ in rows), default=None)
    bounds = {n: (start, _round_end(end, rate, last=n == last)) for n, start, end in rows}
    spans, rounds = [], set()
    for k in match.kills:
        if k.get("attacker") != steamid or k.get("attacker_team") == k.get("victim_team") or k["round"] not in bounds:
            continue
        if (weapon and weapon_of(k) != weapon) or (only_round is not None and k["round"] != only_round):
            continue
        lo, hi = bounds[k["round"]]
        spans.append((max(lo, k["tick"] - int(PAD_BEFORE_S * rate)), min(hi, k["tick"] + int(PAD_AFTER_S * rate))))
        rounds.add(k["round"])
    return sorted(rounds), _merge(spans)


VICTIM_BEFORE_S, VICTIM_AFTER_S, MAX_VICTIM_VIEWS = 3.0, 0.75, 10


def _victim_views(match: Match, steamid: str, segments: list, weapon: str = "") -> list[dict]:
    """For "victim's view": one short span per enemy kill inside the clip, seen by the player who died, in kill order."""
    rate = match.tickrate or 64
    names = {p.steamid: p.name for p in match.players.all()}
    views = [{"player": names[k["victim"]], "tick": k["tick"], "start": max(0, k["tick"] - int(VICTIM_BEFORE_S * rate)),
              "end": k["tick"] + int(VICTIM_AFTER_S * rate)}
             for k in sorted(match.kills, key=lambda k: k["tick"])
             if k.get("attacker") == steamid and k.get("attacker_team") != k.get("victim_team") and k.get("victim") in names
             and (not weapon or weapon_of(k) == weapon)
             and any(s <= k["tick"] <= e for s, e in segments)]
    return views[:MAX_VICTIM_VIEWS]


def _notify_clip(clip: Clip, kind: str, *, enqueue_delivery: bool = False) -> None:
    from accounts.notifications import notify
    from accounts.webhooks import emit

    if clip.requested_by_id and kind == "video_ready":
        emit(clip.requested_by, "clip.ready", f"clip.ready:{clip.id}", {"match_id": clip.match_id, "round": clip.round_number, "kind": clip.kind})
    if clip.requested_by_id:
        # A fresh export resets attempts and updates created_at on the same row.
        generation = clip.created_at.isoformat(timespec="microseconds") if kind == "video_failed" else clip.attempts
        delivery = {"enqueue_delivery": True} if enqueue_delivery else {}
        notify(clip.requested_by, kind, url=f"/matches/{clip.match_id}", dedupe_key=f"{kind}:{clip.id}:{generation}",
               map=clip.match.map_name, round=clip.round_number, clip_kind=clip.kind, **delivery)


class ClipSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    all_kills = serializers.SerializerMethodField()
    poster = serializers.SerializerMethodField()
    sources = serializers.SerializerMethodField()

    def get_sources(self, c):
        return [{"match_id": s["match_id"], "rounds": s["rounds"]} for s in c.sources]

    def get_poster(self, c):
        return poster_url(c)

    def get_all_kills(self, c):
        return c.options_key.endswith(KILLS_SUFFIX)

    class Meta:
        model = Clip
        fields = ["id", "kind", "round_number", "rounds", "sources", "steamid", "player_name", "status", "error",
                  "options", "all_kills", "credit_cost", "duration_s", "size_bytes", "url", "poster", "created_at", "finished_at"]

    def get_url(self, c):
        return clip_url(c)


def _visible_match(request, match_id) -> Match:
    return get_object_or_404(Match.objects.filter(demo__uploads__user=request.user).distinct(), pk=match_id)


def _tick_lookup(sources):
    """Load once per request, on the first callback after montage.plan validates ownership."""
    @memoize
    def load(steamid, kind):
        selected_rounds, selected_highlights = Q(), Q()
        for source in sources:
            pk, numbers = source["match_id"], source["rounds"]
            if any(not 0 <= n < 2**31 for n in numbers):
                raise ValidationError({"round_number": "No such round in this match."})
            selected_rounds |= Q(match_id=pk, number__in=numbers)
            selected_highlights |= Q(match_id=pk, round_number__in=numbers)
        # A later round may exist outside the selection. Use the unique (match, number) index.
        later = Round.objects.filter(match_id=OuterRef("match_id"), number__gt=OuterRef("number"))
        rows = Round.objects.filter(selected_rounds).order_by().values_list(
            "match_id", "number", "start_tick", "end_tick", ~Exists(later))
        bounds = {(pk, n): (start, end, last) for pk, n, start, end, last in rows}
        if kind == Clip.Kind.ROUND:
            return bounds, {}
        highlights = (Highlight.objects.filter(selected_highlights, steamid=steamid).order_by()
                      .values("match_id", "round_number").annotate(start=Min("start_tick"), end=Max("end_tick")))
        spans = {(h["match_id"], h["round_number"]): (h["start"], h["end"]) for h in highlights}
        return bounds, spans

    def ticks(match: Match, kind: str, round_number: int, steamid: str) -> tuple[int, int]:
        bounds, spans = load(steamid, kind)
        key = (match.pk, round_number)
        if key not in bounds:
            raise ValidationError({"round_number": "No such round in this match."})
        start, end, last = bounds[key]
        if kind == Clip.Kind.ROUND:
            return start, end
        if key not in spans:
            raise ValidationError({"round_number": "This player has no highlight in that round."})
        lo, hi = spans[key]
        rate = match.tickrate or 64
        return max(start, lo - int(PAD_BEFORE_S * rate)), min(_round_end(end, rate, last=last), hi + int(PAD_AFTER_S * rate))

    return ticks


def _merge(segments: list[tuple[int, int]]) -> list[list[int]]:
    """Sort and join overlapping/adjacent spans so the agent only ever seeks forward."""
    out: list[list[int]] = []
    for s, e in sorted(segments):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def _device_uhd_key(device_id: int) -> str:
    return f"render-uhd:device:{device_id}"


def _record_operator_uhd(agent: str, enabled: bool) -> None:
    _record_operator_capability(OPERATOR_UHD_KEY, agent, enabled)


def _record_operator_capability(bucket: str, agent: str, enabled: bool) -> None:
    now = time.time()
    expires = now + UHD_CAPABILITY_TTL
    if settings.REDIS_URL:
        key = cache.make_key(bucket)
        redis = redis_client(settings.REDIS_URL)
        if not enabled:
            redis.zrem(key, agent)
            return
        # A Redis transaction serializes changes from all API processes. Scores expire per agent.
        with redis.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(key, "-inf", now)
            pipe.zadd(key, {agent: expires})
            pipe.zremrangebyrank(key, 0, -MAX_OPERATOR_UHD_AGENTS - 1)
            pipe.expire(key, UHD_CAPABILITY_TTL)
            pipe.execute()
        return
    # Without Redis, Django's default cache is process-local.
    with _operator_capability_lock:
        current = cache.get(bucket, {})
        if not isinstance(current, dict):
            current = {}
        agents = {name: until for name, until in current.items() if until > now}
        if enabled:
            agents[agent] = expires
            if len(agents) > MAX_OPERATOR_UHD_AGENTS:
                del agents[min(agents, key=agents.__getitem__)]
        else:
            agents.pop(agent, None)
        if agents != current:
            cache.set(bucket, agents, UHD_CAPABILITY_TTL)


def _operator_can_serve(price: int) -> bool:
    config = render_capacity.configuration()
    return config.state == "unlimited" or (
        config.state == "capped" and bool(settings.RENDER_AGENT_TOKEN) and config.max_active_credits >= price
    )


def _device_claim_flags_key(device_id: int) -> str:
    return f"render-claim-flags:device:{device_id}:v1"


def _record_device_claim_flags(device, flags: frozenset) -> None:
    try:
        cache.set(_device_claim_flags_key(device.pk), flags, DEVICE_CLAIM_FLAGS_TTL)
    except Exception:
        logger.warning("Could not update personal render claim capabilities.")


def _personal_claim_available(user, required: frozenset) -> bool:
    now = timezone.now()
    ids = Device.objects.filter(
        user=user, revoked_at__isnull=True, access_expires__gt=now,
    ).values_list("pk", flat=True)
    try:
        profiles = cache.get_many([_device_claim_flags_key(pk) for pk in ids])
    except Exception:
        logger.warning("Could not read personal render claim capabilities.")
        return False
    return any(isinstance(flags, frozenset) and required <= flags for flags in profiles.values())


def _operator_uhd_available() -> bool:
    if not settings.RENDER_AGENT_TOKEN:
        return False
    now = time.time()
    if settings.REDIS_URL:
        key = cache.make_key(OPERATOR_UHD_KEY)
        return bool(redis_client(settings.REDIS_URL).zcount(key, f"({now}", "+inf"))
    current = cache.get(OPERATOR_UHD_KEY, {})
    return isinstance(current, dict) and any(until > now for until in current.values())


def _record_uhd_capability(device, enabled: bool, *, agent: str = "") -> None:
    if not settings.RENDER_UHD_PLANS or settings.RENDER_UHD_SURCHARGE == "":
        return
    try:
        if device is None:
            if agent:
                _record_operator_uhd(agent, enabled)
        elif enabled:
            cache.set(_device_uhd_key(device.pk), True, UHD_CAPABILITY_TTL)
        else:
            cache.delete(_device_uhd_key(device.pk))
    except Exception:
        logger.warning("Could not update 4K render capability in cache.")


def _available_uhd_surcharge(user) -> int | None:
    surcharge = pricing.uhd_surcharge(user)
    if surcharge is None:
        return None
    if not _operator_can_serve(min(pricing.BASE_COST.values()) + surcharge):
        return surcharge if _personal_claim_available(user, frozenset({"uhd_v1"})) else None
    try:
        if _operator_uhd_available():
            return surcharge
        ids = Device.objects.filter(user=user, revoked_at__isnull=True).values_list("pk", flat=True)
        if any(value is True for value in cache.get_many([_device_uhd_key(pk) for pk in ids]).values()):
            return surcharge
    except Exception:
        logger.warning("Could not read 4K render capability.")
    return None


def _require_uhd_available(user, options: dict, *, personal_only: bool) -> None:
    if options["quality"] != pricing.UHD:
        return
    surcharge = pricing.uhd_surcharge(user) if personal_only else _available_uhd_surcharge(user)
    if surcharge is None:
        raise ValidationError({"code": "uhd_unavailable", "detail": "4K rendering is unavailable on this account."})
    if options["uhd_surcharge"] != surcharge:
        raise ValidationError({"code": "uhd_price_changed", "detail": "Confirm the current 4K surcharge."})


def _render_flags(data) -> frozenset:
    return frozenset(flag for flag in RENDER_CAPABILITY_FLAGS if data.get(flag) is True)


def _hud_operator_profile_key(agent: str) -> str:
    return "render-hud-lang:operator:" + hashlib.sha256(agent.encode(errors="replace")).hexdigest()


def _hud_device_profile_key(device_id: int) -> str:
    return f"render-hud-lang:device:{device_id}"


def _record_hud_capability(device, flags: frozenset, *, agent: str = "") -> None:
    if device is None and not agent:
        return
    enabled = any(required <= flags for required in (LOCALIZED_HUD_FLAGS, HUD_PALETTE_FLAGS, BRANDING_FLAGS))
    key = _hud_operator_profile_key(agent) if device is None else _hud_device_profile_key(device.pk)
    try:
        if enabled:
            cache.set(key, flags, UHD_CAPABILITY_TTL)
        else:
            cache.delete(key)
        if device is None:
            _record_operator_capability(OPERATOR_HUD_KEY, agent, enabled)
    except Exception:
        logger.warning("Could not update HUD render capabilities in cache.")


def _hud_capable_operators() -> list[str]:
    if not settings.RENDER_AGENT_TOKEN:
        return []
    now = time.time()
    if settings.REDIS_URL:
        key = cache.make_key(OPERATOR_HUD_KEY)
        names = redis_client(settings.REDIS_URL).zrangebyscore(key, f"({now}", "+inf")
        return [name.decode() for name in names]
    current = cache.get(OPERATOR_HUD_KEY, {})
    return [agent for agent, until in current.items() if until > now] if isinstance(current, dict) else []


def _hud_availability(user, *requirements: frozenset) -> tuple[bool, ...]:
    if not _operator_can_serve(min(pricing.BASE_COST.values())):
        return tuple(_personal_claim_available(user, required) for required in requirements)
    try:
        profiles = cache.get_many([_hud_operator_profile_key(agent) for agent in _hud_capable_operators()])
        supported = tuple(any(isinstance(flags, frozenset) and required <= flags for flags in profiles.values())
                          for required in requirements)
        if all(supported):
            return supported
        ids = Device.objects.filter(
            user=user, revoked_at__isnull=True, access_expires__gt=timezone.now(),
        ).values_list("pk", flat=True)
        profiles = cache.get_many([_hud_device_profile_key(pk) for pk in ids])
        return tuple(available or any(isinstance(flags, frozenset) and required <= flags for flags in profiles.values())
                     for available, required in zip(supported, requirements))
    except Exception:
        logger.warning("Could not read HUD render capabilities.")
        return (False,) * len(requirements)


def _has_branding(options: dict) -> bool:
    return any(options.get(field) for field in pricing.BRANDING_OPTIONS)


def _required_claim_flags(options: dict, *, multi_match: bool) -> frozenset:
    required = set(LOCALIZED_HUD_FLAGS) if options.get("hud_lang") else set()
    if options.get("hud_palette"):
        required.update(HUD_PALETTE_FLAGS)
    if options.get("logo_mark"):
        required.update(LOGO_MARK_FLAGS)
    elif _has_branding(options):
        required.update(BRANDING_FLAGS)
    format_flag = {"4:3": "format_4_3", "4:3-stretched": "stretched_v1", "1:1": "square_v1"}.get(options["format"])
    if format_flag:
        required.add(format_flag)
    if multi_match:
        required.add("multi_match_v1")
    if options["quality"] == pricing.UHD:
        required.add("uhd_v1")
    if options["victim_pov"]:
        required.add("victim_pov_v1")
    if options["template"] != "classic" or any(options[key] for key in ("broadcast_hud", "beat", "shake", "freeze")):
        required.add("studio_v1")
    return frozenset(required)


def _require_export_capacity(user, options: dict, *, price: int, multi_match: bool) -> bool:
    if _operator_can_serve(price):
        return False
    if not _personal_claim_available(user, _required_claim_flags(options, multi_match=multi_match)):
        raise ValidationError({
            "code": "operator_capacity_unavailable",
            "detail": "This export needs a compatible personal render agent that is polling for work.",
        })
    return True


def _require_export_features(user, options: dict, *, multi_match: bool) -> None:
    palette = options.get("hud_palette")
    branding = _has_branding(options)
    logo = options.get("logo_mark")
    if not (logo or branding or palette or options.get("hud_lang")):
        return
    required = _required_claim_flags(options, multi_match=multi_match)
    (available,) = _hud_availability(user, required)
    if available:
        return
    if logo:
        raise ValidationError({
            "code": "logo_mark_unavailable",
            "detail": "No recent render agent supports this logo and export settings.",
        })
    if branding:
        raise ValidationError({
            "code": "branding_unavailable",
            "detail": "No recent render agent supports these titles and export settings.",
        })
    if palette:
        raise ValidationError({
            "code": "hud_palette_unavailable",
            "detail": "No recent render agent supports this HUD palette and export configuration.",
        })
    raise ValidationError({"code": "hud_lang_unavailable", "detail": "No recent render agent supports this HUD language and export configuration."})


class RenderCapabilitiesView(APIView):
    def get(self, request):
        surcharge = _available_uhd_surcharge(request.user)
        localized, palette, branding, logo = _hud_availability(
            request.user, LOCALIZED_HUD_FLAGS, HUD_PALETTE_FLAGS, BRANDING_FLAGS, LOGO_MARK_FLAGS,
        )
        return Response({"uhd_available": surcharge is not None, "uhd_surcharge": surcharge,
                         "localized_hud_available": localized, "hud_palette_available": palette,
                         "branding_available": branding, "logo_mark_available": logo},
                        headers={"Cache-Control": "private, no-store"})


def _require_mp4_storage(owner):
    if rejection := mp4_storage_rejection(owner):
        code, detail = rejection
        raise ValidationError({"detail": detail, "code": code})


class ClipReadThrottle(UserRateThrottle):
    # A queued render can be polled for an hour. Keep the interactive API budget independent.
    scope = "clip_reads"
    rate = "30/min"


class MatchClipsView(APIView):
    """GET: clips of a match.
    POST {kind: moment|round, round_number, steamid} or {kind: montage, rounds: [...], steamid}: queue (or return) a clip."""

    def get_throttles(self):
        if self.request.method in ("GET", "HEAD"):
            return [ClipReadThrottle()]
        return super().get_throttles()

    def get(self, request, match_id):
        match = _visible_match(request, match_id)
        response = Response(ClipSerializer(match.clips.filter(requested_by=request.user), many=True).data)
        response["Cache-Control"] = "private, no-store"
        return response

    @transaction.atomic
    def post(self, request, match_id):
        # Serialize the duplicate check, queue limit and credit debit for this owner.
        owner = User.objects.select_for_update().only("pk", "steam_id", "role").get(pk=request.user.pk)
        match = _visible_match(request, match_id)
        kind = request.data.get("kind")
        if kind not in Clip.Kind.values:
            raise ValidationError({"kind": f"One of: {', '.join(Clip.Kind.values)}."})
        steamid = str(request.data.get("steamid") or "")
        player = PlayerMatchStat.objects.filter(match=match, steamid=steamid).first()
        if not player:
            raise ValidationError({"steamid": "This player is not in the match."})

        if not match.demo.file:
            raise ValidationError({"detail": "The raw demo file was removed after its retention period, so new clips cannot be rendered. Upload the same demo again to restore it.", "code": "demo_expired"})
        raw = request.data.get("options")
        weapon = str(request.data.get("weapon") or "")
        if isinstance(raw, dict) and "weapon" in raw:  # an existing clip's options, sent back to record it differently
            raw = dict(raw)
            weapon = weapon or str(raw.pop("weapon") or "")
            raw.pop("weapon", None)
        options = pricing.normalize(raw)
        if weapon:
            if kind == Clip.Kind.ROUND:
                raise ValidationError({"weapon": "Choose a moment or a montage for one weapon's kills."})
            options = {**options, "weapon": weapon}
        okey = pricing.key(options)
        all_kills = kind == Clip.Kind.MONTAGE and request.data.get("all_kills") is True
        kill_segments = None
        sources = []
        price = pricing.cost(kind, options)
        if "preview" in request.data and type(request.data["preview"]) is not bool:
            raise ValidationError({"preview": "Must be a boolean."})
        if "sources" in request.data:
            if kind != Clip.Kind.MONTAGE or weapon or all_kills or "rounds" in request.data or "round_number" in request.data:
                raise ValidationError({"sources": "Use only sources for a multi-match montage."})
            raw_sources = request.data["sources"]
            sources = montage.plan(owner, match.pk, steamid, raw_sources, _tick_lookup(raw_sources), _merge,
                                   victim_views=_victim_views if options["victim_pov"] else None)
            if options["victim_pov"] and not any(s["victim_views"] for s in sources):
                raise ValidationError({"options": "No eligible opponent replays in the selected rounds."})
            rounds, round_number = [], 0
            kill_segments = sources[0]["segments"]
            existing = Clip.objects.filter(requested_by=owner, match=match, kind=kind, steamid=steamid,
                                           options_key=okey, sources=sources).order_by("-created_at").first()
            duplicate = existing and existing.status != Clip.Status.FAILED
            if request.data.get("preview") or not duplicate:
                if not duplicate:
                    _require_mp4_storage(owner)
                    personal_only = _require_export_capacity(owner, options, price=price, multi_match=True)
                    _require_uhd_available(owner, options, personal_only=personal_only)
                    if request.data.get("preview") and not personal_only:
                        _require_export_features(owner, options, multi_match=True)
                estimate = montage.quote(request.data, owner.pk, sources, options, 0 if duplicate else price)
                if estimate:
                    return Response(estimate)
        elif "preview" in request.data or "quote" in request.data:
            raise ValidationError({"sources": "Select multiple matches first."})
        elif weapon:
            if kind == Clip.Kind.MONTAGE:
                only, round_number = None, 0
            else:
                try:
                    only = round_number = int(request.data.get("round_number"))
                except (TypeError, ValueError):
                    raise ValidationError({"round_number": "A round number is required."})
            rounds, kill_segments = _kill_segments(match, steamid, weapon, only)
            if not rounds:
                raise ValidationError({"weapon": "This player has no kills with that weapon there."})
            existing = (Clip.objects.filter(requested_by=owner, match=match, kind=kind, round_number=round_number,
                                            steamid=steamid, options_key=okey)
                        .order_by("-created_at").first())
        elif all_kills:
            rounds, kill_segments = _kill_segments(match, steamid)
            if not rounds:
                raise ValidationError({"rounds": "This player has no kills in the match."})
            okey += KILLS_SUFFIX
            round_number = 0
            existing = (Clip.objects.filter(requested_by=request.user, match=match, kind=kind, steamid=steamid, options_key=okey)
                        .order_by("-created_at").first())
        elif kind == Clip.Kind.MONTAGE:
            rounds = request.data.get("rounds")
            if not isinstance(rounds, list) or not rounds or not all(isinstance(r, int) for r in rounds):
                raise ValidationError({"rounds": "A non-empty list of round numbers is required."})
            rounds = sorted(set(rounds))
            if len(rounds) > MAX_MONTAGE_ROUNDS:
                raise ValidationError({"rounds": f"At most {MAX_MONTAGE_ROUNDS} rounds in one montage."})
            round_number = 0
            existing = (Clip.objects.filter(requested_by=request.user, match=match, kind=kind, steamid=steamid, rounds=rounds, options_key=okey)
                        .order_by("-created_at").first())
        else:
            try:
                round_number = int(request.data.get("round_number"))
            except (TypeError, ValueError):
                raise ValidationError({"round_number": "A round number is required."})
            rounds = [round_number]
            existing = (Clip.objects.filter(requested_by=request.user, match=match, kind=kind, round_number=round_number, steamid=steamid,
                                            options_key=okey).order_by("-created_at").first())
        if existing and existing.status != Clip.Status.FAILED:
            return Response(ClipSerializer(existing).data)
        if not sources:  # multi-match already validated before quote handling
            _require_mp4_storage(owner)
            personal_only = _require_export_capacity(owner, options, price=price, multi_match=False)
            _require_uhd_available(owner, options, personal_only=personal_only)
        active = Clip.objects.filter(requested_by=request.user, status__in=[Clip.Status.QUEUED, Clip.Status.RENDERING]).count()
        if active >= MAX_ACTIVE_PER_USER:
            raise ValidationError({"detail": f"At most {MAX_ACTIVE_PER_USER} clips can be in the queue at once."})

        if kill_segments:
            segments = kill_segments
        else:
            span_kind = Clip.Kind.MOMENT if kind == Clip.Kind.MONTAGE else kind
            ticks = _tick_lookup([{"match_id": match.pk, "rounds": rounds}])
            segments = _merge([ticks(match, span_kind, r, steamid) for r in rounds])
        if options["victim_pov"] and not sources and not _victim_views(match, steamid, segments, weapon):
            raise ValidationError({"options": "No eligible opponent replays in the selected rounds."})
        start, end = segments[0][0], segments[-1][1]
        with transaction.atomic():
            if not personal_only:
                _require_export_features(owner, options, multi_match=bool(sources))
            # Charge first, atomically: the UPDATE only matches while the balance covers the price.
            if price and not User.objects.filter(pk=request.user.pk, credits__gte=price).update(credits=F("credits") - price):
                raise ValidationError({"detail": f"Not enough credits: this clip costs {price}.", "code": "insufficient_credits"})
            fields = dict(sources=sources, segments=segments, start_tick=start, end_tick=end, options=options, options_key=okey,
                          priority=pricing.rank(options), credit_cost=price, refunded=False, requested_by=request.user)
            if existing:  # failed before: try again from scratch
                for k, v in {**fields, "status": Clip.Status.QUEUED, "error": "", "attempts": 0, "finished_at": None, "created_at": timezone.now(), "claimed_at": None}.items():
                    setattr(existing, k, v)
                existing.save()
                clip = existing
            else:
                clip = Clip.objects.create(match=match, kind=kind, round_number=round_number, rounds=rounds,
                                           steamid=steamid, player_name=player.name, **fields)
            clip_changed(clip.requested_by_id)
        return Response(ClipSerializer(clip).data, status=status.HTTP_201_CREATED)


# --- render agent API ---------------------------------------------------------------------

def _record_render_heartbeat(key):
    try:
        cache.set(key, time.time(), None)
    except Exception:
        logger.warning("Could not record render heartbeat in cache.")


class IsRenderAgent(BasePermission):
    """Two ways in. `Authorization: Device <access token>` is a user's own desktop agent (spec §4.2): it only ever sees
    that user's jobs. `Authorization: Agent <RENDER_AGENT_TOKEN>` is the operator's shared render farm token, disabled
    while the token is unset. The matching Device (or None) is left on request.device."""

    def has_permission(self, request, view):
        from accounts.devices import device_from_request

        request.device = device_from_request(request)
        if request.device:
            return True
        expected = settings.RENDER_AGENT_TOKEN
        given = request.headers.get("Authorization", "")
        return bool(expected) and given.startswith("Agent ") and hmac.compare_digest(given[6:], expected)


class AgentView(APIView):
    authentication_classes = []
    throttle_classes = []  # token-gated, and it polls every few seconds by design
    permission_classes = [IsRenderAgent]

    def job(self, job_id, agent=None, *, lock=False) -> Clip:
        qs = self._job_queryset(job_id, agent).select_related("match__demo")
        clip = (qs.select_for_update(of=("self",)) if lock else qs).first()
        if clip is None:
            raise NotFound("No such job in progress for this agent.")
        return clip

    def _job_queryset(self, job_id, agent):
        qs = Clip.objects.filter(pk=job_id, status=Clip.Status.RENDERING)
        if self.request.device:
            qs = qs.filter(requested_by_id=self.request.device.user_id)
        qs = qs.filter(Q(operator_claim__isnull=True) | Q(operator_claim=self.request.device is None))
        if not agent:
            return qs
        return qs.filter(agent=agent) if isinstance(agent, str) else qs.none()

    def _lock_job_and_owner(self, job_id, agent):
        qs = self._job_queryset(job_id, agent)
        candidate = qs.values("requested_by_id").first()
        if candidate is None:
            raise NotFound("No such job in progress for this agent.")
        owner_id = candidate["requested_by_id"]
        owner = None
        if owner_id is not None:
            owner = User.objects.select_for_update().only("pk", "role").filter(pk=owner_id).first()
            if owner is None:
                raise NotFound("No such job in progress for this agent.")
        clip = (qs.filter(requested_by_id=owner_id).select_for_update(of=("self",))
                .select_related("match__demo").first())
        if clip is None:
            raise NotFound("No such job in progress for this agent.")
        return clip, owner


class ClaimView(AgentView):
    """Claim a compatible queued clip. Linked devices may target an owned clip by URL."""

    def post(self, request, clip_id=None):
        device = request.device
        if clip_id is not None:
            if device is None:
                raise PermissionDenied("A linked device is required to claim a specific clip.")
            if type(clip_id) is not int or not 0 < clip_id < 2**63:
                raise ValidationError({"clip_id": "Expected a positive 64-bit integer."})
        agent = str(request.data.get("agent") or "agent")[:64]
        _record_render_heartbeat("render-agent-last-seen")
        if device:
            _touch_device(device, timezone.now())
        flags = _render_flags(request.data)
        if clip_id is None:
            _record_uhd_capability(device, "uhd_v1" in flags, agent=agent)
            _record_hud_capability(device, flags, agent=agent)
        job = self.claim_job(request, agent, device, clip_id=clip_id)
        if device is None:
            _record_render_heartbeat(RENDER_OPERATOR_LAST_SEEN_KEY)
        elif clip_id is None:
            _record_device_claim_flags(device, flags)
        return Response({"job": job})

    def claim_job(self, request, agent, device, *, clip_id=None):
        from .render_recovery import recover_exhausted, stale_claim

        owner_id = device.user_id if device else None
        jobs = Clip.objects.filter(status__in=(Clip.Status.QUEUED, Clip.Status.RENDERING))
        if owner_id is not None:
            jobs = jobs.filter(requested_by_id=owner_id)
        if clip_id is not None:
            jobs = jobs.filter(pk=clip_id)
        # An idle poll needs only a read. Pending or rendering work still takes
        # the locking path, including exhausted jobs that need a refund.
        if not jobs.exists():
            return None
        # Recovery locks the owner before the clip to refund credits safely.
        operator = device is None
        recover_exhausted(agent=agent, owner_id=owner_id, clip_id=clip_id)
        with transaction.atomic():
            available = jobs.filter(attempts__lt=MAX_ATTEMPTS)
            now = timezone.now()
            available.filter(status=Clip.Status.RENDERING).filter(
                stale_claim(now, agent=agent, operator=operator)
            ).update(status=Clip.Status.QUEUED)
            # Legacy agents would silently export the wrong style and charge the user.
            compatible = available
            flags = _render_flags(request.data)
            if not LOCALIZED_HUD_FLAGS <= flags:
                compatible = compatible.filter(Q(options__hud_lang__isnull=True) | Q(options__hud_lang="en"))
            if not HUD_PALETTE_FLAGS <= flags:
                compatible = compatible.filter(Q(options__hud_palette__isnull=True) | Q(options__hud_palette="default"))
            if not BRANDING_FLAGS <= flags:
                compatible = compatible.filter(**{f"options__{field}__isnull": True for field in pricing.BRANDING_OPTIONS})
            if not LOGO_MARK_FLAGS <= flags:
                compatible = compatible.filter(options__logo_mark__isnull=True)
            if request.data.get("uhd_v1") is not True:
                compatible = compatible.filter(Q(options__quality__isnull=True) | ~Q(options__quality=pricing.UHD))
            if request.data.get("multi_match_v1") is not True:
                compatible = compatible.filter(sources=[])
            if request.data.get("format_4_3") is not True:
                compatible = compatible.filter(Q(options__format__isnull=True) | ~Q(options__format="4:3"))
            if request.data.get("stretched_v1") is not True:
                compatible = compatible.filter(Q(options__format__isnull=True) | ~Q(options__format="4:3-stretched"))
            if request.data.get("square_v1") is not True:
                compatible = compatible.filter(
                    Q(options__format__isnull=True) | ~Q(options__format="1:1"),
                    Q(options__template__isnull=True) | ~Q(options__template="square"),
                )
            if request.data.get("victim_pov_v1") is not True:
                compatible = compatible.filter(Q(options__victim_pov__isnull=True) | Q(options__victim_pov=False))
            if request.data.get("studio_v1") is not True:
                compatible = compatible.filter(
                    Q(options__template__isnull=True) | Q(options__template="classic"),
                    Q(options__broadcast_hud__isnull=True) | Q(options__broadcast_hud=False),
                    Q(options__beat__isnull=True) | Q(options__beat=False),
                    Q(options__shake__isnull=True) | Q(options__shake=False),
                    Q(options__freeze__isnull=True) | Q(options__freeze=False),
                )
            compatible = compatible.filter(status=Clip.Status.QUEUED, match__demo__file__gt="")
            if operator:
                compatible = render_capacity.eligible_jobs(compatible)
            ordered = render_queue.order_jobs(compatible, now=now, operator=operator)
            clip = ordered.select_for_update(of=("self",), skip_locked=True).select_related("match__demo").first()
            if not clip:
                return None
            clip.status, clip.agent, clip.claimed_at = Clip.Status.RENDERING, agent, timezone.now()
            clip.attempts += 1
            clip.operator_claim = operator
            clip.save(update_fields=["status", "agent", "claimed_at", "attempts", "operator_claim"])
            missing_source = False
            if clip.sources:
                try:
                    matches = montage.authorized_matches(clip)
                except NotFound:
                    missing_source = True
                else:
                    parts = [_capture(clip, matches[s["match_id"]], s["segments"], s["player_name"], s["tickrate"],
                                      s.get("victim_views", []))
                             for s in clip.sources]
                    job = {"sources": parts}
            else:
                job = _capture(clip, clip.match, clip.segments or [[clip.start_tick, clip.end_tick]],
                               clip.player_name, clip.match.tickrate or 64)
            if not missing_source:
                clip_changed(clip.requested_by_id)
        if missing_source:
            _fail_missing_source_claim(clip)
            return None
        job["max_output_bytes"] = settings.CLIP_MAX_BYTES
        return {**job, "id": clip.id, "options": {**pricing.DEFAULTS, **clip.options}}


def _capture(clip, match, segments, name, rate, views=None):
    weapon = clip.options.get("weapon")
    if views is None:
        views = _victim_views(match, clip.steamid, segments, weapon) if clip.options.get("victim_pov") else []
    kills = sorted(k["tick"] for k in match.kills if k.get("attacker") == clip.steamid
                   and k.get("attacker_team") != k.get("victim_team")
                   and (not weapon or weapon_of(k) == weapon)
                   and any(s <= k["tick"] <= e for s, e in segments))
    return {"demo_sha256": match.demo.sha256, "demo_size": match.demo.size_bytes,
            "player_name": name, "steamid": clip.steamid, "start_tick": segments[0][0],
            "end_tick": segments[-1][1], "tickrate": rate, "segments": segments, "kill_ticks": kills, "victim_views": views,
            "hud_timeline": broadcast.timeline(match, clip.steamid) if clip.options.get("broadcast_hud") else []}


class JobDemoView(AgentView):
    def get(self, request, job_id):
        clip = self.job(job_id)
        index = request.query_params.get("source")
        if clip.sources:
            if index not in {str(i) for i in range(len(clip.sources))}:
                raise NotFound("Unknown source.")
            matches = montage.authorized_matches(clip)
            demo = matches[clip.sources[int(index)]["match_id"]].demo
        elif index is not None:
            raise NotFound("Unknown source.")
        else:
            demo = clip.match.demo
        if not demo.file:
            return Response({"detail": "The raw demo was removed after its retention period."}, status=410)
        return _job_demo_response(request, demo)


def _job_demo_response(request, demo):
    def full_response():
        stream = demo.file.storage.open(demo.file.name, "rb")
        response = FileResponse(stream, as_attachment=True, filename=f"{demo.sha256}.dem")
        response["Cache-Control"] = "private, no-store, no-transform"
        if re.fullmatch(r"[a-f0-9]{64}", demo.sha256):
            response["ETag"] = f'"{demo.sha256}"'
        return response

    response = full_response()
    size = demo.size_bytes
    # Other storage adapters can stage an entire remote object before they can seek.
    if (not isinstance(demo.file.storage, FileSystemStorage)
            or size <= 0 or response.get("Content-Length") != str(size)
            or "ETag" not in response or not response.file_to_stream.seekable()):
        return response

    response["Accept-Ranges"] = "bytes"
    wanted = re.fullmatch(r"bytes=([0-9]+)-", request.headers.get("Range", ""))
    if_range = request.headers.get("If-Range")
    if not wanted or (if_range is not None and if_range != response["ETag"]):
        return response

    digits = wanted[1].lstrip("0") or "0"
    # Bound conversion even if the client sends an unusually long offset.
    if len(digits) > len(str(size)) or int(digits) >= size:
        headers = {key: response[key] for key in ("ETag", "Accept-Ranges", "Cache-Control")}
        response.file_to_stream.close()
        return HttpResponse(status=416, headers={**headers, "Content-Range": f"bytes */{size}"})
    start = int(digits)
    try:
        response.file_to_stream.seek(start)
    except OSError:
        response.file_to_stream.close()
        return full_response()

    response.status_code = 206
    response["Content-Length"] = str(size - start)
    response["Content-Range"] = f"bytes {start}-{size - 1}/{size}"
    return response


class JobCompleteView(AgentView):
    parser_classes = [MultiPartParser]

    @transaction.atomic
    def post(self, request, job_id):
        clip, owner = self._lock_job_and_owner(job_id, request.data.get("agent"))
        if clip.sources:
            try:
                montage.authorized_matches(clip)
            except NotFound:
                _fail(clip, "Source no longer available.", terminal=True)
                return Response({"detail": clip.error}, status=410)
        f = request.FILES.get("file")
        if not f:
            raise ValidationError({"file": "Upload the MP4 as 'file'."})
        if f.size > settings.CLIP_MAX_BYTES:
            raise ValidationError({"file": f"Clip is larger than {settings.CLIP_MAX_BYTES} bytes."})
        if rejection := mp4_storage_rejection(owner, f.size):
            code, detail = rejection
            _fail(clip, detail, terminal=True)
            return Response({"detail": detail, "code": code}, status=status.HTTP_409_CONFLICT)
        clip.file.save("clip.mp4", f, save=False)
        clip.size_bytes = f.size
        try:
            duration = float(request.data.get("duration_s") or 0)
        except (TypeError, ValueError, OverflowError):
            duration = 0
        clip.duration_s = duration if math.isfinite(duration) and duration > 0 else None
        clip.status, clip.error, clip.finished_at = Clip.Status.READY, "", timezone.now()
        clip.save()
        transaction.on_commit(lambda: make_poster(clip), robust=True)
        clip_changed(clip.requested_by_id)
        _notify_clip(clip, "video_ready")
        return Response(ClipSerializer(clip).data)


@transaction.atomic
def _fail_missing_source_claim(claim):
    # The claim transaction may have locked other stale clips. Finish the failed
    # claim in owner-before-clip order after it has released those locks.
    if claim.requested_by_id is not None:
        User.objects.select_for_update().filter(pk=claim.requested_by_id).values_list("pk", flat=True).first()
    clip = Clip.objects.select_for_update().filter(
        pk=claim.pk, status=Clip.Status.RENDERING, requested_by_id=claim.requested_by_id,
        agent=claim.agent, operator_claim=claim.operator_claim,
        attempts=claim.attempts, claimed_at=claim.claimed_at,
    ).first()
    if clip is not None:
        _fail(clip, "Source no longer available.", terminal=True)


def _fail(clip, reason, *, terminal=False):
    """Caller holds the clip row lock. Definitive failures refund exactly once."""
    clip.error = reason[:2000]
    clip.status = Clip.Status.FAILED if terminal or clip.attempts >= MAX_ATTEMPTS else Clip.Status.QUEUED
    clip.finished_at = timezone.now() if clip.status == Clip.Status.FAILED else None
    if clip.status == Clip.Status.FAILED and clip.credit_cost and not clip.refunded and clip.requested_by_id:
        User.objects.filter(pk=clip.requested_by_id).update(credits=F("credits") + clip.credit_cost)
        clip.refunded = True
    clip.save()
    clip_changed(clip.requested_by_id)
    if clip.status == Clip.Status.FAILED:
        _notify_clip(clip, "video_failed")


class JobFailView(AgentView):
    @transaction.atomic
    def post(self, request, job_id):
        clip, _ = self._lock_job_and_owner(job_id, request.data.get("agent"))
        _fail(clip, str(request.data.get("error") or "unknown error"))
        return Response({"status": clip.status})


class JobAliveView(AgentView):
    """POST {agent}: "still working on it". Moves claimed_at forward so a long render is not handed out twice."""

    def post(self, request, job_id):
        agent = request.data.get("agent")
        if not isinstance(agent, str) or not agent.strip():
            raise ValidationError({"agent": "Provide the agent that claimed this job."})
        with transaction.atomic():
            clip = self.job(job_id, agent, lock=True)
            clip.claimed_at = timezone.now()
            clip.save(update_fields=["claimed_at"])
            if request.device is not None:
                _touch_device(request.device, clip.claimed_at)
        if request.device is None:
            _record_render_heartbeat(RENDER_OPERATOR_LAST_SEEN_KEY)
        return Response({"ok": True})


class JobReleaseView(AgentView):
    """POST {agent}: the agent is stopping before it finished. The job goes back to the queue and the try is not counted."""

    @transaction.atomic
    def post(self, request, job_id):
        agent = request.data.get("agent")
        if not isinstance(agent, str) or not agent.strip():
            raise ValidationError({"agent": "Provide the agent that claimed this job."})
        clip = self.job(job_id, agent, lock=True)
        updated = Clip.objects.filter(pk=clip.pk, status=Clip.Status.RENDERING).update(
            status=Clip.Status.QUEUED, claimed_at=None, attempts=max(0, clip.attempts - 1))
        if updated:
            clip_changed(clip.requested_by_id)
        return Response({"status": Clip.Status.QUEUED})


def _was_offline(device, now):
    return device.last_seen is None or now - device.last_seen >= DEVICE_ONLINE_WINDOW


def _touch_device(device, now):
    devices = Device.objects.filter(pk=device.pk, revoked_at__isnull=True)
    if _was_offline(device, now):
        # A concurrent request that refreshed the same device already owns this transition.
        if devices.filter(last_seen=device.last_seen).update(last_seen=now):
            device_changed(device.user_id)
    else:
        devices.filter(last_seen__lt=now).update(last_seen=now)


class AgentHeartbeatView(AgentView):
    """POST {version, os, state, cpu, ram, gpu}: agent health and version reporting (spec §4.2). Device tokens only."""

    def post(self, request):
        device = request.device
        if not device:
            return Response({"detail": "Heartbeats come from authorised devices."}, status=status.HTTP_403_FORBIDDEN)
        d = request.data
        health = {k: d[k] for k in ("state", "cpu", "ram", "gpu") if isinstance(d.get(k), (str, int, float))}
        now = timezone.now()
        version = str(d.get("version") or device.version)[:32]
        os = str(d.get("os") or device.os)[:32]
        updated = Device.objects.filter(pk=device.pk, revoked_at__isnull=True).update(
            last_seen=now, version=version, os=os, health=health)
        if updated:
            _record_uhd_capability(device, d.get("uhd_v1") is True)
            _record_hud_capability(device, _render_flags(d))
        if updated and (_was_offline(device, now) or version != device.version
                        or os != device.os or health.get("state") != (device.health or {}).get("state")):
            device_changed(device.user_id)
        return Response({"ok": True})
