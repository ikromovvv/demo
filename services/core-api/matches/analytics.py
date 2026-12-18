"""Personal analytics and the leaderboard (spec §5.4, §8.2). Every number is an aggregate of stored PlayerMatchStat rows;
a metric with no data is null, never estimated."""
from __future__ import annotations

from collections import defaultdict

from config.media import clip_url
from django.db.models import F, Q
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .leaderboard import LeaderboardView, MIN_LEADERBOARD_MATCHES  # noqa: F401 (re-exported)
from .models import PlayerMatchStat
from .positions import round_projection, utility_projection
from .posters import poster_url

_ANALYTICS_JSON_FIELDS = (
    "match__kills", "match__provenance", "match__warnings", "match__side_round_wins", "match__risk_flags", "multi_kills",
)
_CLIP_RESPONSE_FIELDS = ("file", "duration_s", "finished_at", "options")


def _mine(user: User):
    me = Q(user=user) | (Q(steamid=user.steam_id) if user.steam_id else Q(pk__in=[]))
    return (PlayerMatchStat.objects.filter(me, match__demo__uploads__user=user).distinct()
            .select_related("match").order_by("match__played_at", "match__created_at", "match_id"))


def _result(match, steamid: str) -> str | None:
    """'win' / 'loss' / 'draw' for the player's side, or None when the teams cannot be told apart."""
    teams = match.teams or []
    mine = next((t for t in teams if steamid in t.get("players", [])), None)
    other = next((t for t in teams if t is not mine), None)
    if not mine or not other or not isinstance(mine.get("score"), int) or not isinstance(other.get("score"), int):
        return None
    return "win" if mine["score"] > other["score"] else "loss" if mine["score"] < other["score"] else "draw"


def _avg(vals: list) -> float | None:
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 2) if vals else None


def _agg(rows: list[PlayerMatchStat]) -> dict:
    kills, deaths = sum(r.kills for r in rows), sum(r.deaths for r in rows)
    rounds, damage = sum(r.rounds for r in rows), sum(r.damage for r in rows)
    duels = sum(r.opening_kills + r.opening_deaths for r in rows)
    return {
        "matches": len(rows),
        "kd": round(kills / max(deaths, 1), 2) if rows else None,
        "adr": round(damage / rounds, 1) if rounds else None,
        "rating": _avg([r.rating for r in rows]),
        "kast_pct": _avg([r.kast_pct for r in rows]),
        "hs_pct": round(100 * sum(r.headshot_kills for r in rows) / kills, 1) if kills else None,
        "entry_success_pct": round(100 * sum(r.opening_kills for r in rows) / duels, 1) if duels else None,
        "clutch_attempts": sum(r.clutch_attempts for r in rows),
        "clutch_wins": sum(r.clutch_wins for r in rows),
        "utility_damage_per_round": round(sum(r.utility_damage for r in rows) / rounds, 1) if rounds else None,
    }


class AnalyticsView(APIView):
    """GET → trend per match, per-map breakdown, last-5 form vs the 5 before, and career totals."""

    def get(self, request):
        rows = list(_mine(request.user).defer(*_ANALYTICS_JSON_FIELDS))
        if not rows:
            return Response({"available": False, "reason": "No analyzed matches of yours yet."})
        series = []
        by_map: dict[str, list] = defaultdict(list)
        results: dict[str, list] = defaultdict(list)
        for r in rows:
            m = r.match
            res = _result(m, r.steamid)
            by_map[m.map_name].append(r)
            results[m.map_name].append(res)
            series.append({"match_id": m.id, "map": m.map_name, "at": m.played_at or m.created_at, "result": res,
                           "kills": r.kills, "deaths": r.deaths, "assists": r.assists, "kd": r.kd, "adr": r.adr,
                           "rating": r.rating, "kast_pct": r.kast_pct, "hs_pct": r.hs_pct, "verification": m.verification})
        maps = []
        for name, rs in by_map.items():
            decided = [x for x in results[name] if x in ("win", "loss")]
            maps.append({"map": name, **_agg(rs),
                         "win_rate": round(100 * decided.count("win") / len(decided), 1) if decided else None})
        maps.sort(key=lambda x: -x["matches"])
        recent, before = rows[-5:], rows[-10:-5]
        return Response({
            "available": True, "rating_formula": "hltv_1_0",
            "career": _agg(rows), "series": series, "maps": maps,
            "form": {"last5": _agg(recent), "previous5": _agg(before) if before else None},
        })


def _score(teams, steamid) -> list[int] | None:
    """[my team's rounds, the other team's]."""
    if len(teams or []) < 2:
        return None
    a, b = teams[0], teams[1]
    if steamid in b.get("players", []):
        a, b = b, a
    if steamid not in a.get("players", []) or not all(type(team.get("score")) is int for team in (a, b)):
        return None
    return [a["score"], b["score"]]


class HighlightLibraryView(APIView):
    """GET → my highlights across all matches, newest first, with the ready clip (if any) and the evidence kills.
    ?type=ace,3k narrows by type. Capped at 300 rows."""

    def get(self, request):
        from .models import Clip, Highlight

        u = request.user
        # The unique (user, demo) upload makes this join one-to-one for the viewer.
        qs = (Highlight.objects.filter(match__demo__uploads__user=u)
              .select_related("match")
              .only("match__map_name", "match__played_at", "match__created_at", "match__teams", "type", "label",
                    "round_number", "steamid", "evidence_ticks", "feedback"))
        me = Q(steamid=u.steam_id) if u.steam_id else Q(pk__in=[])
        qs = qs.filter(me)
        types = [t for t in request.query_params.get("type", "").split(",") if t]
        if types:
            qs = qs.filter(type__in=types)
        qs = qs.order_by("-match__played_at", "-match__created_at", "round_number")[:300]
        rows = list(qs)
        ready = {}
        clips = (Clip.objects.filter(match_id__in={h.match_id for h in rows}, kind="moment", status="ready",
                                     requested_by=u, steamid=u.steam_id).exclude(file="")
                 .only("match_id", "round_number", "steamid", *_CLIP_RESPONSE_FIELDS))
        for c in clips.iterator():
            if c.options.get("weapon"):
                continue
            ready[(c.match_id, c.round_number, c.steamid)] = c  # later clips overwrite earlier ones: newest wins
        out = []
        for h in rows:
            c = ready.get((h.match_id, h.round_number, h.steamid))
            out.append({"id": h.id, "type": h.type, "label": h.label, "round": h.round_number, "kills": len(h.evidence_ticks),
                        "match_id": h.match_id, "map": h.match.map_name, "at": h.match.played_at or h.match.created_at,
                        "feedback": h.feedback, "clip_url": clip_url(c) if c else None,
                        "clip_seconds": c.duration_s if c else None, "clip_id": c.id if c else None,
                        "clip_ready_at": c.finished_at if c else None, "poster_url": poster_url(c) if c else None,
                        "score": _score(h.match.teams, u.steam_id), "steamid": h.steamid,
                        "clip_options": c.options if c else None})
        counts: dict[str, int] = {}
        for h in rows:
            counts[h.type] = counts.get(h.type, 0) + 1
        return Response({"results": out, "counts": counts})


def _video(c) -> dict | None:
    if not c:
        return None
    return {"id": c.id, "status": c.status, "url": clip_url(c) if c.status == "ready" else None,
            "seconds": c.duration_s, "ready_at": c.finished_at, "poster_url": poster_url(c) if c.status == "ready" and c.file else None,
            "options": c.options}


class WeaponKillsView(APIView):
    """GET → {weapons: {name: my enemy kills with it}}. ?weapon=awp adds the matches and rounds those kills happened in,
    each with its video if one was recorded or is in the queue."""

    def get(self, request):
        from .clips import weapon_of
        from .models import Clip, Match

        u = request.user
        weapon = request.query_params.get("weapon", "")
        totals: dict[str, int] = {}
        found = []
        if not u.steam_id:
            return Response({"weapons": {}, "steamid": "", "matches": []})
        # The upload join is unique per viewer. Small chunks keep the heavy event stream out of the
        # queryset cache, and matched rows retain only the fields sent in the response.
        matches = Match.objects.filter(demo__uploads__user=u).order_by("-played_at", "-created_at")
        if weapon:
            matches = matches.select_related("demo").only("kills", "map_name", "played_at", "created_at",
                                                          "teams", "demo__file")
        else:
            matches = matches.only("kills")
        for m in matches.iterator(chunk_size=16):
            rounds: dict[int, dict] = {}
            for k in m.kills or []:
                if k.get("attacker") != u.steam_id or k.get("attacker_team") == k.get("victim_team"):
                    continue
                w = weapon_of(k)
                if not w or w in ("world", "planted_c4"):
                    continue
                totals[w] = totals.get(w, 0) + 1
                if w == weapon:
                    r = rounds.setdefault(k["round"], {"round": k["round"], "kills": 0, "headshots": 0})
                    r["kills"] += 1
                    r["headshots"] += bool(k.get("headshot"))
            if rounds:
                found.append({"match_id": m.id, "map": m.map_name, "at": m.played_at or m.created_at,
                              "score": _score(m.teams, u.steam_id), "kills": sum(r["kills"] for r in rounds.values()),
                              "can_record": bool(m.demo.file), "video": None,
                              "rounds": [rounds[n] for n in sorted(rounds)]})
        if found:
            videos: dict = {}  # newest of each wins; a ready one beats one still in the queue
            clips = (Clip.objects.filter(match_id__in=[row["match_id"] for row in found],
                                         requested_by=u, steamid=u.steam_id).exclude(status="failed")
                     .only("match_id", "kind", "round_number", "status", *_CLIP_RESPONSE_FIELDS).order_by("id"))
            for c in clips.iterator():
                if c.options.get("weapon") != weapon:
                    continue
                k = (c.match_id, 0 if c.kind == "montage" else c.round_number)
                if c.status == "ready" or k not in videos or videos[k].status != "ready":
                    videos[k] = c
            for row in found:
                match_id = row["match_id"]
                row["video"] = _video(videos.get((match_id, 0)))
                for r in row["rounds"]:
                    r["video"] = _video(videos.get((match_id, r["round"])))
        return Response({"weapons": dict(sorted(totals.items(), key=lambda x: -x[1])), "steamid": u.steam_id, "matches": found})


class PublicProfileView(APIView):
    """GET players/<username> → what that user chose to make public (spec §10.2, private by default).

    Each section has its own consent flag: profile (the page itself), stats, matches, highlights. A profile
    answers 404 unless the viewer may see it (public → anyone without a block, friends → accepted friends and the owner, private → the owner
    only), exactly like a name that does not exist, so private accounts cannot be probed. The same rule applies to each
    section. The Steam ID appears only with show_steam_id."""

    permission_classes = []  # anonymous visitors allowed; a signed-in viewer is identified so "friends" can work

    def get(self, request, username):
        from accounts.friends import can_view, profile_by_username
        from .models import Clip

        headers = {"Cache-Control": "private, no-store"}
        u = profile_by_username(username)
        if not u or not can_view(u.profile_visibility, u, request.user):
            return Response({"detail": "Not found."}, status=404, headers=headers)
        sections = {
            "stats": can_view(u.stats_visibility, u, request.user),
            "matches": can_view(u.match_visibility, u, request.user),
            "highlights": can_view(u.highlight_visibility, u, request.user),
        }
        rows = []
        if sections["stats"] or sections["matches"]:
            queries = _mine(u).defer(*_ANALYTICS_JSON_FIELDS)
            if not sections["matches"]:
                queries = queries.defer("match__teams")
            rows = list(queries)
        out: dict = {"username": u.username, "faceit_nickname": u.faceit_nickname or None,
                     "steam_id": u.steam_id if u.show_steam_id else None, "joined": u.date_joined,
                     "sections": sections}
        if sections["stats"]:
            out["stats"] = _agg(rows) if rows else None
            out["rating_formula"] = "hltv_1_0"
        if sections["matches"]:
            recent = []
            for r in reversed(rows[-10:]):
                m = r.match
                mine = next((t for t in m.teams or [] if r.steamid in t.get("players", [])), None)
                other = next((t for t in m.teams or [] if t is not mine), None)
                recent.append({"map": m.map_name, "at": m.played_at or m.created_at, "result": _result(m, r.steamid),
                               "score": [mine.get("score"), other.get("score")] if mine and other else None,
                               "kills": r.kills if sections["stats"] else None,
                               "deaths": r.deaths if sections["stats"] else None,
                               "assists": r.assists if sections["stats"] else None,
                               "rating": r.rating if sections["stats"] else None,
                               "verification": m.verification})  # no match id: the match page itself stays private
            out["matches"] = recent
        # Section visibility alone never publishes a private render. Until an explicit
        # per-clip publication exists, only the owner can preview their signed media.
        if sections["highlights"] and u.steam_id and request.user.pk == u.pk:
            clips = (Clip.objects.filter(requested_by=u, kind="moment", status="ready", steamid=u.steam_id).exclude(file="")
                     .select_related("match").only("match__map_name", "round_number", "duration_s", "file")
                     .order_by("-finished_at")[:12])
            out["highlights"] = [{"map": c.match.map_name, "round": c.round_number, "seconds": c.duration_s,
                                  "clip_url": clip_url(c)} for c in clips]
        return Response(out, headers=headers)


def _visible(request, match_id, *, fields=()):
    from django.shortcuts import get_object_or_404

    from .models import Match

    # Reuse the membership join for the requesting owner's replay access.
    visible = (Match.objects.filter(demo__uploads__user=request.user)
               .annotate(replay_denial=F("demo__uploads__replay_denial"),
                         replay_pending=F("demo__uploads__replay_pending")).distinct())
    return get_object_or_404(visible.only(*fields) if fields else visible, pk=match_id)


def _require_replay(match):
    if match.replay_denial:
        detail = ("This replay exceeds your replay storage limit."
                  if match.replay_denial == "replay_storage_full"
                  else "Your replay storage usage is unknown.")
        raise PermissionDenied({"code": match.replay_denial, "detail": detail})
    if match.replay_pending:
        raise NotFound("Replay data is not yet available.")


class PositionsView(APIView):
    """GET matches/<id>/positions?round=N → that round's samples plus who is on which side and the map bounds
    (the viewer fits the picture to the data's own extent; no radar image is shipped yet)."""

    def get(self, request, match_id):
        from rest_framework.exceptions import ValidationError

        match = _visible(request, match_id, fields=("kills", "map_name", "tickrate"))
        _require_replay(match)
        try:
            n = int(request.query_params["round"])
        except (KeyError, ValueError):
            n = None
        pos = round_projection(match, n)
        if pos is None:
            raise NotFound("No positions for this match (analyzed before they were recorded, or unavailable).")
        if n is None:
            raise ValidationError({"round": "A round number is required."})
        rnd = pos["round"]
        r = match.rounds.filter(number=n).first()
        if rnd is None or r is None:
            raise NotFound("No such round.")
        names = dict(match.players.values_list("steamid", "name"))
        kills = [{"tick": k["tick"], "attacker": k.get("attacker"), "victim": k["victim"], "weapon": k.get("weapon", ""),
                  "headshot": k.get("headshot", False)} for k in match.kills if k["round"] == n]
        return Response({"step": pos["step"], "tickrate": match.tickrate, "map": match.map_name, "round": n,
                         "winner": r.winner, "bounds": pos["bounds"],
                         "t_players": r.t_players, "ct_players": r.ct_players, "names": names,
                         "t": rnd["t"], "p": rnd["p"], "kills": kills, "start_tick": r.start_tick, "end_tick": r.end_tick,
                         "events": pos["events"], **({"equipment": rnd["equipment"]} if "equipment" in rnd else {})})


class KillMapView(APIView):
    """Project all frags from one read, with no guess across gaps or round boundaries."""

    def get(self, request, match_id):
        from bisect import bisect_right
        from .models import MatchPositions

        match = _visible(request, match_id, fields=("kills", "tickrate"))
        _require_replay(match)
        data = MatchPositions.objects.filter(match=match).values_list("data", flat=True).first()
        if not data or not data.get("rounds"):
            raise NotFound()
        step = data.get("step") or match.tickrate
        points = []
        for index, kill in enumerate(match.kills):
            rnd = data["rounds"].get(str(kill["round"]), {})
            ticks = rnd.get("t", [])
            i = bisect_right(ticks, kill["tick"]) - 1
            if i < 0 or kill["tick"] - ticks[i] > step:
                continue
            for role in ("attacker", "victim"):
                track = rnd.get("p", {}).get(kill.get(role), [])
                for j in (i, i - 1):
                    if j < 0 or j >= len(track) or kill["tick"] - ticks[j] > step:
                        continue
                    sample = track[j]
                    if sample and sample[3] > 0:
                        points.append({"event": index, "role": role, "x": sample[0], "y": sample[1]})
                        break
        return Response({"points": points, "step": step})


class HeatmapView(APIView):
    """GET matches/<id>/heatmap?steamid=&side=T|CT|all → counts of where a player (or everyone) spent live time, on a
    GRID×GRID grid over the match's bounds. Dead samples are not counted."""

    def get(self, request, match_id):
        from .heatmap import get_heatmap

        match = _visible(request, match_id, fields=("map_name",))
        _require_replay(match)
        result = get_heatmap(match, request.query_params.get("steamid") or "", request.query_params.get("side", "all"))
        if result is None:
            raise NotFound("No positions for this match.")
        return Response({**result, "map": match.map_name})


class UtilityView(APIView):
    """GET matches/<id>/utility → per-player utility summary (throws, enemies blinded, teammates blinded, utility damage,
    rounds played) and every throw's landing point (round, kind, x, y, thrower) for the replay's utility view."""

    def get(self, request, match_id):
        match = _visible(request, match_id, fields=("map_name",))
        _require_replay(match)
        projected = utility_projection(match)
        if projected is None:
            raise NotFound("No utility data for this match (analyzed before it was recorded).")
        utility, events = projected
        rounds_in = {}
        for t_players, ct_players in match.rounds.values_list("t_players", "ct_players"):
            for sid in set(t_players) | set(ct_players):
                rounds_in[sid] = rounds_in.get(sid, 0) + 1
        players = []
        for sid, name, damage in match.players.values_list("steamid", "name", "utility_damage"):
            u = utility.get(sid, {})
            rounds = rounds_in.get(sid, 0)
            players.append({"steamid": sid, "name": name, "smokes": u.get("smokes", 0), "flashes": u.get("flashes", 0),
                            "hes": u.get("hes", 0), "fires": u.get("fires", 0),
                            "enemies_blinded": u.get("enemies_blinded"), "enemy_blind_s": u.get("enemy_blind_s"),
                            "team_blinded": u.get("team_blinded"), "team_blind_s": u.get("team_blind_s"),
                            "utility_damage": damage, "rounds": rounds,
                            "damage_per_round": round(damage / max(rounds, 1), 1)})
        players.sort(key=lambda p: (p["enemy_blind_s"] is None, -(p["enemy_blind_s"] or 0)))
        throws = [{"round": int(n), "kind": e["kind"], "x": e["x"], "y": e["y"], "steamid": e.get("steamid"), "tick": e["tick"]}
                  for n, lst in events.items() for e in lst if e["kind"] in ("smoke", "flash", "he", "fire")]
        return Response({"players": players, "throws": throws, "map": match.map_name})
