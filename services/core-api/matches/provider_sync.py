"""Scheduled FACEIT imports for explicitly enrolled accounts."""
import hashlib
import logging
from time import time
from urllib.error import HTTPError

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import APIException

from accounts.models import User
from .faceit_history import (
    _auto_import_enabled, _import_status, _state_key, history, newest_played, request_faceit_import,
)
from .models import DemoUpload

logger = logging.getLogger(__name__)
RETRY_DELAYS = (600, 1800, 7200)
RETRY_TTL = 30 * 86400


def _retry_key(user, match_id):
    profile = hashlib.sha256(user.faceit_id.encode()).hexdigest()
    credential = hashlib.sha256(settings.FACEIT_DOWNLOADS_TOKEN.encode()).hexdigest()
    return f"faceit-background:v2:{user.pk}:{profile}:{credential}:{match_id}"


def _defer(key, attempts, reason, *, terminal=False, min_delay=0):
    if terminal or attempts >= len(RETRY_DELAYS):
        cache.set(key, (attempts, None), timeout=RETRY_TTL)
    else:
        delay = max(RETRY_DELAYS[attempts], min_delay)
        cache.set(key, (attempts + 1, time() + delay), timeout=RETRY_TTL)
    return reason


def _store_error(key, attempts, status, code):
    if code in ("newer_match", "auto_import_unavailable"):
        return code
    if status == 429 or code == "downloads_scope":
        return _defer(key, attempts, code or "429", min_delay=3600)
    return _defer(key, attempts, str(status))


def _attempt(user, match_id):
    key = _retry_key(user, match_id)
    attempts, retry_at = cache.get(key, (0, 0))
    if retry_at is None or retry_at > time():
        return "terminal" if retry_at is None else "backoff"
    import_key = _state_key(user.pk, match_id)
    existing = _import_status(cache.get(import_key))
    if existing == "importing":
        return existing
    if existing == "storage_quota":
        return _defer(key, attempts, existing, terminal=True)
    try:
        result = request_faceit_import(user, match_id, automatic=True, run_inline=True)
    except APIException as error:
        code = error.detail.get("code") if isinstance(error.detail, dict) else None
        return _store_error(key, attempts, error.status_code, code)
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Could not complete scheduled FACEIT import")
        return _defer(key, attempts, "unavailable")
    if result.status_code == 200 and result.data.get("state") == "done":
        cache.delete(key)
        return "done"
    if result.status_code != 202:
        return _store_error(key, attempts, result.status_code, result.data.get("code"))

    outcome = _import_status(cache.get(import_key))
    if outcome == "importing":
        return outcome
    if outcome in ("storage_quota", "faceit_link_changed"):
        return _defer(key, attempts, outcome, terminal=True)
    if not outcome and DemoUpload.objects.filter(user=user, demo__original_name=f"{match_id}.dem").exists():
        cache.delete(key)
        return "done"
    return _defer(key, attempts, "failed")


@shared_task(name="matches.provider_sync.import_latest_faceit", ignore_result=True)
def import_latest_faceit(user_id):
    if user_id not in settings.FACEIT_BACKGROUND_USER_IDS or not _auto_import_enabled():
        return "disabled"
    user = User.objects.filter(pk=user_id, is_active=True).exclude(faceit_id__isnull=True).exclude(faceit_id="").first()
    if not user:
        return "unlinked"
    check_key = f"faceit-background:{user_id}"
    if not cache.add(check_key, True, timeout=300):
        return "recently_checked"
    try:
        latest = newest_played(history(user.faceit_id))
    except HTTPError as error:
        cache.set(check_key, True, timeout=3600 if error.code == 429 else RETRY_DELAYS[0])
        return "history_rate_limited" if error.code == 429 else "unavailable"
    except (OSError, ValueError, TypeError, KeyError):
        # Provider exceptions may carry signed URLs or request data.
        logger.warning("Could not check scheduled FACEIT history")
        cache.set(check_key, True, timeout=RETRY_DELAYS[0])
        return "unavailable"
    return _attempt(user, latest["faceit_match_id"]) if latest else "no_match"


@shared_task(name="matches.provider_sync.schedule_faceit", ignore_result=True)
def schedule_faceit():
    if not _auto_import_enabled():
        return
    for user_id in dict.fromkeys(settings.FACEIT_BACKGROUND_USER_IDS):
        import_latest_faceit.delay(user_id)
