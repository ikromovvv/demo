"""Observability foundation (spec §11.1): request IDs, structured logs, access log, health/readiness.

- Every request gets an X-Request-ID (a safe incoming one is reused, so a proxy or the web app
  can correlate). It is on the response, in every log line, and in Celery task logs.
- LOG_FORMAT=json (default when DEBUG is off) prints one JSON object per line for log shippers.
- /api/v1/health = liveness (process is up). /api/v1/ready = readiness (DB + cache reachable);
  returns 503 so a load balancer stops routing to a broken instance.
- Optional Sentry: set SENTRY_DSN and install sentry-sdk. Nothing is sent without it.
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
import time
import uuid

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
access_log = logging.getLogger("demolens.access")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    _STD = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime", "request_id"}

    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        out.update({k: v for k, v in vars(record).items() if k not in self._STD and not k.startswith("_")})
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, default=str, ensure_ascii=False)


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        rid = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        request.request_id = rid
        start = time.perf_counter()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = rid
            user = getattr(request, "user", None)
            # Paths only, never query strings: they can carry one-time codes (OAuth callbacks).
            access_log.info(
                "%s %s %s", request.method, request.path, response.status_code,
                extra={
                    "method": request.method, "path": request.path, "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                    "user_id": user.pk if user is not None and user.is_authenticated else None,
                },
            )
            return response
        finally:
            request_id_var.reset(token)


def health(_request):
    return JsonResponse({"status": "ok", "service": "core-api"})


def ready(_request):
    from demolens_parser import PARSER_VERSION

    checks: dict[str, str] = {}
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {type(exc).__name__}"
    try:
        cache.set("ready-probe", 1, 5)
        checks["cache"] = "ok" if cache.get("ready-probe") == 1 else "error: read-back failed"
    except Exception as exc:  # noqa: BLE001
        checks["cache"] = f"error: {type(exc).__name__}"
    ok = all(v == "ok" for v in checks.values())
    return JsonResponse({"status": "ok" if ok else "degraded", "checks": checks, "parser_version": PARSER_VERSION,
                         "database_vendor": connection.vendor}, status=200 if ok else 503)


def metrics(request):
    """Prometheus text exposition (spec §11.1): queue backlog, stuck jobs, failure counts, agent heartbeat.
    Closed unless METRICS_TOKEN is set; scrape with `Authorization: Bearer <token>`."""
    import hmac

    from django.conf import settings
    from django.db.models import Count, Min, Q, Sum
    from django.http import HttpResponse
    from django.utils import timezone

    expected = getattr(settings, "METRICS_TOKEN", "")
    given = request.headers.get("Authorization", "")
    if not expected or not given.startswith("Bearer ") or not hmac.compare_digest(given[7:], expected):
        return JsonResponse({"detail": "Forbidden"}, status=403)

    from matches.clips import CLAIM_TIMEOUT, RENDER_OPERATOR_LAST_SEEN_KEY
    from matches.models import Clip, Demo
    from matches.render_capacity import configuration, operator_jobs
    from matches.tasks import parse_recovery_due

    now = timezone.now()
    lines: list[str] = []

    def gauge(name: str, help_: str, samples: list[tuple[dict, float]]):
        lines.append(f"# HELP {name} {help_}")
        lines.append(f"# TYPE {name} gauge")
        for labels, value in samples:
            lab = ",".join(f'{k}="{v}"' for k, v in labels.items())
            lines.append(f"{name}{{{lab}}} {value}" if lab else f"{name} {value}")

    demos = dict(Demo.objects.values_list("status").annotate(n=Count("id")))
    gauge("demolens_demos", "Demos by processing status", [({"status": s}, demos.get(s, 0)) for s in Demo.Status.values])
    parsing = Q(status=Demo.Status.PARSING)
    recovery = Demo.objects.filter(parse_recovery_due(now)).aggregate(
        due=Count("id"),
        expired_leases=Count("id", filter=parsing & Q(parse_lease_until__lte=now)),
        overdue_retries=Count("id", filter=parsing & Q(parse_retry_at__lte=now)),
    )
    gauge("demolens_parse_recovery_due", "Parse jobs eligible for recovery dispatch, before the batch limit",
          [({}, recovery["due"])])
    gauge("demolens_parse_expired_leases", "Recovery-eligible parse jobs with an expired lease",
          [({}, recovery["expired_leases"])])
    gauge("demolens_parse_overdue_retries", "Recovery-eligible parse jobs with a retry due",
          [({}, recovery["overdue_retries"])])
    clips = dict(Clip.objects.values_list("status").annotate(n=Count("id")))
    gauge("demolens_clips", "Clips by status", [({"status": s}, clips.get(s, 0)) for s in Clip.Status.values])
    capacity = configuration()
    queue_fields = {"oldest": Min("created_at")}
    if capacity.max_active_credits is not None:
        queue_fields["above_credit_limit"] = Count("id", filter=Q(credit_cost__gt=capacity.max_active_credits))
    queue = Clip.objects.filter(status=Clip.Status.QUEUED).aggregate(**queue_fields)
    oldest = queue["oldest"]
    gauge("demolens_render_queue_oldest_seconds", "Age of the oldest queued clip (queue stall signal)",
          [({}, round((now - oldest).total_seconds()) if oldest else 0)])
    stuck = Clip.objects.filter(status=Clip.Status.RENDERING, claimed_at__lt=now - CLAIM_TIMEOUT).count()
    gauge("demolens_render_stuck_jobs", "Rendering clips past the claim timeout", [({}, stuck)])
    seen = cache.get("render-agent-last-seen")
    gauge("demolens_render_agent_last_seen_seconds", "Seconds since a render agent last polled (-1 = never)",
          [({}, round(time.time() - seen) if seen else -1)])
    operator_seen = cache.get(RENDER_OPERATOR_LAST_SEEN_KEY)
    gauge("demolens_render_operator_last_seen_seconds",
          "Seconds since an operator render agent last polled or renewed a job (-1 = no recorded heartbeat)",
          [({}, max(0, round(time.time() - operator_seen)) if operator_seen is not None else -1)])
    active = operator_jobs(Clip.objects.all()).aggregate(jobs=Count("id"), credits=Sum("credit_cost", default=0))
    gauge("demolens_render_operator_active_jobs", "Rendering operator jobs including legacy claims", [({}, active["jobs"])])
    gauge("demolens_render_operator_active_credits", "Credits associated with active operator jobs", [({}, active["credits"])])
    gauge("demolens_render_operator_capacity_enabled", "Whether operator capacity controls are configured",
          [({}, int(capacity.state != "unlimited"))])
    gauge("demolens_render_operator_capacity_valid", "Whether the operator capacity configuration is valid",
          [({}, int(capacity.state != "invalid"))])
    gauge("demolens_render_operator_max_active_jobs", "Configured active operator job limit (-1 = unavailable)",
          [({}, capacity.max_active if capacity.max_active is not None else -1)])
    gauge("demolens_render_operator_max_active_credits", "Configured active operator credit limit (-1 = unavailable)",
          [({}, capacity.max_active_credits if capacity.max_active_credits is not None else -1)])
    gauge("demolens_render_operator_queued_above_credit_limit",
          "Queued clips above the total operator credit limit (-1 = unavailable)",
          [({}, queue.get("above_credit_limit", -1))])
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; version=0.0.4")


def init_sentry(dsn: str, environment: str) -> None:
    if not dsn:
        return
    try:
        import sentry_sdk
    except ImportError:
        logging.getLogger(__name__).warning("SENTRY_DSN is set but sentry-sdk is not installed")
        return
    # send_default_pii=False: no IPs, cookies or user emails leave the server.
    sentry_sdk.init(dsn=dsn, environment=environment, send_default_pii=False, traces_sample_rate=0.0)
