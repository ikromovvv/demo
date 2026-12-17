import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, Mock, call, patch

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from redis import RedisError
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed, InvalidStatus

from accounts.models import LoginSession, User
from accounts.session_auth import _hash
from . import live_server, realtime

ORIGIN = "https://demo.example"
TICKET_URL = "/api/v1/live/ticket"
RAW_TOKEN = "test-device-token"
LOCAL_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "live-tests"}}


@override_settings(REALTIME_ENABLED=True, REDIS_URL="redis://example.test", CACHES=LOCAL_CACHE)
class LiveTicketTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ticket-owner", email="ws@example.test")
        self.session = LoginSession.objects.create(user=self.user, key_hash=_hash(RAW_TOKEN), last_seen=timezone.now())
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {RAW_TOKEN}")

    def test_session_binding_and_expiry(self):
        with patch.object(realtime, "redis_client") as redis_client:
            response = self.client.post(TICKET_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertTrue(response.json()["enabled"])
        ticket = response.json()["ticket"]
        self.assertRegex(ticket, realtime.TICKET_PATTERN)
        key, identity = redis_client.return_value.set.call_args.args
        self.assertEqual(key, realtime.ticket_key(ticket))
        self.assertEqual(json.loads(identity), {"user_id": self.user.pk, "session_id": self.session.pk})
        self.assertEqual(redis_client.return_value.set.call_args.kwargs, {"nx": True, "ex": 30})

    def test_disabled_legacy_and_unauthenticated(self):
        with patch.object(realtime, "redis_client") as redis_client:
            with override_settings(REALTIME_ENABLED=False):
                self.assertEqual(self.client.post(TICKET_URL).json(), {"enabled": False})
            legacy = Token.objects.create(user=self.user)
            self.client.credentials(HTTP_AUTHORIZATION=f"Token {legacy.key}")
            self.assertEqual(self.client.post(TICKET_URL).json(), {"enabled": False})
            self.client.credentials()
            response = self.client.post(TICKET_URL)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response["Cache-Control"], "no-store")
            redis_client.assert_not_called()

    def test_redis_unavailable_and_throttle(self):
        redis_client = Mock()
        redis_client.set.side_effect = [RedisError("sensitive Redis detail"), None, *([True] * 18)]
        with patch.object(realtime, "redis_client", return_value=redis_client):
            for _ in range(2):
                response = self.client.post(TICKET_URL)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response["Cache-Control"], "no-store")
                self.assertEqual(response.json(), {"detail": "Live updates unavailable."})
            for _ in range(18):
                self.assertTrue(self.client.post(TICKET_URL).json()["enabled"])
            self.assertEqual(self.client.post(TICKET_URL).status_code, 429)
        self.assertEqual(redis_client.set.call_count, 20)

    def test_throttle_cache_outage_and_missing_redis_configuration(self):
        with patch.object(cache, "get", side_effect=RedisError("sensitive cache detail")):
            response = self.client.post(TICKET_URL)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(response.json(), {"detail": "Live updates unavailable."})
        with override_settings(REDIS_URL=None):
            self.assertEqual(self.client.post(TICKET_URL).status_code, 503)


class SocketTests(TransactionTestCase):
    def setUp(self):
        self.first = self.session("a")
        self.second = self.session("b")
        self.tickets = {"a" * 43: self.first, "b" * 43: self.second}
        self.client = Mock()

        async def getdel(key):
            session = self.tickets.pop(key.rsplit(":", 1)[-1], None)
            return json.dumps({"user_id": session.user_id, "session_id": session.pk}) if session else None

        self.client.getdel = AsyncMock(side_effect=getdel)
        self.hub = live_server.Hub(self.client, 8, ORIGIN)
        self.hub.online = True

    def session(self, suffix):
        user = User.objects.create_user("socket-" + suffix, email=f"{suffix}@example.test")
        return LoginSession.objects.create(user=user, key_hash=_hash(suffix), last_seen=timezone.now())

    def server(self):
        return serve(
            self.hub.handle, "127.0.0.1", 0, origins=[ORIGIN],
            process_request=self.hub.process_request, close_timeout=0.1,
        )

    @staticmethod
    def endpoint(server):
        return f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}{live_server.WS_PATH}"

    async def expect_close(self, connection, code):
        with self.assertRaises(ConnectionClosed):
            await asyncio.wait_for(connection.recv(), timeout=2)
        self.assertEqual(connection.close_code, code)

    async def test_socket_isolation_replay_and_revocation(self):
        with patch.object(live_server, "SESSION_CHECK_INTERVAL", 0.01):
            validator = asyncio.create_task(self.hub.validate_sessions())
            try:
                async with self.server() as server:
                    uri = self.endpoint(server)
                    async with connect(uri, origin=ORIGIN) as a, connect(uri, origin=ORIGIN) as b:
                        await a.send(json.dumps({"ticket": "a" * 43}))
                        await b.send(json.dumps({"ticket": "b" * 43}))
                        self.assertEqual(json.loads(await a.recv()), {"type": "ready"})
                        self.assertEqual(json.loads(await b.recv()), {"type": "ready"})
                        for hint in ("demos", "clips", "devices"):
                            for listener in self.hub.listeners[self.first.user_id]:
                                listener.notify(hint)
                            self.assertEqual(json.loads(await a.recv()), {"type": hint})
                        with self.assertRaises(TimeoutError):
                            await asyncio.wait_for(b.recv(), timeout=0.03)
                        async with connect(uri, origin=ORIGIN) as replay:
                            await replay.send(json.dumps({"ticket": "a" * 43}))
                            await self.expect_close(replay, 1008)
                        await LoginSession.objects.filter(pk=self.first.pk).adelete()
                        await self.expect_close(a, 1008)
                        self.assertIsNone(b.close_code)
            finally:
                validator.cancel()
                await asyncio.gather(validator, return_exceptions=True)

    async def test_origin_path_and_frames(self):
        async with self.server() as server:
            uri = self.endpoint(server)
            with self.assertLogs("websockets.server", level="INFO") as logs:
                for target, origin, headers, status in (
                    (uri, "https://other.example", None, 403),
                    (uri, None, None, 403),
                    (uri, ORIGIN, [("Origin", ORIGIN)], 403),
                    (uri + "?unused=1", ORIGIN, None, 404),
                ):
                    with self.assertRaises(InvalidStatus) as failure:
                        async with connect(target, origin=origin, additional_headers=headers):
                            pass
                    self.assertEqual(failure.exception.response.status_code, status)
            self.assertNotIn("other.example", "\n".join(logs.output))
            async with connect(uri, origin=ORIGIN) as malformed:
                await malformed.send('{"ticket":"a","ticket":"b"}')
                await self.expect_close(malformed, 1008)
            self.client.getdel.assert_not_called()
            self.hub.online = False
            with self.assertRaises(InvalidStatus) as failure:
                async with connect(uri, origin=ORIGIN):
                    pass
            self.assertEqual(failure.exception.response.status_code, 503)

    async def test_subscriber_invalidates_only_matching_user_and_closes_after_redis_loss(self):
        pubsub = MagicMock()
        pubsub.__aenter__.return_value = pubsub
        pubsub.subscribe = AsyncMock()
        messages = [
            {"type": "subscribe"},
            *({"type": "message", "data": json.dumps({"user_id": self.first.user_id, "type": hint}).encode()}
              for hint in ("notifications", "clips", "devices", "unknown", "ready", [])),
            RedisError("subscriber unavailable"),
        ]
        pubsub.get_message = AsyncMock(side_effect=messages)
        self.client.pubsub.return_value = pubsub
        first, second = Mock(), Mock()
        disconnected = asyncio.Event()

        async def close(code):
            self.assertEqual(code, 1013)
            disconnected.set()

        for listener in (first, second):
            listener.connection.close = AsyncMock(side_effect=close)
        self.hub.listeners[self.first.user_id].add(first)
        self.hub.listeners[self.second.user_id].add(second)

        with self.assertLogs("config.live_server", level="WARNING"):
            subscriber = asyncio.create_task(self.hub.subscription())
            try:
                await asyncio.wait_for(disconnected.wait(), timeout=2)
            finally:
                subscriber.cancel()
                await asyncio.gather(subscriber, return_exceptions=True)
        pubsub.subscribe.assert_awaited_once_with(settings.REALTIME_CHANNEL)
        self.assertEqual(first.notify.call_args_list, [call("notifications"), call("clips"), call("devices")])
        second.notify.assert_not_called()
        first.connection.close.assert_awaited_once_with(1013)
        second.connection.close.assert_awaited_once_with(1013)
        self.assertFalse(self.hub.online)
