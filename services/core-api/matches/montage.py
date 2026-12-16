"""One billable montage, multiple authorized demos with independent tick domains."""
import hashlib
import json

from django.core import signing
from rest_framework.exceptions import NotFound, ValidationError

from .models import Demo, Match, PlayerMatchStat

MAX_ROUNDS = 12
QUOTE_TTL = 15 * 60


def selection(raw, anchor_id):
    if not isinstance(raw, list) or not 2 <= len(raw) <= MAX_ROUNDS:
        raise ValidationError({"sources": "Choose at least two matches."})
    chosen = {}
    count = 0
    for group in raw:
        if not isinstance(group, dict) or set(group) != {"match_id", "rounds"}:
            raise ValidationError({"sources": "Each match needs an ID and a list of rounds."})
        pk, numbers = group["match_id"], group["rounds"]
        if type(pk) is not int or not 0 < pk < 2**63 or pk in chosen:
            raise ValidationError({"sources": "Use distinct match IDs."})
        if not isinstance(numbers, list) or not numbers or len(numbers) > MAX_ROUNDS:
            raise ValidationError({"sources": "Select highlight rounds for every match."})
        count += len(numbers)
        if (count > MAX_ROUNDS or any(type(n) is not int or not 0 < n < 2**31 for n in numbers)
                or len(set(numbers)) != len(numbers)):
            raise ValidationError({"sources": f"Select up to {MAX_ROUNDS} distinct rounds in total."})
        chosen[pk] = sorted(numbers)
    if next(iter(chosen)) != anchor_id:
        raise ValidationError({"sources": "The first match must be the destination match."})
    return chosen


def plan(user, anchor_id, steamid, raw, ticks, merge, *, victim_views=None):
    chosen = selection(raw, anchor_id)
    if not user.steam_id or user.steam_id != steamid:
        raise ValidationError({"steamid": "Select your linked player."})
    # Take locks in a consistent order, even when the edit order is reversed.
    demos = Demo.objects.select_for_update(of=("self",)).filter(
        match__pk__in=chosen, uploads__user=user).select_related("match").order_by("pk")
    matches = {d.match.pk: d.match for d in demos}
    if matches.keys() != chosen.keys():
        raise NotFound("Match not found.")
    players = dict(PlayerMatchStat.objects.filter(match_id__in=chosen, steamid=steamid)
                   .values_list("match_id", "name"))
    if players.keys() != chosen.keys():
        raise ValidationError({"steamid": "Player missing from one of the matches."})
    sources = []
    for pk, rounds in chosen.items():
        match = matches[pk]
        if not match.demo.file:
            raise ValidationError({"code": "demo_expired", "detail": "Re-upload the expired demo first."})
        spans = [ticks(match, "moment", n, steamid) for n in rounds]
        if any(end <= start for start, end in spans):
            raise ValidationError({"sources": "Invalid highlight duration."})
        sources.append({"match_id": pk, "rounds": rounds, "segments": merge(spans),
                        "tickrate": match.tickrate or 64, "player_name": players[pk],
                        "demo_sha256": match.demo.sha256})
        if victim_views:
            source = sources[-1]
            source["victim_views"] = victim_views(match, steamid, source["segments"])
    return sources


def quote(data, user_id, sources, options, cost):
    seconds = sum((end - start) / s["tickrate"] for s in sources for start, end in s["segments"])
    seconds += sum((view["end"] - max(view["start"], round(s["tickrate"]))) / s["tickrate"]
                   for s in sources for view in s.get("victim_views", []))
    payload = json.dumps([user_id, sources, options, cost], sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    signer = signing.TimestampSigner(salt="demolens.multi-match.v1")
    if data.get("preview") is True:
        return {"duration_s": round(seconds, 2), "credit_cost": cost, "quote": signer.sign(digest)}
    supplied = data.get("quote")
    if isinstance(supplied, str):
        try:
            if signer.unsign(supplied, max_age=QUOTE_TTL) == digest:
                return None
        except (signing.BadSignature, ValueError):
            pass
    raise ValidationError({"code": "quote_required", "detail": "Review the current duration and price first."})


def authorized_matches(clip):
    ids = [s["match_id"] for s in clip.sources]
    matches = Match.objects.filter(pk__in=ids, demo__uploads__user_id=clip.requested_by_id,
                                   demo__uploads__user__steam_id=clip.steamid).select_related("demo").in_bulk()
    for source in clip.sources:
        match = matches.get(source["match_id"])
        if not match or not match.demo.file or match.demo.sha256 != source["demo_sha256"]:
            raise NotFound("Source no longer available.")
    return matches
