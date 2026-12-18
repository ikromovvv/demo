import os

from celery import Celery
from celery.signals import before_task_publish, task_postrun, task_prerun

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("demolens")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


# Carry the HTTP request id into the worker, so one id traces upload -> parse -> save in the logs.
@before_task_publish.connect
def _attach_request_id(headers=None, **_):
    from config.observability import request_id_var

    if headers is not None:
        headers.setdefault("request_id", request_id_var.get())


_tokens: dict[str, object] = {}


@task_prerun.connect
def _restore_request_id(task_id=None, task=None, **_):
    from config.observability import request_id_var

    rid = getattr(task.request, "request_id", None) if task else None
    current = request_id_var.get()  # eager mode (no Redis): already inside the HTTP request
    _tokens[task_id] = request_id_var.set(rid or (current if current != "-" else f"task-{task_id}"))


@task_postrun.connect
def _clear_request_id(task_id=None, **_):
    from config.observability import request_id_var

    token = _tokens.pop(task_id, None)
    if token is not None:
        request_id_var.reset(token)


# Periodic jobs. Needs a beat process next to the worker: `celery -A config beat`. Without Redis (eager dev mode) nothing is scheduled;
# run `manage.py enforce_retention --apply` from cron / Task Scheduler instead.
app.conf.imports = ("matches.provider_sync",)
app.conf.beat_schedule = {
    "steam-history-discovery": {"task": "matches.steam_access.discover_steam_history", "schedule": 120.0},
    "faceit-enrolled-auto-import": {"task": "matches.provider_sync.schedule_faceit", "schedule": 300.0},
    "expire-clip-queue": {"task": "matches.tasks.expire_clip_queue", "schedule": 300.0},
    "recover-parses": {"task": "matches.tasks.recover_parses", "schedule": 30.0},
    "drain-privacy-deletions": {"task": "accounts.tasks.drain_deletions", "schedule": 300.0},
    "expire-pro-hourly": {"task": "matches.tasks.expire_pro", "schedule": 3600.0},
    "weekly-digest-hourly": {"task": "matches.tasks.send_weekly_digests", "schedule": 3600.0},
    "enforce-retention-daily": {"task": "matches.tasks.enforce_retention", "schedule": 24 * 3600.0},
}
