"""Rule-based coach (spec §5.8): the statistical layer that computes facts first.

Every finding is a rule that fired on stored numbers, with the rounds or counts that triggered it and a confidence that
reflects how much data stood behind it. No LLM is involved here and nothing is invented: a rule needs its inputs, and a
match without utility data simply gets no utility findings. A later LLM layer may phrase these findings; it must not add
facts to them. Text lives in the web i18n files under coach.<id>.*; the API returns ids and parameters."""
from __future__ import annotations

from collections import defaultdict

from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .analytics import _mine, _visible
from .models import CoachDrillCompletion, Match, MatchPositions, PlayerMatchStat, Round
from .round_coach import EARLY_DEATH_S, early_death_rounds, round_evidence

RECURRING_MIN_MATCHES = 3
RECURRING_SHARE = 0.4
CAREER_MATCHES = 20


def _conf(sample: int, high: int, mid: int) -> str:
    return "high" if sample >= high else "medium" if sample >= mid else "low"


def findings_for(match: Match, stat: PlayerMatchStat, rounds_list: list, util_all: dict | None, all_stats: list,
                 *, early_rounds: set[int] | None = None) -> list[dict]:
    """The findings for one player in one match. `rounds_list` is the match's Round rows, `util_all` every player's utility
    summary keyed by steamid (None when the match has none), `all_stats` every player's stat row (for match averages)."""
    out: list[dict] = []

    def add(fid, kind, severity, confidence, rounds=None, **params):
        out.append({"id": fid, "kind": kind, "severity": severity, "confidence": confidence, "rounds": sorted(rounds or [])[:12], "params": params})

    n = max(stat.rounds, 1)
    if util_all is not None:
        utility = util_all.get(stat.steamid, {})
        tb, flashes, hit = utility.get("team_blinded"), utility.get("flashes", 0), utility.get("enemies_blinded")
        # Judged against the rest of the lobby, not an absolute number: on real FACEIT demos the typical player already
        # blinds ~7 teammates a game, so a fixed "3+" would flag everyone. Only a clear outlier is a finding.
        rest = [u["team_blinded"] for sid, u in util_all.items()
                if sid != stat.steamid and u.get("team_blinded") is not None and u.get("flashes", 0) >= 3]
        base = sum(rest) / len(rest) if rest else None
        if base is not None and tb is not None and utility.get("team_blind_s") is not None and tb >= 6 and tb >= 1.5 * max(base, 1):
            add("team_flash", "issue", 3 if tb >= 2 * max(base, 1) else 2, _conf(flashes, 8, 4), count=tb, seconds=utility.get("team_blind_s", 0), avg=round(base, 1))
        if hit is not None and flashes >= 6 and hit / flashes < 0.5:
            add("flash_waste", "issue", 2, _conf(flashes, 10, 6), flashes=flashes, blinded=hit)
        elif hit is not None and flashes >= 6 and hit / flashes >= 1.0:
            add("flash_good", "strength", 1, _conf(flashes, 10, 6), flashes=flashes, blinded=hit)
        others = [s for s in all_stats if s.steamid != stat.steamid and s.rounds]
        avg = sum(s.utility_damage / s.rounds for s in others) / len(others) if others else 0
        mine = stat.utility_damage / n
        if stat.rounds >= 15 and avg >= 3 and mine < avg * 0.5:
            add("low_util_damage", "issue", 1, _conf(stat.rounds, 24, 15), mine=round(mine, 1), avg=round(avg, 1))
    attempts = stat.opening_kills + stat.opening_deaths
    if attempts >= 5:
        pct = round(100 * stat.opening_kills / attempts)
        if pct < 40:
            add("opening_losses", "issue", 2 if pct < 30 else 1, _conf(attempts, 8, 5), won=stat.opening_kills, lost=stat.opening_deaths, pct=pct)
        elif pct >= 60:
            add("entry_good", "strength", 1, _conf(attempts, 8, 5), won=stat.opening_kills, lost=stat.opening_deaths, pct=pct)
    early = early_death_rounds(match, stat.steamid, rounds_list) if early_rounds is None else early_rounds
    if len(early) >= 4:
        add("early_deaths", "issue", 2 if len(early) >= 6 else 1, _conf(stat.rounds, 24, 15), rounds=early, count=len(early), seconds=EARLY_DEATH_S)
    if stat.kast_pct is not None:
        if stat.kast_pct < 60:
            add("low_kast", "issue", 2 if stat.kast_pct < 50 else 1, _conf(stat.rounds, 24, 15), kast=round(stat.kast_pct))
        elif stat.kast_pct >= 78:
            add("high_kast", "strength", 1, _conf(stat.rounds, 24, 15), kast=round(stat.kast_pct))
    if stat.team_kills >= 1:
        add("team_kills", "issue", 2, "high", count=stat.team_kills)
    if stat.clutch_attempts >= 3 and stat.clutch_wins / stat.clutch_attempts >= 0.5:
        add("clutch_good", "strength", 1, _conf(stat.clutch_attempts, 5, 3), won=stat.clutch_wins, attempts=stat.clutch_attempts)
    if stat.adr is not None and stat.adr >= 85 and stat.rounds >= 15:
        add("adr_good", "strength", 1, _conf(stat.rounds, 24, 15), adr=round(stat.adr))
    out.sort(key=lambda f: (f["kind"] != "issue", -f["severity"]))
    return out


def _visible_utility(match: Match) -> dict | None:
    if match.replay_denial or match.replay_pending:
        return None
    utility = MatchPositions.objects.filter(match=match).values_list("data__utility", flat=True).first()
    return utility if isinstance(utility, dict) else None


def _match_findings(match: Match, stat: PlayerMatchStat) -> list[dict]:
    util_all = _visible_utility(match)
    return findings_for(match, stat, list(match.rounds.all()), util_all, list(match.players.all()))


class MatchCoachView(APIView):
    """GET matches/<id>/coach → findings for the signed-in player in that match."""

    def get(self, request, match_id):
        match = _visible(request, match_id, fields=("kills", "tickrate"))
        stat = _mine(request.user).select_related(None).filter(match=match).first()
        if stat is None:
            raise NotFound("You are not in this match (link your Steam account to get coaching).")
        util_all = _visible_utility(match)
        rounds = list(match.rounds.all())
        analysis, early = round_evidence(match, stat.steamid, rounds)
        findings = findings_for(match, stat, rounds, util_all, list(match.players.all()), early_rounds=early)
        response = Response({"player": stat.name, "rounds": stat.rounds, "has_utility": util_all is not None,
                             "findings": findings, "round_analysis": analysis})
        response["Cache-Control"] = "private, no-store"
        return response


def career_recommendations(user) -> dict:
    """Find recurring patterns in the last 20 matches using bounded queries."""
    stats = list(_mine(user).only(
        "match__kills", "match__tickrate", "steamid", "rounds", "utility_damage",
        "opening_kills", "opening_deaths", "kast_pct", "team_kills", "clutch_attempts", "clutch_wins", "adr",
    ).order_by("-match__played_at", "-match__created_at", "-match_id")[:CAREER_MATCHES])
    match_ids = {stat.match_id for stat in stats}
    rounds_by_match = defaultdict(list)
    rounds = Round.objects.filter(match_id__in=match_ids).order_by().only(
        "match_id", "number", "start_tick", "end_tick",
    )
    for rnd in rounds:
        rounds_by_match[rnd.match_id].append(rnd)

    utility_by_match = {
        match_id: utility for match_id, utility in
        MatchPositions.objects.filter(
            match_id__in=match_ids, match__demo__uploads__user=user,
            match__demo__uploads__replay_denial="", match__demo__uploads__replay_pending=False,
        ).values_list("match_id", "data__utility")
        if isinstance(utility, dict)
    }
    stats_by_match = defaultdict(list)
    for stat in PlayerMatchStat.objects.filter(match_id__in=utility_by_match).order_by().only(
        "match_id", "steamid", "rounds", "utility_damage",
    ):
        stats_by_match[stat.match_id].append(stat)

    per = defaultdict(lambda: {"matches": [], "severity": 0, "kind": ""})
    analysed = len(stats)
    for stat in stats:
        mid = stat.match_id
        findings = findings_for(stat.match, stat, rounds_by_match[mid], utility_by_match.get(mid), stats_by_match[mid])
        for finding in findings:
            entry = per[finding["id"]]
            entry["matches"].append(mid)
            entry["severity"] += finding["severity"]
            entry["kind"] = finding["kind"]
    recurring = []
    for fid, entry in per.items():
        matches = len(entry["matches"])
        if matches >= RECURRING_MIN_MATCHES and matches / analysed >= RECURRING_SHARE:
            recurring.append({
                "id": fid, "kind": entry["kind"], "matches": matches, "of": analysed,
                "match_ids": entry["matches"][:10], "score": entry["severity"],
            })
    recurring.sort(key=lambda row: (row["kind"] != "issue", -row["score"], -row["matches"]))
    issues = [row for row in recurring if row["kind"] == "issue"]
    return {
        "analysed": analysed, "enough_data": analysed >= RECURRING_MIN_MATCHES, "issues": issues,
        "strengths": [row for row in recurring if row["kind"] == "strength"],
        "plan": [{"id": row["id"], "matches": row["matches"], "of": row["of"]} for row in issues[:3]],
    }


class CareerCoachView(APIView):
    def get(self, request):
        data = career_recommendations(request.user)
        plan_ids = [row["id"] for row in data["plan"]]
        completed = set(request.user.coach_drills.filter(drill__in=plan_ids).values_list("drill", flat=True))
        data["completed_drills"] = [drill for drill in plan_ids if drill in completed]
        return Response(data, headers={"Cache-Control": "private, no-store"})


class CoachProgressView(APIView):
    parser_classes = [JSONParser]

    def post(self, request):
        payload = request.data
        if not isinstance(payload, dict) or set(payload) != {"id", "completed"}:
            raise ValidationError({"detail": "Provide the drill ID and completion state."})
        drill = payload["id"]
        completed = payload["completed"]
        if not isinstance(drill, str) or drill not in CoachDrillCompletion.Drill.values:
            raise ValidationError({"id": "Unknown training drill."})
        if type(completed) is not bool:
            raise ValidationError({"completed": "Expected true or false."})

        if completed:
            CoachDrillCompletion.objects.get_or_create(user=request.user, drill=drill)
        else:
            request.user.coach_drills.filter(drill=drill).delete()
        return Response({"id": drill, "completed": completed}, headers={"Cache-Control": "private, no-store"})
