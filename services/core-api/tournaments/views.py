from __future__ import annotations

import random

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.notifications import notify

from .bracket import (first_round, lb_rounds, lb_slots, loser_target, pairs_by_seed, playoff_pairs, round_robin, size_for, split_groups,
                      standings, winner_target)
from .models import Entry, Fixture, Tournament

MIN_PLAYERS, MAX_PLAYERS = 4, 64
MAX_ACTIVE_PER_OWNER = 3
MIN_GROUP_PLAYERS = 6  # two groups of three


def _name(u) -> str:
    return (u.faceit_nickname or u.username) if u else ""


def _brief(t: Tournament, n: int | None = None) -> dict:
    return {"id": t.id, "name": t.name, "status": t.status, "format": t.format, "max_players": t.max_players, "owner": _name(t.owner),
            "players": n if n is not None else t.entries.count(), "champion": _name(t.champion) if t.champion_id else None,
            "created_at": t.created_at}


def _fixture(f: Fixture) -> dict:
    return {"id": f.id, "slot": f.slot, "bye": f.bye, "void": f.a_void and f.b_void,
            "a": {"id": f.player_a_id, "name": _name(f.player_a)} if f.player_a_id else None,
            "b": {"id": f.player_b_id, "name": _name(f.player_b)} if f.player_b_id else None,
            "winner": f.winner_id}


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
    entries = list(t.entries.select_related("user"))
    fixtures = list(t.fixtures.select_related("player_a", "player_b", "winner"))
    stages: dict[tuple, dict[int, list]] = {}
    for f in fixtures:
        stages.setdefault((f.stage, f.group), {}).setdefault(f.round, []).append(_fixture(f))
    listed = [{"stage": s, "group": g, "rounds": [{"round": r, "fixtures": fx} for r, fx in sorted(rounds.items())]}
              for (s, g), rounds in sorted(stages.items(), key=lambda kv: (STAGE_ORDER.index(kv[0][0]), kv[0][1]))]
    names = {e.user_id: _name(e.user) for e in entries}
    tables = _tables(fixtures, {e.user_id: e.seed for e in entries})
    return {**_brief(t, len(entries)), "description": t.description, "is_owner": t.owner_id == me.pk,
            "joined": any(e.user_id == me.pk for e in entries),
            "entries": [{"id": e.user_id, "name": _name(e.user), "seed": e.seed} for e in sorted(entries, key=lambda e: (e.seed or 999, e.id))],
            "rounds": next((s["rounds"] for s in listed if s["stage"] == "main"), []),  # single elimination only
            "stages": listed,
            "standings": [{"group": g, "rows": [{"id": p, "name": names.get(p, ""), "wins": w, "losses": l} for p, w, l in rows]}
                          for g, rows in tables.items()]}


def _finish(t: Tournament, winner_id) -> None:
    t.status, t.champion_id = Tournament.Status.FINISHED, winner_id
    t.save(update_fields=["status", "champion"])
    for e in t.entries.select_related("user"):
        notify(e.user, "tournament_end", url=f"/tournaments/{t.id}", dedupe_key=f"tournament-end-{t.id}", name=t.name, winner=_name(t.champion))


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
        if request.query_params.get("mine"):
            qs = qs.filter(Q(entries__user=request.user) | Q(owner=request.user)).distinct()
        return Response([_brief(t) for t in qs[:60]])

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
        active = Tournament.objects.filter(owner=request.user, status__in=[Tournament.Status.OPEN, Tournament.Status.RUNNING]).count()
        if active >= MAX_ACTIVE_PER_OWNER:
            raise ValidationError({"detail": f"You can run at most {MAX_ACTIVE_PER_OWNER} tournaments at a time.", "code": "limit"})
        t = Tournament.objects.create(owner=request.user, name=name, max_players=size, format=fmt,
                                      description=str(request.data.get("description") or "").strip()[:500])
        Entry.objects.create(tournament=t, user=request.user)  # the organiser plays too; they can leave before the start
        return Response(_detail(t, request.user), status=status.HTTP_201_CREATED)


class TournamentView(APIView):
    def get(self, request, pk):
        return Response(_detail(get_object_or_404(Tournament.objects.select_related("owner", "champion"), pk=pk), request.user))


class JoinView(APIView):
    def post(self, request, pk):
        with transaction.atomic():
            t = get_object_or_404(Tournament.objects.select_for_update(), pk=pk)
            if t.status != Tournament.Status.OPEN:
                raise ValidationError({"detail": "Registration is closed."})
            if t.entries.filter(user=request.user).exists():
                raise ValidationError({"detail": "Already joined."})
            if t.entries.count() >= t.max_players:
                raise ValidationError({"detail": "The tournament is full."})
            Entry.objects.create(tournament=t, user=request.user)
        return Response(_detail(t, request.user), status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        t = get_object_or_404(Tournament, pk=pk)
        if t.status != Tournament.Status.OPEN:
            raise ValidationError({"detail": "You cannot leave after the start."})
        t.entries.filter(user=request.user).delete()
        return Response(_detail(t, request.user))


def _owner_tournament(request, pk, lock=False):
    qs = Tournament.objects.select_for_update() if lock else Tournament.objects
    t = get_object_or_404(qs, pk=pk)
    if t.owner_id != request.user.pk:
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied("Only the organiser can do this.")
    return t


class StartView(APIView):
    def post(self, request, pk):
        with transaction.atomic():
            t = _owner_tournament(request, pk, lock=True)
            if t.status != Tournament.Status.OPEN:
                raise ValidationError({"detail": "Already started or closed."})
            entries = list(t.entries.select_related("user"))
            need = MIN_GROUP_PLAYERS if t.format == Tournament.Format.GROUPS else MIN_PLAYERS
            if len(entries) < need:
                raise ValidationError({"detail": f"At least {need} players are needed.", "code": "too_few"})
            if t.format == Tournament.Format.GROUPS:
                _draw_groups(t, entries)
            else:
                _draw_elimination(t, entries, double=t.format == Tournament.Format.DOUBLE)
            t.status, t.started_at = Tournament.Status.RUNNING, timezone.now()
            t.save(update_fields=["status", "started_at"])
            for e in entries:
                notify(e.user, "tournament_start", url=f"/tournaments/{t.id}", dedupe_key=f"tournament-start-{t.id}", name=t.name)
        return Response(_detail(t, request.user))


class ResultView(APIView):
    def delete(self, request, pk, fixture_id):
        with transaction.atomic():
            t = _owner_tournament(request, pk, lock=True)
            if t.status not in (Tournament.Status.RUNNING, Tournament.Status.FINISHED):
                raise ValidationError({"detail": "The tournament is not running."})
            f = get_object_or_404(Fixture, pk=fixture_id, tournament=t)
            if f.bye or not f.winner_id:
                raise ValidationError({"detail": "This match has no result to take back."})
            _undo(t, f)
        return Response(_detail(Tournament.objects.get(pk=pk), request.user))

    def post(self, request, pk, fixture_id):
        with transaction.atomic():
            t = _owner_tournament(request, pk, lock=True)
            if t.status != Tournament.Status.RUNNING:
                raise ValidationError({"detail": "The tournament is not running."})
            f = get_object_or_404(Fixture.objects.select_for_update(), pk=fixture_id, tournament=t)
            if f.winner_id or not (f.player_a_id and f.player_b_id):
                raise ValidationError({"detail": "This match cannot take a result (already decided or waiting for players)."})
            try:
                winner = int(request.data.get("winner"))
            except (TypeError, ValueError):
                raise ValidationError({"winner": "Pick a winner."})
            if winner not in (f.player_a_id, f.player_b_id):
                raise ValidationError({"winner": "The winner must be one of the two players."})
            f.winner_id = winner
            f.save(update_fields=["winner"])
            _advance(f)
        return Response(_detail(Tournament.objects.get(pk=pk), request.user))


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
    kept = [(_place_of(f), f.player_a_id, f.player_b_id, f.winner_id) for f in fixtures
            if f.winner_id and not f.bye and f.pk != target.pk]
    t.status, t.champion = Tournament.Status.RUNNING, None
    t.save(update_fields=["status", "champion"])
    if t.format == Tournament.Format.GROUPS:
        t.fixtures.filter(stage="playoff").delete()
        t.fixtures.update(winner=None)
    else:
        t.fixtures.all().delete()
        seeded = [e.user_id for e in sorted(entries, key=lambda e: e.seed or 999)]
        _build_elimination(t, pairs_by_seed(seeded), double=t.format == Tournament.Format.DOUBLE)
    while kept:
        waiting = []
        for place, a, b, winner in kept:
            stage, group, rnd, slot = place
            f = t.fixtures.filter(stage=stage, group=group, round=rnd, slot=slot, winner__isnull=True).first()
            if f and (f.player_a_id, f.player_b_id) == (a, b):
                f.winner_id = winner
                f.save(update_fields=["winner"])
                _advance(f)
            else:
                waiting.append((place, a, b, winner))
        if len(waiting) == len(kept):
            raise ValidationError({"detail": "Later matches were played on this result. Take those back first.", "code": "depends"})
        kept = waiting


class CancelView(APIView):
    def post(self, request, pk):
        t = _owner_tournament(request, pk)
        if t.status in (Tournament.Status.FINISHED, Tournament.Status.CANCELLED):
            raise ValidationError({"detail": "Already closed."})
        t.status = Tournament.Status.CANCELLED
        t.save(update_fields=["status"])
        return Response(_detail(t, request.user))
