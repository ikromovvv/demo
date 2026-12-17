"""Loopback WebSocket relay for authenticated DemoLens invalidation hints."""
import argparse
import asyncio
import logging
import os
from collections import defaultdict
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import timedelta
from http import HTTPStatus
from urllib.parse import urlsplit

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import DatabaseError, close_old_connections
from django.utils import timezone
from redis import RedisError, asyncio as redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

WS_PATH = "/api/v1/live/ws"
MAX_PER_USER = 8
SESSION_CHECK_INTERVAL = 15
CONNECTION_LIFETIME = 300
EVENTS = {
    "ready": '{"type":"ready"}',
    "demos": '{"type":"demos"}',
    "notifications": '{"type":"notifications"}',
    "clips": '{"type":"clips"}',
    "devices": '{"type":"devices"}',
}
logger = logging.getLogger(__name__)


def frontend_origin(url):
    parts = urlsplit(url)
    if (parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None
            or parts.path not in {"", "/"} or parts.query or parts.fragment):
        raise ValueError("FRONTEND_URL must be the trusted frontend origin")
    host = parts.hostname
    if ":" in host:
        host = f"[{host}]"
    default_port = 443 if parts.scheme == "https" else 80
    port = f":{parts.port}" if parts.port is not None and parts.port != default_port else ""
    return f"{parts.scheme}://{host}{port}"


@sync_to_async
def active_sessions(ids):
    from accounts.models import LoginSession
    from accounts.session_auth import IDLE_DAYS

    close_old_connections()
    try:
        return set(LoginSession.objects.filter(
            pk__in=ids, user__is_active=True,
            last_seen__gte=timezone.now() - timedelta(days=IDLE_DAYS),
        ).values_list("user_id", "pk"))
    finally:
        close_old_connections()


@dataclass(eq=False)
class Listener:
    connection: object
    session_id: int
    pending: set = field(default_factory=set)
    wake: asyncio.Event = field(default_factory=asyncio.Event)

    def notify(self, kind):
        self.pending.add(kind)
        self.wake.set()

    async def send(self):
        while True:
            await self.wake.wait()
            events, self.pending = self.pending, set()
            self.wake.clear()
            for kind in sorted(events):
                await self.connection.send(EVENTS[kind])


class Hub:
    def __init__(self, client, connection_limit, origin):
        self.client = client
        self.connection_limit = connection_limit
        self.origin = origin
        self.listeners = defaultdict(set)
        self.connections = 0
        self.online = False
        self.generation = 0

    def process_request(self, connection, request):
        if request.path != WS_PATH:
            return connection.respond(HTTPStatus.NOT_FOUND, "Unknown WebSocket route\n")
        if request.headers.get_all("Origin") != [self.origin]:
            return connection.respond(HTTPStatus.FORBIDDEN, "Origin forbidden\n")
        if not self.online or self.connections >= self.connection_limit:
            return connection.respond(HTTPStatus.SERVICE_UNAVAILABLE, "Live updates unavailable\n")
        return None

    async def handle(self, connection):
        from .realtime import TICKET_PATTERN, json_object, ticket_key

        if not self.online or self.connections >= self.connection_limit:
            await connection.close(1013)
            return
        self.connections += 1
        generation = self.generation
        user_id, listener = None, None
        try:
            frame = await asyncio.wait_for(connection.recv(), timeout=5)
            auth = json_object(frame) if isinstance(frame, str) else {}
            ticket = auth.get("ticket")
            if set(auth) != {"ticket"} or not isinstance(ticket, str) or not TICKET_PATTERN.fullmatch(ticket):
                await connection.close(1008)
                return
            identity = json_object(await self.client.getdel(ticket_key(ticket)))
            user_id, session_id = identity.get("user_id"), identity.get("session_id")
            if (type(user_id) is not int or type(session_id) is not int
                    or (user_id, session_id) not in await active_sessions([session_id])):
                await connection.close(1008)
                return
            if (not self.online or generation != self.generation
                    or len(self.listeners.get(user_id, ())) >= MAX_PER_USER):
                await connection.close(1013)
                return
            listener = Listener(connection, session_id)
            self.listeners[user_id].add(listener)
            await connection.send(EVENTS["ready"])

            sender = asyncio.create_task(listener.send())
            receiver = asyncio.create_task(connection.recv())
            try:
                done, _ = await asyncio.wait(
                    (sender, receiver), timeout=CONNECTION_LIFETIME,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for task in done:
                    task.result()
                # The first frame is the only application message accepted from the client.
                await connection.close(1008 if receiver in done else 1000)
            finally:
                for task in (sender, receiver):
                    task.cancel()
                await asyncio.gather(sender, receiver, return_exceptions=True)
        except ConnectionClosed:
            pass
        except TimeoutError:
            await connection.close(1008)
        except (RedisError, DatabaseError):
            await connection.close(1013)
        finally:
            self.connections -= 1
            if listener is not None:
                group = self.listeners[user_id]
                group.discard(listener)
                if not group:
                    del self.listeners[user_id]

    async def subscription(self):
        from .realtime import json_object

        loop = asyncio.get_running_loop()
        while True:
            try:
                async with self.client.pubsub() as pubsub:
                    await pubsub.subscribe(settings.REALTIME_CHANNEL)
                    subscribed = await pubsub.get_message(timeout=2)
                    if not subscribed or subscribed["type"] != "subscribe":
                        raise RedisError("Subscription not confirmed")
                    self.online = True
                    ping_at = loop.time() + 5
                    ping_deadline = None
                    while True:
                        message = await pubsub.get_message(timeout=1)
                        now = loop.time()
                        if message:
                            kind = message["type"]
                            if kind == "subscribe":
                                raise RedisError("Subscription reconnected")
                            if kind == "pong":
                                ping_deadline = None
                            elif kind == "message" and len(message["data"]) <= 128:
                                event = json_object(message["data"])
                                user_id, hint = event.get("user_id"), event.get("type")
                                if type(user_id) is int and hint in ("demos", "notifications", "clips", "devices"):
                                    for listener in self.listeners.get(user_id, ()):
                                        listener.notify(hint)
                        if ping_deadline is not None and now >= ping_deadline:
                            raise RedisError("Subscription stopped responding")
                        if now >= ping_at and ping_deadline is None:
                            await pubsub.ping()
                            ping_at = now + 5
                            ping_deadline = now + 3
            except (RedisError, OSError):
                self.online = False
                self.generation += 1
                logger.warning("Live updates Redis connection unavailable")
                await asyncio.gather(*(
                    listener.connection.close(1013)
                    for group in self.listeners.values() for listener in group
                ), return_exceptions=True)
                await asyncio.sleep(2)

    async def validate_sessions(self):
        while True:
            await asyncio.sleep(SESSION_CHECK_INTERVAL)
            current = [(user_id, listener) for user_id, group in self.listeners.items() for listener in group]
            if not current:
                continue
            try:
                active = await active_sessions({listener.session_id for _, listener in current})
            except DatabaseError:
                active = set()
            await asyncio.gather(*(
                listener.connection.close(1008)
                for user_id, listener in current if (user_id, listener.session_id) not in active
            ), return_exceptions=True)


async def run(port, connection_limit):
    from .realtime import REDIS_TIMEOUT, enabled

    if not enabled():
        raise SystemExit("Set REALTIME_ENABLED=1 and REDIS_URL to start the WebSocket relay.")
    async with redis.Redis.from_url(
        settings.REDIS_URL, socket_timeout=REDIS_TIMEOUT, socket_connect_timeout=REDIS_TIMEOUT,
        retry=Retry(NoBackoff(), 0),
    ) as client:
        origin = frontend_origin(settings.FRONTEND_URL)
        hub = Hub(client, connection_limit, origin)
        async with serve(
            hub.handle, "127.0.0.1", port, origins=[origin],
            process_request=hub.process_request, server_header=None, compression=None, open_timeout=5,
            max_size=256, max_queue=2, write_limit=4096, ping_interval=20, ping_timeout=10, close_timeout=1,
        ):
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(hub.subscription())
                tasks.create_task(hub.validate_sessions())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--connection-limit", type=int, default=256)
    options = parser.parse_args()
    if not 1 <= options.connection_limit <= 4096:
        parser.error("--connection-limit must be between 1 and 4096")
    django.setup()
    with suppress(KeyboardInterrupt):
        asyncio.run(run(options.port, options.connection_limit))


if __name__ == "__main__":
    main()
