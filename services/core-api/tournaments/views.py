from __future__ import annotations

import random

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Notification, Team, TeamMembership, User
from accounts.notifications import notify

from .bracket import (first_round, lb_rounds, lb_slots, loser_target, pairs_by_seed, playoff_pairs, round_robin, size_for, split_groups,
                      standings, winner_target)
from .models import Entry, Fixture, Tournament

MIN_PLAYERS, MAX_PLAYERS = 4, 64
MAX_ACTIVE_PER_OWNER = 3
MIN_GROUP_PLAYERS = 6  # two groups of three
SCORE_FIELDS = ("score_a", "score_b", "counter_a", "counter_b", "reported_by")


def _team_entry(user, team_id):
    if type(team_id) is not int or not 1 <= team_id < 2**63:
        raise ValidationError({"team_id": "Select a team you own."})
    membership = TeamMembership.objects.select_related("team").filter(
        user=user, team_id=team_id, role=TeamMembership.Role.OWNER,
    ).first()
    if membership is None:
        raise PermissionDenied("Only a team owner can register that team.")
    return {"team_id": membership.team_id, "team_name": membership.team.name}


def _registered_team_exists():
    return Exists(Team.objects.filter(pk=OuterRef("team_id")))


def _prune_disbanded_entries(tournament):
    tournament.entries.filter(team_id__isnull=False).filter(~_registered_team_exists()).delete()


def _entry_name(entry):
    return entry.team_name or _name(entry.user)


def _champion_name(t):
    return t.champion_team_name or (_name(t.champion) if t.champion_id else None)



def _name(u) -> str:
    return (u.faceit_nickname or u.username) if u else ""


def _brief(t: Tournament, n: int | None = None) -> dict:
    return {"id": t.id, "name": t.name, "status": t.status, "format": t.format, "mode": t.mode, "max_players": t.max_players, "owner": _name(t.owner),
            "players": n if n is not None else t.entries.count(), "champion": _champion_name(t),
            "created_at": t.created_at}


def _side(fixture, user_id):
    if fixture.player_a_id == user_id:
        return "a"
    if fixture.player_b_id == user_id:
        return "b"
    return None


def _fixture(f: Fixture, names, user_id) -> dict:
    score_status = "none"
    if f.score_a is not None:
        score_status = "final" if f.winner_id else "disputed" if f.counter_a is not None else "pending"
    return {"id": f.id, "slot": f.slot, "bye": f.bye, "void": f.a_void and f.b_void,
            "a": {"id": f.player_a_id, "name": names.get(f.player_a_id, _name(f.player_a))} if f.player_a_id else None,
            "b": {"id": f.player_b_id, "name": names.get(f.player_b_id, _name(f.player_b))} if f.player_b_id else None,
            "winner": f.winner_id, "score_status": score_status, "my_side": _side(f, user_id),
            "score_a": f.score_a, "score_b": f.score_b, "counter_a": f.counter_a, "counter_b": f.counter_b,
            "reported_by": f.reported_by or None}


def _tables(fixtures: list[Fixture], seed: dict) -> dict[int, list[tuple]]:
    """Group number -> [(user id, wins, losses)], best first."""
    groups: dict[int, list[Fixture]] = {}
    for f in fixtures:
        if f.stage == "group":
            groups.setdefault(f.group, []).append(f)
    out = {}
    for g, fx in sorted(groups.items()):
        players = sorted({p for f in fx for p in (f.player_a_id, f.player_b_id) if p})
        results = [(f.winner_id, f.player_b_id if f.winner_id == f.player_a_id else f.player_a_id) for f in fx if f.winner_id]
        out[g] = standings(players, results, seed)
    return out


STAGE_ORDER = ("group", "playoff", "main", "winners", "losers", "final")


def _detail(t: Tournament, me) -> dict:
    entry_rows = t.entries.select_related("user")
    if t.status == Tournament.Status.OPEN and t.mode == Tournament.Mode.TEAM:
        entry_rows = entry_rows.filter(_registered_team_exists())
    entries = list(entry_rows)
    fixtures = list(t.fixtures.select_related("player_a", "player_b", "winner"))
    names = {e.user_id: _entry_name(e) for e in entries}
    stages: dict[tuple, dict[int, list]] = {}
    for f in fixtures:
        stages.setdefault((f.stage, f.group), {}).setdefault(f.round, []).append(_fixture(f, names, me.pk))
    listed = [{"stage": s, "group": g, "rounds": [{"round": r, "fixtures": fx} for r, fx in sorted(rounds.items())]}
              for (s, g), rounds in sorted(stages.items(), key=lambda kv: (STAGE_ORDER.index(kv[0][0]), kv[0][1]))]
    tables = _tables(fixtures, {e.user_id: e.seed for e in entries})
    return {**_brief(t, len(entries)), "description": t.description, "is_owner": t.owner_id == me.pk,
            "joined": any(e.user_id == me.pk for e in entries),
            "entries": [{"id": e.user_id, "name": names[e.user_id], "seed": e.seed, "team_id": e.team_id} for e in sorted(entries, key=lambda e: (e.seed or 999, e.id))],
            "rounds": next((s["rounds"] for s in listed if s["stage"] == "main"), []),  # single elimination only
            "stages": listed,
            "standings": [{"group": g, "rows": [{"id": p, "name": names.get(p, ""), "wins": w, "losses": l} for p, w, l in rows]}
                          for g, rows in tables.items()]}


def _finish(t: Tournament, winner_id) -> None:
    t.status, t.champion_id = Tournament.Status.FINISHED, winner_id
    t.champion_team_name = (
        t.entries.filter(user_id=winner_id).values_list("team_name", flat=True).first() or ""
        if t.mode == Tournament.Mode.TEAM else ""
    )
    t.save(update_fields=["status", "champion", "champion_team_name"])
    winner = _champion_name(t)
    for e in t.entries.select_related("user"):
        notify(e.user, "tournament_end", url=f"/tournaments/{t.id}", dedupe_key=f"tournament-end-{t.id}", defer_delivery=True, name=t.name, winner=winner)


def _place(t: Tournament, target: tuple, player_id) -> None:
    """Double elimination: send a player (or, when None, the news that nobody is coming) to (stage, round, slot, side)."""
    stage, rnd, slot, side = target
    f = Fixture.objects.select_for_update().get(tournament=t, stage=stage, round=rnd, slot=slot)
    letter = "a" if side == 0 else "b"
    if player_id is None:
        setattr(f, f"{letter}_void", True)
    else:
        setattr(f, f"player_{letter}_id", player_id)
    present = f.player_a_id or f.player_b_id
    if (f.a_void and f.b_void) or (present and (f.a_void or f.b_void)):  # nothing to play: pass on at once
        f.bye, f.winner_id = True, present
        f.save()
        _advance(f)
    else:
        f.save()


def _k(t: Tournament) -> int:
    return t.fixtures.filter(stage="winners").order_by("-round").values_list("round", flat=True).first()


def _playoff(t: Tournament) -> None:
    fixtures = list(t.fixtures.all())
    tables = _tables(fixtures, {e.user_id: e.seed for e in t.entries.all()})
    pairs = playoff_pairs([[p for p, _, _ in rows] for _, rows in sorted(tables.items())])
    size = len(pairs) * 2
    for r in range(1, size.bit_length()):
        for slot in range(size >> r):
            pa, pb = pairs[slot] if r == 1 else (None, None)
            Fixture.objects.create(tournament=t, stage="playoff", round=r, slot=slot, player_a_id=pa, player_b_id=pb)


def _advance(fixture: Fixture) -> None:
    """Move people on after `fixture` is decided (its winner is None only for a match nobody will play)."""
    t = fixture.tournament
    stage = fixture.stage
    if stage == "group":
        if not t.fixtures.filter(stage="group", winner__isnull=True).exists():
            _playoff(t)
        return
    if stage in ("main", "playoff"):
        final = t.fixtures.filter(stage=stage).order_by("-round").values_list("round", flat=True).first()
        if fixture.round == final:
            _finish(t, fixture.winner_id)
            return
        nxt = Fixture.objects.select_for_update().get(tournament=t, stage=stage, round=fixture.round + 1, slot=fixture.slot // 2)
        setattr(nxt, "player_a_id" if fixture.slot % 2 == 0 else "player_b_id", fixture.winner_id)
        nxt.save(update_fields=["player_a", "player_b"])
        return
    if stage == "final":
        # Side a comes from the winners bracket and has not lost yet: if side b takes the first final, both have one defeat.
        if fixture.round == 1 and fixture.winner_id == fixture.player_b_id:
            Fixture.objects.create(tournament=t, stage="final", round=2, slot=0, player_a_id=fixture.player_a_id, player_b_id=fixture.player_b_id)
        else:
            _finish(t, fixture.winner_id)
        return
    k = _k(t)
    _place(t, winner_target(stage, fixture.round, fixture.slot, k), fixture.winner_id)
    if stage == "winners":
        loser = None if fixture.bye else (fixture.player_b_id if fixture.winner_id == fixture.player_a_id else fixture.player_a_id)
        _place(t, loser_target(fixture.round, fixture.slot, k), loser)


def _draw_elimination(t: Tournament, entries: list, double: bool) -> None:
    order = first_round([e.user_id for e in entries], random.Random())
    seed_of = {p: s for sa, sb, pa, pb in order for s, p in ((sa, pa), (sb, pb)) if p}
    for e in entries:
        e.seed = seed_of[e.user_id]
        e.save(update_fields=["seed"])
    _build_elimination(t, order, double)


def _build_elimination(t: Tournament, order: list, double: bool) -> None:
    """Create the bracket for a finished draw (`order` = round 1 pairs) and move the byes on."""
    size = size_for(sum(p is not None for _, _, a, b in order for p in (a, b)))
    k = size.bit_length() - 1
    stage = "winners" if double else "main"
    for r in range(1, k + 1):
        for slot in range(size >> r):
            Fixture.objects.create(tournament=t, stage=stage, round=r, slot=slot)
    if double:
        for r in range(1, lb_rounds(k) + 1):
            for slot in range(lb_slots(k, r)):
                Fixture.objects.create(tournament=t, stage="losers", round=r, slot=slot)
        Fixture.objects.create(tournament=t, stage="final", round=1, slot=0)
    for slot, (_, _, pa, pb) in enumerate(order):
        f = Fixture.objects.get(tournament=t, stage=stage, round=1, slot=slot)
        f.player_a_id, f.player_b_id = pa, pb
        if pa is None or pb is None:  # a bye: the present player moves on without playing
            f.bye, f.winner_id = True, pa or pb
        f.save()
        if f.bye:
            _advance(f)


def _draw_groups(t: Tournament, entries: list) -> None:
    by_id = {e.user_id: e for e in entries}
    number = 0
    for g, players in enumerate(split_groups(list(by_id), random.Random()), start=1):
        for p in players:  # the draw position doubles as the last tie-break
            number += 1
            by_id[p].seed = number
            by_id[p].save(update_fields=["seed"])
        for r, pairs in enumerate(round_robin(players), start=1):
            for slot, (pa, pb) in enumerate(pairs):
                Fixture.objects.create(tournament=t, stage="group", group=g, round=r, slot=slot, player_a_id=pa, player_b_id=pb)


class TournamentsView(APIView):
    def get(self, request):
        qs = Tournament.objects.select_related("owner", "champion").exclude(status=Tournament.Status.CANCELLED)
        active_entries = Entry.objects.filter(tournament_id=OuterRef("pk")).filter(
            Q(team_id__isnull=True) | ~Q(tournament__status=Tournament.Status.OPEN) | Q(_registered_team_exists()),
        )
        if request.query_params.get("mine"):
            qs = qs.filter(Q(Exists(active_entries.filter(user=request.user))) | Q(owner=request.user))
        counts = active_entries.order_by().values("tournament_id")
        counts = counts.annotate(total=Count("pk")).values("total")
        recent = qs.annotate(entry_count=Coalesce(Subquery(counts), 0)).order_by("-created_at", "-id")[:60]
        results = [_brief(t, t.entry_count) for t in recent]
        payload = {"results": results, "modes": Tournament.Mode.values} if request.query_params.get("modes") == "1" else results
        return Response(payload, headers={"Cache-Control": "private, no-store"})

    def post(self, request):
        name = str(request.data.get("name") or "").strip()
        if not 3 <= len(name) <= 80:
            raise ValidationError({"name": "Name must be 3-80 characters."})
        try:
            size = int(request.data.get("max_players", 16))
        except (TypeError, ValueError):
            raise ValidationError({"max_players": "Must be a number."})
        if not MIN_PLAYERS <= size <= MAX_PLAYERS:
            raise ValidationError({"max_players": f"Between {MIN_PLAYERS} and {MAX_PLAYERS} players."})
        fmt = request.data.get("format") or Tournament.Format.SINGLE
        if fmt not in Tournament.Format.values:
            raise ValidationError({"format": "Choose single, double or groups."})
        if fmt == Tournament.Format.GROUPS and size < MIN_GROUP_PLAYERS:
            raise ValidationError({"max_players": f"A group stage needs at least {MIN_GROUP_PLAYERS} places."})
        mode = request.data.get("mode", Tournament.Mode.SOLO)
        if mode not in Tournament.Mode.values:
            raise ValidationError({"mode": "Choose solo or team."})
        with transaction.atomic():
            User.objects.select_for_update().only("pk").get(pk=request.user.pk)
            active = Tournament.objects.filter(owner=request.user, status__in=[Tournament.Status.OPEN, Tournament.Status.RUNNING]).count()
            if active >= MAX_ACTIVE_PER_OWNER:
                raise ValidationError({"detail": f"You can run at most {MAX_ACTIVE_PER_OWNER} tournaments at a time.", "code": "limit"})
            if mode == Tournament.Mode.SOLO and "team_id" in request.data:
                raise ValidationError({"team_id": "Solo tournaments use player registration."})
            team = _team_entry(request.user, request.data.get("team_id")) if mode == Tournament.Mode.TEAM else {}
            t = Tournament.objects.create(owner=request.user, name=name, max_players=size, format=fmt, mode=mode,
                                          description=str(request.data.get("description") or "").strip()[:500])
            Entry.objects.create(tournament=t, user=request.user, **team)
        return Response(_detail(t, request.user), status=status.HTTP_201_CREATED)


class TournamentView(APIView):
    def get(self, request, pk):
        return Response(_detail(get_object_or_404(Tournament.objects.select_related("owner", "champion"), pk=pk), request.user),
                        headers={"Cache-Control": "private, no-store"})


class JoinView(APIView):
    def post(self, request, pk):
        with transaction.atomic():
            t = get_object_or_404(Tournament.objects.select_for_update(), pk=pk)
            if t.status != Tournament.Status.OPEN:
                raise ValidationError({"detail": "Registration is closed."})
            if t.mode == Tournament.Mode.TEAM:
                _prune_disbanded_entries(t)
            if t.entries.filter(user=request.user).exists():
                raise ValidationError({"detail": "Already joined."})
            if t.entries.count() >= t.max_players:
                raise ValidationError({"detail": "The tournament is full."})
            if t.mode == Tournament.Mode.SOLO and "team_id" in request.data:
                raise ValidationError({"team_id": "Solo tournaments use player registration."})
            team = _team_entry(request.user, request.data.get("team_id")) if t.mode == Tournament.Mode.TEAM else {}
            if team and t.entries.filter(team_id=team["team_id"]).exists():
                raise ValidationError({"team_id": "This team has already registered."})
            Entry.objects.create(tournament=t, user=request.user, **team)
        return Response(_detail(t, request.user), status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        with transaction.atomic():
            t = get_object_or_404(Tournament.objects.select_for_update(), pk=pk)
            if t.status != Tournament.Status.OPEN:
                raise ValidationError({"detail": "You cannot leave after the start."})
            t.entries.filter(user=request.user).delete()
        return Response(_detail(t, request.user))


def _owner_tournament(request, pk, lock=False):
    qs = Tournament.objects.select_for_update() if lock else Tournament.objects
    t = get_object_or_404(qs, pk=pk)
    if t.owner_id != request.user.pk:
        raise PermissionDenied("Only the organiser can do this.")
    return t


class StartView(APIView):
    def post(self, request, pk):
        with transaction.atomic():
            t = _owner_tournament(request, pk, lock=True)
            if t.status != Tournament.Status.OPEN:
                raise ValidationError({"detail": "Already started or closed."})
            if t.mode == Tournament.Mode.TEAM:
                # Keep current teams through the draw so deletion cannot race start validation.
                team_ids = t.entries.filter(team_id__isnull=False).values_list("team_id", flat=True)
                list(Team.objects.select_for_update().filter(pk__in=team_ids).order_by("pk").values_list("pk", flat=True))
                _prune_disbanded_entries(t)
            entries = list(t.entries.select_related("user"))
            need = MIN_GROUP_PLAYERS if t.format == Tournament.Format.GROUPS else MIN_PLAYERS
            if len(entries) < need:
                raise ValidationError({"detail": f"At least {need} players are needed.", "code": "too_few"})
            if t.mode == Tournament.Mode.TEAM:
                owner_pairs = set(TeamMembership.objects.filter(
                    team_id__in=[entry.team_id for entry in entries], role=TeamMembership.Role.OWNER,
                ).values_list("team_id", "user_id"))
                if any((entry.team_id, entry.user_id) not in owner_pairs for entry in entries):
                    raise ValidationError({"detail": "A registered team or its owner has changed. Update registration before starting.",
                                           "code": "team_changed"})
            if t.format == Tournament.Format.GROUPS:
                _draw_groups(t, entries)
            else:
                _draw_elimination(t, entries, double=t.format == Tournament.Format.DOUBLE)
            t.status, t.started_at = Tournament.Status.RUNNING, timezone.now()
            t.save(update_fields=["status", "started_at"])
            for e in entries:
                notify(e.user, "tournament_start", url=f"/tournaments/{t.id}", dedupe_key=f"tournament-start-{t.id}", defer_delivery=True, name=t.name)
        return Response(_detail(t, request.user))


class ResultView(APIView):
    def delete(self, request, pk, fixture_id):
        with transaction.atomic():
            t = _owner_tournament(request, pk, lock=True)
            if t.status not in (Tournament.Status.RUNNING, Tournament.Status.FINISHED):
                raise ValidationError({"detail": "The tournament is not running."})
            f = get_object_or_404(Fixture, pk=fixture_id, tournament=t)
            if request.query_params.get("reports") == "1":
                if t.status != Tournament.Status.RUNNING or f.bye or f.winner_id or f.score_a is None:
                    raise ValidationError({"detail": "This match has no pending or disputed score report."})
                f.score_a = f.score_b = f.counter_a = f.counter_b = None
                f.reported_by = ""
                f.save(update_fields=SCORE_FIELDS)
            else:
                if f.bye or not f.winner_id:
                    raise ValidationError({"detail": "This match has no result to take back."})
                _undo(t, f)
        return Response(_detail(Tournament.objects.get(pk=pk), request.user))

    def post(self, request, pk, fixture_id):
        payload = request.data
        if not isinstance(payload, dict):
            raise ValidationError({"detail": "Provide a result object."})
        with transaction.atomic():
            t = get_object_or_404(Tournament.objects.select_for_update(), pk=pk)
            f = get_object_or_404(Fixture, pk=fixture_id, tournament=t)
            if "winner" in payload:
                _legacy_result(t, f, request.user, payload)
            else:
                _score_result(t, f, request.user, payload)
        return Response(_detail(Tournament.objects.get(pk=pk), request.user))


def _legacy_result(t, f, user, payload):
    if user.pk != t.owner_id:
        raise PermissionDenied("Only the organiser can do this.")
    if t.mode != Tournament.Mode.SOLO or f.score_a is not None or set(payload) != {"winner"}:
        raise ValidationError({"detail": "Enter the score for this fixture."})
    _check_playable(t, f)
    try:
        winner = int(payload["winner"])
    except (TypeError, ValueError, OverflowError):
        raise ValidationError({"winner": "Pick a winner."})
    if winner not in (f.player_a_id, f.player_b_id):
        raise ValidationError({"winner": "The winner must be one of the two players."})
    f.winner_id = winner
    f.save(update_fields=["winner"])
    _advance(f)


def _check_playable(t, f):
    if t.status != Tournament.Status.RUNNING:
        raise ValidationError({"detail": "The tournament is not running."})
    if f.bye or f.winner_id or not (f.player_a_id and f.player_b_id):
        raise ValidationError({"detail": "This match cannot take a result (already decided or waiting for participants)."})


def _score_result(t, f, user, payload):
    resolve = payload.get("resolve", False)
    if type(resolve) is not bool or set(payload) not in ({"score_a", "score_b"}, {"score_a", "score_b", "resolve"}):
        raise ValidationError({"detail": "Provide both scores and an optional resolution flag."})
    side = _side(f, user.pk)
    if resolve and user.pk != t.owner_id:
        raise PermissionDenied("Only the organiser can resolve a score.")
    if not resolve and not side:
        raise PermissionDenied("Only participants can report a score.")
    score = (payload["score_a"], payload["score_b"])
    if any(type(value) is not int or not 0 <= value <= 99 for value in score) or score[0] == score[1]:
        raise ValidationError({"detail": "Scores must be different integers between 0 and 99."})
    first = (f.score_a, f.score_b)
    counter = (f.counter_a, f.counter_b)
    if f.winner_id and score == first:
        return  # A lost response must not advance the bracket twice.
    _check_playable(t, f)
    if resolve:
        f.score_a, f.score_b = score
        f.counter_a = f.counter_b = None
        f.reported_by = ""
    elif f.score_a is None:
        f.score_a, f.score_b = score
        f.reported_by = side
        f.save(update_fields=SCORE_FIELDS)
        return
    elif score == (first if side == f.reported_by else counter):
        return
    elif f.counter_a is not None or side == f.reported_by:
        raise ValidationError({"detail": "Ask the organiser to resolve this score."})
    elif score != first:
        f.counter_a, f.counter_b = score
        f.save(update_fields=["counter_a", "counter_b"])
        return

    f.winner_id = f.player_a_id if score[0] > score[1] else f.player_b_id
    f.save(update_fields=[*SCORE_FIELDS, "winner"])
    _advance(f)


def _place_of(f: Fixture) -> tuple:
    return f.stage, f.group, f.round, f.slot


def _undo(t: Tournament, target: Fixture) -> None:
    """Take one result back by putting the draw back as it was and entering every other result again. A result that can no longer
    be entered was built on the one being removed: refuse then, and the surrounding transaction leaves everything as it was."""
    fixtures = list(t.fixtures.all())
    entries = list(t.entries.all())
    first = [f for f in fixtures if f.stage in ("main", "winners") and f.round == 1]
    if any(not f.bye and not (f.player_a_id and f.player_b_id) for f in first) or (
            t.format == Tournament.Format.GROUPS and any(f.stage == "group" and not (f.player_a_id and f.player_b_id) for f in fixtures)):
        raise ValidationError({"detail": "A player of this tournament has deleted their account, so results can no longer be changed."})
    kept = [f for f in fixtures if f.pk != target.pk and not f.bye and (f.winner_id or f.score_a is not None)]
    t.status, t.champion, t.champion_team_name = Tournament.Status.RUNNING, None, ""
    t.save(update_fields=["status", "champion", "champion_team_name"])
    Notification.objects.filter(kind="tournament_end", dedupe_key=f"tournament-end-{t.id}").delete()
    if t.format == Tournament.Format.GROUPS:
        t.fixtures.filter(stage="playoff").delete()
        t.fixtures.update(winner=None, score_a=None, score_b=None, counter_a=None, counter_b=None, reported_by="")
    else:
        t.fixtures.all().delete()
        seeded = [e.user_id for e in sorted(entries, key=lambda e: e.seed or 999)]
        _build_elimination(t, pairs_by_seed(seeded), double=t.format == Tournament.Format.DOUBLE)
    while kept:
        waiting = []
        for previous in kept:
            stage, group, rnd, slot = _place_of(previous)
            f = t.fixtures.filter(stage=stage, group=group, round=rnd, slot=slot, winner__isnull=True).first()
            if f and (f.player_a_id, f.player_b_id) == (previous.player_a_id, previous.player_b_id):
                for field in SCORE_FIELDS:
                    setattr(f, field, getattr(previous, field))
                f.winner_id = previous.winner_id
                f.save(update_fields=[*SCORE_FIELDS, "winner"])
                if f.winner_id:
                    _advance(f)
            else:
                waiting.append(previous)
        if len(waiting) == len(kept):
            raise ValidationError({"detail": "Later matches have results or reports based on this result.", "code": "depends"})
        kept = waiting


class CancelView(APIView):
    def post(self, request, pk):
        with transaction.atomic():
            t = _owner_tournament(request, pk, lock=True)
            if t.status in (Tournament.Status.FINISHED, Tournament.Status.CANCELLED):
                raise ValidationError({"detail": "Already closed."})
            t.status = Tournament.Status.CANCELLED
            t.save(update_fields=["status"])
        return Response(_detail(t, request.user))
