"""Publish invalidation hints for committed changes. Clients still read via REST."""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from itertools import islice

from django.conf import settings
from django.db import transaction
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

logger = logging.getLogger(__name__)


def _enabled() -> bool:
    return bool(settings.REALTIME_ENABLED and settings.REDIS_URL)


@lru_cache(maxsize=1)
def _publisher(url: str):
    return Redis.from_url(
        url, socket_timeout=0.1, socket_connect_timeout=0.1,
        max_connections=16, retry=Retry(NoBackoff(), 0),
    )


def _publish(user_ids, event_type: str) -> None:
    try:
        client = _publisher(settings.REDIS_URL)
        channel = settings.REALTIME_CHANNEL
        users = iter(user_ids)
        while batch := tuple(islice(users, 128)):
            with client.pipeline(transaction=False) as pipe:
                for user_id in batch:
                    pipe.publish(channel, json.dumps({"user_id": user_id, "type": event_type}, separators=(",", ":")))
                pipe.execute()
    except (RedisError, ValueError):
        logger.warning("Could not publish real-time invalidation")


def _user_changed(user_id: int | None, event_type: str) -> None:
    if user_id is not None and _enabled():
        transaction.on_commit(lambda: _publish((user_id,), event_type), robust=True)


def notification_changed(user_id: int) -> None:
    _user_changed(user_id, "notifications")


def clip_changed(user_id: int | None) -> None:
    _user_changed(user_id, "clips")


def device_changed(user_id: int) -> None:
    _user_changed(user_id, "devices")


def demo_changed(demo_id: int) -> None:
    if _enabled():
        transaction.on_commit(lambda: _publish_demo(demo_id), robust=True)


def _publish_demo(demo_id: int) -> None:
    from matches.models import DemoUpload

    owners = DemoUpload.objects.filter(demo_id=demo_id).values_list("user_id", flat=True)
    _publish(owners.iterator(chunk_size=128), "demos")
