"""Personal analytics and the leaderboard (spec §5.4, §8.2). Every number is an aggregate of stored PlayerMatchStat rows;
a metric with no data is null, never estimated."""
from __future__ import annotations

from collections import defaultdict

from config.media import clip_url
from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .posters import poster_url
from . import integrity
from .models import PlayerMatchStat

MIN_LEADERBOARD_MATCHES = 3  # a ranking from one lucky game says nothing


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
        rows = list(_mine(request.user))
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


class LeaderboardView(APIView):
    """GET → players ranked by average rating over matches the integrity policy lets count (verified enough, low risk,
    not flagged). Only users whose stats are set to public are listed (spec §10.2) plus the requester, who also sees how many of their
    matches were left out and why."""

    def get(self, request):
        from accounts.friends import friend_ids

        users = User.objects.filter(Q(stats_visibility=User.Visibility.PUBLIC) | Q(pk=request.user.pk)
                                    | Q(stats_visibility=User.Visibility.FRIENDS, pk__in=friend_ids(request.user))).distinct()
        board, mine = [], None
        for u in users:
            rows = list(_mine(u))
            counted = [r for r in rows if integrity.leaderboard_eligible(r.match)]
            excluded = {"unverified": 0, "risk": 0, "flagged": 0}
            for r in rows:
                if r in counted:
                    continue
                m = r.match
                excluded["flagged" if m.review_status == "flagged" else "unverified" if m.verification == "unverified" else "risk"] += 1
            entry = {"user": u.faceit_nickname or u.username, "matches": len(counted), **{k: v for k, v in _agg(counted).items() if k in ("kd", "adr", "rating", "kast_pct")},
                     "me": u.pk == request.user.pk}
            if u.pk == request.user.pk:
                mine = {**entry, "excluded": excluded, "needs": max(0, MIN_LEADERBOARD_MATCHES - len(counted)),
                        "public": u.stats_visibility == User.Visibility.PUBLIC}
            if len(counted) >= MIN_LEADERBOARD_MATCHES and entry["rating"] is not None:
                board.append(entry)
        board.sort(key=lambda e: -e["rating"])
        for i, e in enumerate(board, 1):
            e["rank"] = i
        return Response({"min_matches": MIN_LEADERBOARD_MATCHES, "results": board, "me": mine})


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
        qs = Highlight.objects.filter(match__demo__uploads__user=u).select_related("match").distinct()
        me = Q(steamid=u.steam_id) if u.steam_id else Q(pk__in=[])
        qs = qs.filter(me)
        types = [t for t in request.query_params.get("type", "").split(",") if t]
        if types:
            qs = qs.filter(type__in=types)
        qs = qs.order_by("-match__played_at", "-match__created_at", "round_number")[:300]
        rows = list(qs)
        ready = {}
        for c in Clip.objects.filter(match_id__in={h.match_id for h in rows}, kind="moment", status="ready", requested_by=u).exclude(file=""):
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
        matches = Match.objects.filter(demo__uploads__user=u).select_related("demo").distinct().order_by("-played_at", "-created_at") if u.steam_id else []
        for m in matches:
            rounds: dict[int, dict] = {}
            for k in m.kills or []:
                w = weapon_of(k)
                if k.get("attacker") != u.steam_id or k.get("attacker_team") == k.get("victim_team") or not w or w in ("world", "planted_c4"):
                    continue
                totals[w] = totals.get(w, 0) + 1
                if w == weapon:
                    r = rounds.setdefault(k["round"], {"round": k["round"], "kills": 0, "headshots": 0})
                    r["kills"] += 1
                    r["headshots"] += bool(k.get("headshot"))
            if rounds:
                found.append((m, [rounds[n] for n in sorted(rounds)]))
        out = []
        if found:
            videos: dict = {}  # newest of each wins; a ready one beats one still in the queue
            clips = Clip.objects.filter(match__in=[m for m, _ in found], requested_by=u, steamid=u.steam_id).exclude(status="failed").order_by("id")
            for c in clips:
                if c.options.get("weapon") != weapon:
                    continue
                k = (c.match_id, 0 if c.kind == "montage" else c.round_number)
                if c.status == "ready" or k not in videos or videos[k].status != "ready":
                    videos[k] = c
            for m, rows in found:
                out.append({"match_id": m.id, "map": m.map_name, "at": m.played_at or m.created_at, "score": _score(m.teams, u.steam_id),
                            "kills": sum(r["kills"] for r in rows), "can_record": bool(m.demo.file), "video": _video(videos.get((m.id, 0))),
                            "rounds": [{**r, "video": _video(videos.get((m.id, r["round"])))} for r in rows]})
        return Response({"weapons": dict(sorted(totals.items(), key=lambda x: -x[1])), "steamid": u.steam_id or "", "matches": out})


class PublicProfileView(APIView):
    """GET players/<username> → what that user chose to make public (spec §10.2, private by default).

    Each section has its own consent flag: profile (the page itself), stats, matches, highlights. A profile that is not
    answers 404 unless the viewer may see it (public → anyone, friends → accepted friends and the owner, private → the owner
    only), exactly like a name that does not exist, so private accounts cannot be probed. The same rule applies to each
    section. The Steam ID appears only with show_steam_id."""

    permission_classes = []  # anonymous visitors allowed; a signed-in viewer is identified so "friends" can work

    def get(self, request, username):
        from .models import Clip, Highlight

        from accounts.friends import can_view

        u = User.objects.filter(username__iexact=username).first()
        if not u or not can_view(u.profile_visibility, u, request.user):
            return Response({"detail": "Not found."}, status=404)
        see = lambda level: can_view(level, u, request.user)  # noqa: E731
        rows = list(_mine(u))
        out: dict = {"username": u.username, "faceit_nickname": u.faceit_nickname or None,
                     "steam_id": u.steam_id if u.show_steam_id else None, "joined": u.date_joined,
                     "sections": {"stats": see(u.stats_visibility), "matches": see(u.match_visibility),
                                  "highlights": see(u.highlight_visibility)}}
        if see(u.stats_visibility):
            out["stats"] = _agg(rows) if rows else None
            out["rating_formula"] = "hltv_1_0"
        if see(u.match_visibility):
            recent = []
            for r in reversed(rows[-10:]):
                m = r.match
                mine = next((t for t in m.teams or [] if r.steamid in t.get("players", [])), None)
                other = next((t for t in m.teams or [] if t is not mine), None)
                recent.append({"map": m.map_name, "at": m.played_at or m.created_at, "result": _result(m, r.steamid),
                               "score": [mine.get("score"), other.get("score")] if mine and other else None,
                               "kills": r.kills, "deaths": r.deaths, "assists": r.assists, "rating": r.rating,
                               "verification": m.verification})  # no match id: the match page itself stays private
            out["matches"] = recent
        if see(u.highlight_visibility) and u.steam_id:
            clips = (Clip.objects.filter(requested_by=u, kind="moment", status="ready", steamid=u.steam_id).exclude(file="")
                     .select_related("match").order_by("-finished_at")[:12])
            out["highlights"] = [{"map": c.match.map_name, "round": c.round_number, "seconds": c.duration_s,
                                  "clip_url": clip_url(c)} for c in clips]
        return Response(out)


GRID = 48  # heatmap resolution (cells per side)


def _visible(request, match_id):
    from django.shortcuts import get_object_or_404

    from .models import Match

    return get_object_or_404(Match.objects.filter(demo__uploads__user=request.user).distinct(), pk=match_id)


class PositionsView(APIView):
    """GET matches/<id>/positions?round=N → that round's samples plus who is on which side and the map bounds
    (the viewer fits the picture to the data's own extent; no radar image is shipped yet)."""

    def get(self, request, match_id):
        from rest_framework.exceptions import NotFound, ValidationError

        match = _visible(request, match_id)
        pos = getattr(match, "positions", None)
        if pos is None or not pos.data:
            raise NotFound("No positions for this match (analyzed before they were recorded, or unavailable).")
        try:
            n = int(request.query_params["round"])
        except (KeyError, ValueError):
            raise ValidationError({"round": "A round number is required."})
        rnd = pos.data["rounds"].get(str(n))
        r = match.rounds.filter(number=n).first()
        if rnd is None or r is None:
            raise NotFound("No such round.")
        names = {p.steamid: p.name for p in match.players.all()}
        xs = [c[0] for rr in pos.data["rounds"].values() for arr in rr["p"].values() for c in arr if c]
        ys = [c[1] for rr in pos.data["rounds"].values() for arr in rr["p"].values() for c in arr if c]
        kills = [{"tick": k["tick"], "attacker": k.get("attacker"), "victim": k["victim"], "weapon": k.get("weapon", ""),
                  "headshot": k.get("headshot", False)} for k in match.kills if k["round"] == n]
        return Response({"step": pos.data["step"], "tickrate": match.tickrate, "map": match.map_name, "round": n,
                         "winner": r.winner, "bounds": [min(xs), min(ys), max(xs), max(ys)] if xs else None,
                         "t_players": r.t_players, "ct_players": r.ct_players, "names": names,
                         "t": rnd["t"], "p": rnd["p"], "kills": kills, "start_tick": r.start_tick,
                         "events": pos.data.get("events", {}).get(str(n), [])})


class HeatmapView(APIView):
    """GET matches/<id>/heatmap?steamid=&side=T|CT|all → counts of where a player (or everyone) spent live time, on a
    GRID×GRID grid over the match's bounds. Dead samples are not counted."""

    def get(self, request, match_id):
        from rest_framework.exceptions import NotFound

        match = _visible(request, match_id)
        pos = getattr(match, "positions", None)
        if pos is None or not pos.data:
            raise NotFound("No positions for this match.")
        sid = request.query_params.get("steamid") or ""
        side = request.query_params.get("side", "all")
        rounds = {r.number: r for r in match.rounds.all()}
        pts = []
        for n, rr in pos.data["rounds"].items():
            r = rounds.get(int(n))
            if r is None:
                continue
            for who, arr in rr["p"].items():
                if sid and who != sid:
                    continue
                mine_side = "T" if who in r.t_players else "CT"
                if side in ("T", "CT") and mine_side != side:
                    continue
                pts += [(c[0], c[1]) for c in arr if c and c[3] > 0]
        allx = [c[0] for rr in pos.data["rounds"].values() for arr in rr["p"].values() for c in arr if c]
        ally = [c[1] for rr in pos.data["rounds"].values() for arr in rr["p"].values() for c in arr if c]
        if not allx:
            raise NotFound("No positions for this match.")
        x0, y0, x1, y1 = min(allx), min(ally), max(allx), max(ally)
        w, h = max(x1 - x0, 1), max(y1 - y0, 1)
        grid = [[0] * GRID for _ in range(GRID)]
        for x, y in pts:
            gx, gy = min(GRID - 1, int((x - x0) / w * GRID)), min(GRID - 1, int((y - y0) / h * GRID))
            grid[gy][gx] += 1
        return Response({"grid": grid, "bounds": [x0, y0, x1, y1], "samples": len(pts), "map": match.map_name})


class UtilityView(APIView):
    """GET matches/<id>/utility → per-player utility summary (throws, enemies blinded, teammates blinded, utility damage,
    rounds played) and every throw's landing point (round, kind, x, y, thrower) for the replay's utility view."""

    def get(self, request, match_id):
        from rest_framework.exceptions import NotFound

        match = _visible(request, match_id)
        pos = getattr(match, "positions", None)
        if pos is None or "utility" not in pos.data:
            raise NotFound("No utility data for this match (analyzed before it was recorded).")
        stats = {s.steamid: s for s in match.players.all()}
        rounds_in = {}
        for r in match.rounds.all():
            for sid in set(r.t_players) | set(r.ct_players):
                rounds_in[sid] = rounds_in.get(sid, 0) + 1
        players = []
        for sid, name in {p.steamid: p.name for p in match.players.all()}.items():
            u = pos.data["utility"].get(sid, {})
            st = stats.get(sid)
            n = max(rounds_in.get(sid, 0), 1)
            players.append({"steamid": sid, "name": name, "smokes": u.get("smokes", 0), "flashes": u.get("flashes", 0),
                            "hes": u.get("hes", 0), "fires": u.get("fires", 0),
                            "enemies_blinded": u.get("enemies_blinded", 0), "enemy_blind_s": u.get("enemy_blind_s", 0),
                            "team_blinded": u.get("team_blinded", 0), "team_blind_s": u.get("team_blind_s", 0),
                            "utility_damage": st.utility_damage if st else 0, "rounds": rounds_in.get(sid, 0),
                            "damage_per_round": round((st.utility_damage if st else 0) / n, 1)})
        players.sort(key=lambda p: -p["enemy_blind_s"])
        throws = [{"round": int(n), "kind": e["kind"], "x": e["x"], "y": e["y"], "steamid": e.get("steamid"), "tick": e["tick"]}
                  for n, lst in pos.data.get("events", {}).items() for e in lst if e["kind"] in ("smoke", "flash", "he", "fire")]
        return Response({"players": players, "throws": throws, "map": match.map_name})
