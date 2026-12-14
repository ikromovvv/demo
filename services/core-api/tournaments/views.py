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

from .bracket import first_round, size_for
from .models import Entry, Fixture, Tournament

MIN_PLAYERS, MAX_PLAYERS = 4, 64
MAX_ACTIVE_PER_OWNER = 3


def _name(u) -> str:
    return (u.faceit_nickname or u.username) if u else ""


def _brief(t: Tournament, n: int | None = None) -> dict:
    return {"id": t.id, "name": t.name, "status": t.status, "max_players": t.max_players, "owner": _name(t.owner),
            "players": n if n is not None else t.entries.count(), "champion": _name(t.champion) if t.champion_id else None,
            "created_at": t.created_at}


def _detail(t: Tournament, me) -> dict:
    entries = list(t.entries.select_related("user"))
    rounds: dict[int, list] = {}
    for f in t.fixtures.select_related("player_a", "player_b", "winner"):
        rounds.setdefault(f.round, []).append({
            "id": f.id, "slot": f.slot, "bye": f.bye,
            "a": {"id": f.player_a_id, "name": _name(f.player_a)} if f.player_a_id else None,
            "b": {"id": f.player_b_id, "name": _name(f.player_b)} if f.player_b_id else None,
            "winner": f.winner_id})
    return {**_brief(t, len(entries)), "description": t.description, "is_owner": t.owner_id == me.pk,
            "joined": any(e.user_id == me.pk for e in entries),
            "entries": [{"id": e.user_id, "name": _name(e.user), "seed": e.seed} for e in sorted(entries, key=lambda e: (e.seed or 999, e.id))],
            "rounds": [{"round": r, "fixtures": fx} for r, fx in sorted(rounds.items())]}


def _advance(fixture: Fixture) -> None:
    """Record the winner of `fixture` in the next round's slot, or finish the tournament after the final."""
    t = fixture.tournament
    final = t.fixtures.order_by("-round").values_list("round", flat=True).first()
    if fixture.round == final:
        t.status, t.champion_id = Tournament.Status.FINISHED, fixture.winner_id
        t.save(update_fields=["status", "champion"])
        for e in t.entries.select_related("user"):
            notify(e.user, "tournament_end", url=f"/tournaments/{t.id}", dedupe_key=f"tournament-end-{t.id}", name=t.name, winner=_name(t.champion))
        return
    nxt = Fixture.objects.select_for_update().get(tournament=t, round=fixture.round + 1, slot=fixture.slot // 2)
    setattr(nxt, "player_a_id" if fixture.slot % 2 == 0 else "player_b_id", fixture.winner_id)
    nxt.save(update_fields=["player_a", "player_b"])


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
        active = Tournament.objects.filter(owner=request.user, status__in=[Tournament.Status.OPEN, Tournament.Status.RUNNING]).count()
        if active >= MAX_ACTIVE_PER_OWNER:
            raise ValidationError({"detail": f"You can run at most {MAX_ACTIVE_PER_OWNER} tournaments at a time.", "code": "limit"})
        t = Tournament.objects.create(owner=request.user, name=name, max_players=size,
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
            if len(entries) < MIN_PLAYERS:
                raise ValidationError({"detail": f"At least {MIN_PLAYERS} players are needed.", "code": "too_few"})
            order = first_round([e.user_id for e in entries], random.Random())
            seed_of = {}
            for sa, sb, pa, pb in order:
                for s, p in ((sa, pa), (sb, pb)):
                    if p:
                        seed_of[p] = s
            for e in entries:
                e.seed = seed_of[e.user_id]
                e.save(update_fields=["seed"])
            size = size_for(len(entries))
            rounds = size.bit_length() - 1
            for r in range(1, rounds + 1):
                for slot in range(size >> r):
                    Fixture.objects.create(tournament=t, round=r, slot=slot)
            for slot, (_, _, pa, pb) in enumerate(order):
                f = Fixture.objects.get(tournament=t, round=1, slot=slot)
                f.player_a_id, f.player_b_id = pa, pb
                if pa is None or pb is None:  # a bye: the present player moves on without playing
                    f.bye, f.winner_id = True, pa or pb
                f.save()
                if f.bye:
                    _advance(f)
            t.status, t.started_at = Tournament.Status.RUNNING, timezone.now()
            t.save(update_fields=["status", "started_at"])
            for e in entries:
                notify(e.user, "tournament_start", url=f"/tournaments/{t.id}", dedupe_key=f"tournament-start-{t.id}", name=t.name)
        return Response(_detail(t, request.user))


class ResultView(APIView):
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


class CancelView(APIView):
    def post(self, request, pk):
        t = _owner_tournament(request, pk)
        if t.status in (Tournament.Status.FINISHED, Tournament.Status.CANCELLED):
            raise ValidationError({"detail": "Already closed."})
        t.status = Tournament.Status.CANCELLED
        t.save(update_fields=["status"])
        return Response(_detail(t, request.user))
