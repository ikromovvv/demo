"""Scheduled FACEIT imports for explicitly enrolled accounts."""
import logging

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import APIException

from accounts.models import User
from .faceit_history import (
    _auto_import_enabled, _import_status, _state_key, history, newest_played, request_faceit_import,
)

logger = logging.getLogger(__name__)


@shared_task(name="matches.provider_sync.import_latest_faceit", ignore_result=True)
def import_latest_faceit(user_id):
    if user_id not in settings.FACEIT_BACKGROUND_USER_IDS or not _auto_import_enabled():
        return "disabled"
    user = User.objects.filter(pk=user_id, is_active=True).exclude(faceit_id__isnull=True).exclude(faceit_id="").first()
    if not user:
        return "unlinked"
    if not cache.add(f"faceit-background:{user_id}", True, timeout=300):
        return "recently_checked"
    try:
        latest = newest_played(history(user.faceit_id))
        if not latest:
            return "no_match"
        match_id = latest["faceit_match_id"]
        result = request_faceit_import(user, match_id, automatic=True, run_inline=True)
        if result.status_code == 202:
            return _import_status(cache.get(_state_key(user.pk, match_id))) or "done"
        return str(result.status_code)
    except APIException as error:
        return str(error.status_code)
    except (OSError, ValueError, TypeError, KeyError):
        # Provider exceptions may carry signed URLs or request data.
        logger.warning("Could not check scheduled FACEIT history")
        return "unavailable"


@shared_task(name="matches.provider_sync.schedule_faceit", ignore_result=True)
def schedule_faceit():
    if not _auto_import_enabled():
        return
    for user_id in dict.fromkeys(settings.FACEIT_BACKGROUND_USER_IDS):
        import_latest_faceit.delay(user_id)
