"""Opt-in HTTP benchmark using synthetic accounts and disposable local services.

Set DEMOLENS_MIXED_HTTP_REDIS_URL=1 to opt in with a local PostgreSQL test
database and redis-server on PATH. The test owns and restarts its own Redis
process. Existing values of the opt-in variable also enable the test.
Set DEMOLENS_MIXED_LOAD_ROUNDS=40 for more samples.
Python CPU and peak RSS include the live server and HTTP clients in one process.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
from secrets import token_hex
import socket
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter, sleep
from unittest import skipUnless
from uuid import uuid4

from demolens_parser import PARSER_VERSION
from django.core.cache import cache
from django.db import connection
from django.test import LiveServerTestCase, RequestFactory, override_settings
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

from accounts.models import User
from accounts.sessions import issue
from .test_mixed_load import MixedWorkload


REDIS_URL_ENV = "DEMOLENS_MIXED_HTTP_REDIS_URL"


class DisposableRedis:
    """Own one foreground Redis child and keep its endpoint stable across restarts."""

    def __init__(self, directory):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation:
            reservation.bind(("127.0.0.1", 0))
            self.port = reservation.getsockname()[1]
        self.location = f"redis://127.0.0.1:{self.port}/0"
        self.options = {
            "password": token_hex(24),
            "socket_connect_timeout": 0.5,
            "socket_timeout": 0.5,
            "retry": Retry(NoBackoff(), 0),
        }
        self.directory = directory
        self.config = Path(directory) / "redis.conf"
        self.config.write_text(
            f"bind 127.0.0.1\nport {self.port}\nrequirepass {self.options['password']}\n"
            'daemonize no\nsave ""\nappendonly no\n',
            encoding="utf-8",
        )
        self.process = None

    def start(self):
        if self.process is not None:
            raise RuntimeError("Redis child has already started.")
        self.process = subprocess.Popen(
            ["redis-server", self.config.name],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=self.directory,
        )
        deadline = monotonic() + 5
        with Redis.from_url(self.location, **self.options) as client:
            while self.process.poll() is None and monotonic() < deadline:
                try:
                    if client.ping():
                        return
                except RedisError:
                    sleep(0.025)
        raise RuntimeError("The disposable Redis child failed to start.")

    def stop(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait(timeout=5)
            self.process = None


@dataclass(frozen=True)
class LoopbackResponse:
    status_code: int
    content: bytes

    def json(self):
        return json.loads(self.content)


class LoopbackClient:
    def __init__(self, port, token=None):
        self.connection = HTTPConnection("127.0.0.1", port, timeout=10)
        self.headers = {"Accept": "application/json"}
        if token is not None:
            self.headers["Authorization"] = f"Token {token}"

    def get(self, path):
        return self.request("GET", path)

    def request(self, method, path):
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Expected an absolute path on the local test server")
        try:
            self.connection.request(method, path, headers=self.headers)
            with self.connection.getresponse() as response:
                return LoopbackResponse(response.status, response.read())
        except (OSError, HTTPException):
            self.connection.close()
            return LoopbackResponse(0, b"")

    def close(self):
        self.connection.close()


@skipUnless(os.getenv(REDIS_URL_ENV), f"Set {REDIS_URL_ENV}=1 to run with disposable loopback Redis.")
@override_settings(ALLOWED_HOSTS=["127.0.0.1"], SECURE_SSL_REDIRECT=False)
class MixedLoopbackHttpTests(MixedWorkload, LiveServerTestCase):
    host = "127.0.0.1"
    port = 0
    benchmark_name = "mixed_api_loopback_http"

    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("The HTTP sample uses committed PostgreSQL fixtures.")
        directory = self.enterContext(TemporaryDirectory(prefix="demolens-mixed-redis-"))
        self.redis = DisposableRedis(directory)
        self.addCleanup(self.redis.stop)
        self.redis.start()
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": self.redis.location,
            "KEY_PREFIX": f"mixed-http-{uuid4().hex}",
            "OPTIONS": self.redis.options,
        }}))
        self.tokens = {}
        cache.set("readiness", "ready", timeout=60)
        self.assertEqual(cache.get("readiness"), "ready")
        cache.delete("readiness")

    def issue_token(self, user_id):
        request = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1", HTTP_USER_AGENT="DemoLens HTTP test")
        self.tokens[user_id] = issue(request, User.objects.get(pk=user_id))

    def create_account(self, index):
        account = super().create_account(index)
        self.issue_token(account[0])
        if index == 2:
            self.neighbor = account
        return account

    @contextmanager
    def workload_client(self, account=None):
        token = self.tokens[account[0]] if account is not None else None
        client = LoopbackClient(self.server_thread.port, token)
        try:
            yield client
        finally:
            client.close()

    def check_recovery(self, owner, baseline):
        user_id = owner[0]
        routes = self.routes(owner)
        with self.workload_client(owner) as signed_in:
            self.assertEqual(signed_in.request("POST", "/api/v1/auth/logout").status_code, 204)
        cache.set("before-interruption", 1, timeout=60)
        self.assertEqual(cache.get("before-interruption"), 1)
        with self.workload_client() as public:
            ready = public.get("/api/v1/ready")
            self.assertEqual(ready.status_code, 200)
            ready_body = {
                "status": "ok",
                "checks": {"database": "ok", "cache": "ok"},
                "parser_version": PARSER_VERSION,
                "database_vendor": "postgresql",
            }
            self.assertEqual(ready.json(), ready_body)

            interruption = perf_counter()
            self.redis.stop()
            health = public.get("/api/v1/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json(), {"status": "ok", "service": "core-api"})
            degraded = public.get("/api/v1/ready")
            self.assertEqual(degraded.status_code, 503)
            self.assertEqual(degraded.json(), {
                **ready_body,
                "status": "degraded",
                "checks": {"database": "ok", "cache": "error: ConnectionError"},
            })

            restart = perf_counter()
            self.redis.start()
            ready = public.get("/api/v1/ready")
            restarted = perf_counter()
            self.assertEqual(ready.status_code, 200)
            self.assertEqual(ready.json(), ready_body)
            self.assertIsNone(cache.get("before-interruption"))

        with self.workload_client(owner) as revoked:
            for name in ("entitlements", "replay"):
                self.assertEqual(revoked.get(routes[name]).status_code, 401, name)
        self.issue_token(user_id)
        with self.workload_client(owner) as recovered:
            for name, status, digest, _ in self.probe(recovered, routes):
                self.assertEqual(status, 200, name)
                self.assertEqual(digest, baseline[name], name)
            foreign = self.routes(self.neighbor)
            for name in ("replay", "heatmap"):
                self.assertEqual(recovered.get(foreign[name]).status_code, 404, name)
            progress = recovered.get(foreign["demo_progress"])
            self.assertEqual(progress.status_code, 200)
            self.assertEqual(progress.json()["results"], [])

        print(json.dumps({
            "benchmark": "isolated_redis_recovery",
            "interruption_to_ready_ms": round((restarted - interruption) * 1000, 3),
            "restart_to_ready_ms": round((restarted - restart) * 1000, 3),
        }, sort_keys=True), flush=True)
