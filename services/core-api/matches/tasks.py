"""Leased demo processing and periodic maintenance tasks."""
from __future__ import annotations

import errno
import logging
import time
from datetime import timedelta

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import InterfaceError, OperationalError, transaction
from django.db.models import Q
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerOperationalError

from config.live_events import clip_changed, demo_changed

from .models import Demo, Highlight, Match, MatchPositions, PlayerMatchStat, Round

log = logging.getLogger(__name__)

PARSE_RETRY_DELAYS = (30, 120)
MAX_PARSE_ATTEMPTS = 1 + len(PARSE_RETRY_DELAYS)
RECOVERY_BATCH_SIZE = 100
INITIAL_DISPATCH_GRACE = timedelta(minutes=1)
TRANSIENT_ERRNOS = {errno.EAGAIN, errno.EBUSY, errno.EINTR, errno.EIO, errno.ESTALE}

STAT_FIELDS = [
    "rounds", "kills", "deaths", "assists", "team_kills", "headshot_kills", "damage", "utility_damage",
    "opening_kills", "opening_deaths", "clutch_attempts", "clutch_wins", "multi_kills", "kd", "adr",
    "hs_pct", "kast_pct", "entry_success_pct", "rating", "rating_formula",
]


def run_parser(path: str) -> dict:
    from demolens_parser.pipeline import run

    return run(path)


def _is_transient(exc: Exception) -> bool:
    return isinstance(exc, (TimeoutError, ConnectionError, OperationalError, InterfaceError, SoftTimeLimitExceeded)) or (
        isinstance(exc, OSError) and exc.errno in TRANSIENT_ERRNOS
    )


def _owns_parse(demo: Demo, attempt: int) -> bool:
    return (demo.status == Demo.Status.PARSING and demo.attempts == attempt
            and demo.parse_lease_until is not None and demo.parse_lease_until > timezone.now())


@transaction.atomic
def _claim_parse(demo_id: int, expected_attempt: int | None) -> tuple[Demo | None, str]:
    demo = Demo.objects.select_for_update().filter(pk=demo_id).first()
    if demo is None:
        return None, "missing"
    if expected_attempt is not None and demo.attempts != expected_attempt:
        return None, demo.status

    now = timezone.now()
    if demo.status == Demo.Status.DOWNLOADED:
        demo.parse_attempts = 0
    elif demo.status == Demo.Status.PARSING:
        if ((demo.parse_lease_until is not None and demo.parse_lease_until > now)
                or (demo.parse_retry_at is not None and demo.parse_retry_at > now)):
            return None, demo.status
        if demo.parse_attempts >= MAX_PARSE_ATTEMPTS:
            demo.status = Demo.Status.FAILED
            demo.error = f"Parse lease expired after {demo.parse_attempts} attempts."
            demo.parse_lease_until = demo.parse_retry_at = None
            demo.save(update_fields=["status", "error", "parse_lease_until", "parse_retry_at"])
            demo_changed(demo.pk)
            log.warning("demo %s exhausted its parse attempts after worker loss", demo_id)
            return None, demo.status
    else:
        return None, demo.status

    demo.status = Demo.Status.PARSING
    demo.attempts += 1
    demo.parse_attempts += 1
    demo.error = ""
    # The hard task limit ends execution before another worker may reclaim this lease.
    demo.parse_lease_until = now + timedelta(seconds=settings.CELERY_TASK_TIME_LIMIT + 60)
    demo.parse_retry_at = None
    demo.save(update_fields=["status", "attempts", "parse_attempts", "error", "parse_lease_until", "parse_retry_at"])
    demo_changed(demo.pk)
    return demo, demo.status


@transaction.atomic
def _fail_parse(demo_id: int, attempt: int, exc: Exception, duration_ms: int) -> str:
    demo = Demo.objects.select_for_update().filter(pk=demo_id).first()
    if demo is None or not _owns_parse(demo, attempt):
        return demo.status if demo else "missing"

    demo.parse_lease_until = None
    demo.error = f"{type(exc).__name__}: {exc}"[:2000]
    if _is_transient(exc) and demo.parse_attempts < MAX_PARSE_ATTEMPTS:
        delay = PARSE_RETRY_DELAYS[demo.parse_attempts - 1]
        demo.parse_retry_at = timezone.now() + timedelta(seconds=delay)
        event = "demo_retry_scheduled"
    else:
        demo.status = Demo.Status.FAILED
        event = "demo_failed"
    demo.save(update_fields=["status", "error", "parse_lease_until", "parse_retry_at"])
    demo_changed(demo.pk)
    log.exception("demo %s parse attempt failed", demo_id,
                  extra={"event": event, "demo_id": demo_id, "attempt": attempt, "duration_ms": duration_ms})
    return demo.status


@shared_task(name="matches.tasks.process_demo")
def process_demo(demo_id: int, expected_attempt: int | None = None) -> str:
    demo, status = _claim_parse(demo_id, expected_attempt)
    if demo is None:
        return status

    started = time.perf_counter()
    attempt = demo.attempts
    try:
        if not demo.file:
            raise FileNotFoundError("the raw demo was removed after its retention period; upload it again")
        from .storage import parser_path
        with parser_path(demo) as path:
            result = run_parser(path)
        if result["provenance"]["sha256"] != demo.sha256:
            raise ValueError("file hash changed after upload")
        with transaction.atomic():
            demo = Demo.objects.select_for_update().filter(pk=demo_id).first()
            if demo is None or not _owns_parse(demo, attempt):
                return demo.status if demo else "missing"
            match = save_result(demo, result)
            demo.parse_lease_until = None
            demo.parse_notification_pending = True
            demo.save(update_fields=["parse_lease_until", "parse_notification_pending"])
    except Exception as exc:
        return _fail_parse(demo_id, attempt, exc, round((time.perf_counter() - started) * 1000))

    from . import integrity
    from .faceit_history import crosscheck_demo  # imported here: that module imports this one

    try:
        crosscheck_demo(demo)
        match.refresh_from_db()
        integrity.refresh(match)
    except Exception:
        log.exception("post-parse verification failed for demo %s", demo_id)
    notify_demo_analysis(demo_id, attempt)
    log.info("demo %s analyzed", demo_id,
             extra={"event": "demo_analyzed", "demo_id": demo_id, "attempt": attempt,
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                    "rounds": result["match"]["rounds_played"], "map": result["match"]["map"],
                    "parser_version": result["provenance"].get("parser_version")})
    return Demo.Status.ANALYZED


@shared_task(name="matches.tasks.recover_parses")
def recover_parses() -> int:
    """Redis delivery and the recovery tick may both dispatch a job; the database grants one claim."""
    now = timezone.now()
    expired = (
        Q(status=Demo.Status.PARSING)
        & (Q(parse_lease_until__isnull=True) | Q(parse_lease_until__lte=now))
        & (Q(parse_retry_at__isnull=True) | Q(parse_retry_at__lte=now))
    )
    unsent = Q(status=Demo.Status.DOWNLOADED, created_at__lte=now - INITIAL_DISPATCH_GRACE)
    due = Demo.objects.filter(expired | unsent).order_by("id").values_list("id", "attempts")[:RECOVERY_BATCH_SIZE]
    pending = Demo.objects.filter(parse_notification_pending=True, status=Demo.Status.ANALYZED).order_by(
        "id"
    ).values_list("id", "attempts")[:RECOVERY_BATCH_SIZE]
    dispatched = 0
    for demo_id, attempt in due:
        process_demo.apply_async(args=(demo_id, attempt), expires=60)
        dispatched += 1
    for demo_id, attempt in pending:
        notify_demo_analysis.apply_async(args=(demo_id, attempt), expires=60)
        dispatched += 1
    return dispatched


def dispatch_demo(demo_id: int) -> None:
    try:
        process_demo.delay(demo_id)
    except BrokerOperationalError:
        log.exception("could not dispatch demo %s; recovery will enqueue it", demo_id)


@shared_task(name="matches.tasks.notify_demo_analysis")
def notify_demo_analysis(demo_id: int, attempt: int) -> None:
    from accounts.notifications import notify
    from accounts.webhooks import emit

    pending = Demo.objects.filter(pk=demo_id, attempts=attempt, status=Demo.Status.ANALYZED, parse_notification_pending=True)
    demo = pending.select_related("match").first()
    if demo is None:
        return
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
        pending.update(parse_notification_pending=False)
    except Exception:
        log.exception("notification failed for demo %s", demo_id)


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
    demo_changed(demo.pk)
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


@shared_task(name="matches.tasks.expire_clip_queue")
def expire_clip_queue():
    """Refund abandoned jobs, including ones no compatible desktop agent picked up."""
    from django.db.models import F
    from .clips import CLAIM_TIMEOUT, _notify_clip
    from .models import Clip

    now = timezone.now()
    overdue = Clip.objects.filter(created_at__lt=now - timedelta(hours=24)).filter(
        Q(status=Clip.Status.QUEUED) | Q(status=Clip.Status.RENDERING, claimed_at__lt=now - CLAIM_TIMEOUT)
    )
    count = 0
    for pk, owner in list(overdue.values_list("pk", "requested_by_id")[:100]):
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().filter(pk=owner).first()
            job = overdue.select_for_update(skip_locked=True).filter(pk=pk, requested_by_id=owner).first()
            if not job:
                continue
            if user and not job.refunded and job.credit_cost:
                get_user_model().objects.filter(pk=owner).update(credits=F("credits") + job.credit_cost)
                job.refunded = True
            job.status = Clip.Status.FAILED
            job.finished_at = now
            job.error = "Render queue expired. Connect an updated desktop agent and retry."
            job.save(update_fields=["status", "finished_at", "error", "refunded"])
            clip_changed(job.requested_by_id)
            transaction.on_commit(lambda clip=job: _notify_clip(clip, "video_failed"), robust=True)
            count += 1
    return count
