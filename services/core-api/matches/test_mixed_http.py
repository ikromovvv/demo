"""Opt-in HTTP benchmark using synthetic accounts and disposable local services.

Run with DEMOLENS_MIXED_HTTP_REDIS_URL=redis://127.0.0.1:<port>/0
and DEMOLENS_MIXED_LOAD_ROUNDS=40 against a local PostgreSQL test database.
Supply a fresh loopback Redis instance started for this run. Stop it afterwards.
Python CPU and peak RSS include the live server and HTTP clients in one process.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
import json
import os
from unittest import skipUnless
from urllib.parse import urlsplit
from uuid import uuid4

from django.core.cache import cache
from django.db import connection
from django.test import LiveServerTestCase, RequestFactory, override_settings

from accounts.models import User
from accounts.sessions import issue
from .test_mixed_load import MixedWorkload


REDIS_URL_ENV = "DEMOLENS_MIXED_HTTP_REDIS_URL"


@dataclass(frozen=True)
class LoopbackResponse:
    status_code: int
    content: bytes

    def json(self):
        return json.loads(self.content)


class LoopbackClient:
    def __init__(self, port, token):
        self.connection = HTTPConnection("127.0.0.1", port, timeout=10)
        self.headers = {"Authorization": f"Token {token}", "Accept": "application/json"}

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


@skipUnless(os.getenv(REDIS_URL_ENV), f"Set {REDIS_URL_ENV} to run with disposable loopback Redis.")
@override_settings(ALLOWED_HOSTS=["127.0.0.1"], SECURE_SSL_REDIRECT=False)
class MixedLoopbackHttpTests(MixedWorkload, LiveServerTestCase):
    host = "127.0.0.1"
    port = 0
    benchmark_name = "mixed_api_loopback_http"

    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("The HTTP sample uses committed PostgreSQL fixtures.")
        try:
            location = urlsplit(os.environ[REDIS_URL_ENV])
            valid = (
                location.scheme == "redis"
                and location.netloc == f"127.0.0.1:{location.port}"
                and location.port is not None
                and location.path == "/0"
                and not location.query
                and not location.fragment
            )
        except ValueError:
            valid = False
        self.assertTrue(valid, f"{REDIS_URL_ENV} must name a disposable Redis at redis://127.0.0.1:<port>/0.")
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": location.geturl(),
            "KEY_PREFIX": f"mixed-http-{uuid4().hex}",
            "OPTIONS": {"socket_connect_timeout": 2, "socket_timeout": 2},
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
        return account

    @contextmanager
    def workload_client(self, account):
        client = LoopbackClient(self.server_thread.port, self.tokens[account[0]])
        try:
            yield client
        finally:
            client.close()

    def check_recovery(self, owner, baseline):
        user_id = owner[0]
        routes = self.routes(owner)
        with self.workload_client(owner) as signed_in:
            self.assertEqual(signed_in.request("POST", "/api/v1/auth/logout").status_code, 204)
        with self.workload_client(owner) as revoked:
            for name in ("entitlements", "replay"):
                self.assertEqual(revoked.get(routes[name]).status_code, 401, name)
        self.issue_token(user_id)
        with self.workload_client(owner) as recovered:
            for name, status, digest, _ in self.probe(recovered, routes):
                self.assertEqual(status, 200, name)
                self.assertEqual(digest, baseline[name], name)
