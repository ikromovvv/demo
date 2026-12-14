"""Parsing job. Idempotent: re-running on an analyzed demo is a no-op; a failed demo can be retried."""
from __future__ import annotations

import logging
import time

from celery import shared_task
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .models import Demo, Highlight, Match, MatchPositions, PlayerMatchStat, Round

log = logging.getLogger(__name__)

STAT_FIELDS = [
    "rounds", "kills", "deaths", "assists", "team_kills", "headshot_kills", "damage", "utility_damage",
    "opening_kills", "opening_deaths", "clutch_attempts", "clutch_wins", "multi_kills", "kd", "adr",
    "hs_pct", "kast_pct", "entry_success_pct", "rating", "rating_formula",
]


def run_parser(path: str) -> dict:
    from demolens_parser.pipeline import run

    return run(path)


@shared_task(name="matches.tasks.process_demo", bind=True, max_retries=2)
def process_demo(self, demo_id: int) -> str:
    with transaction.atomic():
        demo = Demo.objects.select_for_update().get(pk=demo_id)
        if demo.status in (Demo.Status.ANALYZED, Demo.Status.READY, Demo.Status.PARSING):
            return demo.status
        demo.status = Demo.Status.PARSING
        demo.attempts += 1
        demo.error = ""
        demo.save(update_fields=["status", "attempts", "error"])

    started = time.perf_counter()
    try:
        if not demo.file:
            raise FileNotFoundError("the raw demo was removed after its retention period; upload it again")
        result = run_parser(demo.file.path)
        if result["provenance"]["sha256"] != demo.sha256:
            raise ValueError("file hash changed after upload")
        save_result(demo, result)
        from .faceit_history import crosscheck_demo  # imported here: that module imports this one
        crosscheck_demo(demo)  # best effort, never fails the parse
        from . import integrity

        try:
            integrity.refresh(Match.objects.get(demo=demo))
        except Exception:  # noqa: BLE001
            log.exception("integrity check failed for demo %s", demo.pk)
        _notify_analysis(demo)
    except Exception as exc:  # recorded for the user + admin; never silently dropped
        log.exception("demo %s failed to parse", demo_id,
                      extra={"event": "demo_failed", "demo_id": demo_id, "attempt": demo.attempts,
                             "duration_ms": round((time.perf_counter() - started) * 1000)})
        Demo.objects.filter(pk=demo_id).update(status=Demo.Status.FAILED, error=f"{type(exc).__name__}: {exc}"[:2000])
        return Demo.Status.FAILED
    log.info("demo %s analyzed", demo_id,
             extra={"event": "demo_analyzed", "demo_id": demo_id, "attempt": demo.attempts,
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                    "rounds": result["match"]["rounds_played"], "map": result["match"]["map"],
                    "parser_version": result["provenance"].get("parser_version")})
    return Demo.Status.ANALYZED


def _notify_analysis(demo: Demo) -> None:
    """Tell every linked user their match is analysed, and flag an ACE / clutch of theirs. Never fails the parse."""
    from accounts.notifications import notify
    from accounts.webhooks import emit

    try:
        match = demo.match
        for up in demo.uploads.select_related("user"):
            u = up.user
            url = f"/matches/{match.id}"
            notify(u, "analysis_done", url=url, dedupe_key=f"analysis_done:{match.id}", map=match.map_name)
            emit(u, "match.analyzed", f"match.analyzed:{match.id}", {"match_id": match.id, "map": match.map_name, "rounds": match.rounds_played})
            if u.steam_id:
                for h in match.highlights.filter(steamid=u.steam_id, type__in=["ace", "clutch"]):
                    notify(u, "highlight", url=url, dedupe_key=f"highlight:{match.id}:{h.type}:{h.round_number}",
                           map=match.map_name, type=h.type, round=h.round_number, label=h.label)
                    emit(u, "highlight.found", f"highlight.found:{match.id}:{h.type}:{h.round_number}",
                         {"match_id": match.id, "map": match.map_name, "type": h.type, "round": h.round_number})
    except Exception:  # noqa: BLE001
        log.exception("notification failed for demo %s", demo.pk)


@transaction.atomic
def save_result(demo: Demo, result: dict) -> Match:
    m = result["match"]
    # Reprocess keeps the same Match row (and id, so shared links survive); derived rows are rebuilt.
    existing = Match.objects.filter(demo=demo).first()
    if existing:
        existing.rounds.all().delete()
        existing.players.all().delete()
        existing.highlights.all().delete()
    match, _ = Match.objects.update_or_create(demo=demo, defaults=dict(
        map_name=m["map"],
        tickrate=m["tickrate"],
        rounds_played=m["rounds_played"],
        side_round_wins=m["side_round_wins"],
        teams=m.get("teams", []),
        duration_seconds=m.get("duration_seconds"),
        server_name=m.get("server_name") or "",
        rating_formula=result["rating_formula"],
        warnings=result.get("warnings", []),
        kills=result.get("kills", []),
        provenance=result.get("provenance", {}),
    ))
    Round.objects.bulk_create(
        Round(match=match, number=r["number"], winner=r["winner"] or "", reason=r["reason"] or "",
              start_tick=r["start_tick"], end_tick=r["end_tick"], t_players=r["t_players"], ct_players=r["ct_players"])
        for r in result["rounds"]
    )
    users = {u.steam_id: u for u in get_user_model().objects.filter(steam_id__in=[p["steamid"] for p in result["players"]])}
    PlayerMatchStat.objects.bulk_create(
        PlayerMatchStat(match=match, steamid=p["steamid"], name=p["name"][:64], user=users.get(p["steamid"]),
                        **{f: p[f] for f in STAT_FIELDS})
        for p in result["players"]
    )
    if result.get("positions"):
        MatchPositions.objects.update_or_create(match=match, defaults={"data": result["positions"]})
    else:
        MatchPositions.objects.filter(match=match).delete()  # a re-parse without positions must not leave stale ones
    Highlight.objects.bulk_create(
        Highlight(match=match, type=h["type"], round_number=h["round"], steamid=h["player"], label=h["label"],
                  start_tick=h["start_tick"], end_tick=h["end_tick"], evidence_ticks=h["evidence_ticks"],
                  detector=h["detector"])
        for h in result["highlights"]
    )
    demo.status = Demo.Status.ANALYZED
    demo.parser_version = result["provenance"].get("parser_version", "")
    demo.processed_at = timezone.now()
    demo.save(update_fields=["status", "parser_version", "processed_at"])
    return match


@shared_task(name="matches.tasks.expire_pro")
def expire_pro() -> int:
    from billing.service import expire_due

    return expire_due()


@shared_task(name="matches.tasks.send_weekly_digests")
def send_weekly_digests() -> int:
    from accounts.digest import send_due

    return send_due()


@shared_task(name="matches.tasks.enforce_retention")
def enforce_retention() -> dict:
    """Daily raw-demo retention (scheduled by Celery beat). Does nothing unless DEMO_RETENTION_DAYS > 0."""
    from .retention import run

    return run(apply=True)
