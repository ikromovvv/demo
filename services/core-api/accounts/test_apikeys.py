from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from matches.test_analytics import STEAM, make_match

from .models import ApiKey, User


class ApiKeyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("dev", email="d@example.com", password="x" * 12, steam_id=STEAM)
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        make_match(self.u, "1-k.dem", (15, 10, 2))

    def create(self, scopes=("matches:read", "stats:read", "profile:read"), name="ci"):
        r = self.c.post("/api/v1/auth/api-keys", {"name": name, "scopes": list(scopes)}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def key_client(self, secret):
        return APIClient(HTTP_AUTHORIZATION=f"Bearer {secret}")

    def test_secret_is_shown_once_and_only_its_hash_is_stored(self):
        k = self.create()
        self.assertTrue(k["secret"].startswith("dl_"))
        row = ApiKey.objects.get()
        self.assertNotIn(k["secret"], (row.key_hash, row.prefix))
        self.assertEqual(len(row.key_hash), 64)
        listed = self.c.get("/api/v1/auth/api-keys").json()["results"][0]
        self.assertNotIn("secret", listed)
        self.assertEqual(listed["prefix"], k["secret"][:9])

    def test_key_reads_own_data_with_scopes(self):
        k = self.create()
        c = self.key_client(k["secret"])
        self.assertEqual(c.get("/api/v1/dev/me").json()["username"], "dev")
        self.assertEqual(c.get("/api/v1/dev/stats").json()["matches"], 1)
        m = c.get("/api/v1/dev/matches").json()["results"]
        self.assertEqual((len(m), m[0]["kills"], m[0]["result"]), (1, 15, "win"))
        self.assertEqual(APIClient(HTTP_X_API_KEY=k["secret"]).get("/api/v1/dev/me").status_code, 200)  # header alternative
        row = ApiKey.objects.get()
        self.assertEqual(row.use_count, 4)

    def test_missing_scope_is_forbidden_and_no_key_is_unauthorised(self):
        k = self.create(scopes=["profile:read"])
        c = self.key_client(k["secret"])
        self.assertEqual(c.get("/api/v1/dev/me").status_code, 200)
        self.assertEqual(c.get("/api/v1/dev/matches").status_code, 403)
        self.assertEqual(APIClient().get("/api/v1/dev/me").status_code, 401)
        self.assertEqual(self.key_client("dl_wrong").get("/api/v1/dev/me").status_code, 401)

    def test_a_key_cannot_use_the_rest_of_the_api_nor_mint_keys(self):
        k = self.create()
        c = self.key_client(k["secret"])
        self.assertEqual(c.get("/api/v1/auth/me").status_code, 401)  # the normal API does not accept keys
        self.assertEqual(c.post("/api/v1/auth/api-keys", {"name": "x", "scopes": ["stats:read"]}, format="json").status_code, 401)

    def test_login_token_is_not_a_key(self):
        self.assertEqual(self.c.get("/api/v1/dev/me").status_code, 403)  # force-authenticated user, no key → refused

    def test_revoked_key_stops_working_and_stays_listed(self):
        k = self.create()
        self.assertEqual(self.c.delete(f"/api/v1/auth/api-keys/{k['id']}").status_code, 204)
        self.assertEqual(self.key_client(k["secret"]).get("/api/v1/dev/me").status_code, 401)
        self.assertTrue(self.c.get("/api/v1/auth/api-keys").json()["results"][0]["revoked"])
        self.assertEqual(self.c.delete(f"/api/v1/auth/api-keys/{k['id']}").status_code, 404)

    def test_validation_and_limits(self):
        self.assertEqual(self.c.post("/api/v1/auth/api-keys", {"name": "", "scopes": ["stats:read"]}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/auth/api-keys", {"name": "a", "scopes": ["admin"]}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/auth/api-keys", {"name": "a", "scopes": []}, format="json").status_code, 400)
        User.objects.filter(pk=self.u.pk).update(role="pro")
        self.u.refresh_from_db()
        for i in range(10):
            self.create(name=f"k{i}")
        self.assertEqual(self.c.post("/api/v1/auth/api-keys", {"name": "x", "scopes": ["stats:read"]}, format="json").status_code, 400)

    def test_other_users_cannot_revoke_my_key(self):
        k = self.create()
        o = APIClient()
        o.force_authenticate(User.objects.create_user("o", email="o@example.com", password="x" * 12))
        self.assertEqual(o.delete(f"/api/v1/auth/api-keys/{k['id']}").status_code, 404)
        self.assertEqual(o.get("/api/v1/auth/api-keys").json()["results"], [])

    def test_rate_limit_is_per_key(self):
        from unittest import mock

        from rest_framework.throttling import SimpleRateThrottle
        with mock.patch.object(SimpleRateThrottle, "THROTTLE_RATES", {"apikey": "2/hour", "user": "600/hour", "anon": "60/hour"}):
            a, b = self.create(name="a"), self.create(name="b")
            ca, cb = self.key_client(a["secret"]), self.key_client(b["secret"])
            self.assertEqual([ca.get("/api/v1/dev/me").status_code for _ in range(3)], [200, 200, 429])
            self.assertEqual(cb.get("/api/v1/dev/me").status_code, 200)  # another key is unaffected


class OpenApiTests(TestCase):
    def test_document_matches_the_real_routes_and_scopes(self):
        import importlib

        from django.urls import get_resolver

        spec = APIClient().get("/api/v1/dev/openapi.json").json()  # public, no key needed
        self.assertEqual(spec["openapi"], "3.1.0")
        real = {}
        for pat in importlib.import_module("accounts.apikeys").dev_urlpatterns:
            route = "/" + str(pat.pattern)
            view = pat.callback.view_class if hasattr(pat.callback, "view_class") else None
            if view and getattr(view, "required_scope", ""):
                real[route] = view.required_scope
        self.assertEqual(set(spec["paths"]), set(real))
        for path_, scope in real.items():
            self.assertEqual(spec["paths"][path_]["get"]["x-scope"], scope, path_)
        from .models import API_SCOPES
        self.assertEqual(set(real.values()) - set(API_SCOPES), set())
        self.assertEqual(spec["x-webhooks"]["events"], list(__import__("accounts.models", fromlist=["x"]).WEBHOOK_EVENTS))


class UsageAndVersioningTests(ApiKeyTests):
    def test_downgrade_suspends_only_overflow_keys_and_preserves_history(self):
        User.objects.filter(pk=self.u.pk).update(role=User.Role.PRO)
        self.u.refresh_from_db()
        keys = [self.create(name=f"key {i}") for i in range(6)]
        clients = [self.key_client(key["secret"]) for key in keys]
        path = "/api/v1/dev/me"
        self.assertEqual(clients[3].get(path).status_code, 200)

        User.objects.filter(pk=self.u.pk).update(role=User.Role.USER)
        self.assertEqual([client.get(path).status_code for client in clients], [200, 200, 200, 401, 401, 401])
        listed = {key["id"]: key for key in self.c.get("/api/v1/auth/api-keys").json()["results"]}
        self.assertEqual([listed[key["id"]]["suspended"] for key in keys], [False, False, False, True, True, True])
        overflow_id = keys[3]["id"]
        self.assertEqual(listed[overflow_id]["use_count"], 1)
        self.assertEqual(self.c.get(f"/api/v1/auth/api-keys/{overflow_id}/usage").json()["total"], 1)

        self.assertEqual(self.c.delete(f"/api/v1/auth/api-keys/{keys[5]['id']}").status_code, 204)
        self.assertEqual(self.c.delete(f"/api/v1/auth/api-keys/{keys[0]['id']}").status_code, 204)
        self.assertEqual(clients[3].get(path).status_code, 200)
        self.assertEqual(clients[4].get(path).status_code, 401)
        User.objects.filter(pk=self.u.pk).update(role=User.Role.PRO)
        self.assertEqual(clients[4].get(path).status_code, 200)
        self.assertEqual(clients[5].get(path).status_code, 401)

    def test_version_header_on_every_dev_response(self):
        k = self.create()
        c = self.key_client(k["secret"])
        self.assertEqual(c.get("/api/v1/dev/me")["DemoLens-API-Version"], "1")
        self.assertEqual(c.get("/api/v1/dev/me")["DemoLens-API-Version"], "1")
        self.assertNotIn("Deprecation", c.get("/api/v1/dev/me"))

    def test_deprecated_route_announces_its_sunset(self):
        from unittest import mock
        k = self.create()
        with mock.patch.dict("accounts.apikeys.DEPRECATED", {"/api/v1/dev/me": "Wed, 01 Jul 2027 00:00:00 GMT"}):
            r = self.key_client(k["secret"]).get("/api/v1/dev/me")
        self.assertEqual((r["Deprecation"], r["Sunset"]), ("true", "Wed, 01 Jul 2027 00:00:00 GMT"))

    def test_usage_counts_calls_errors_and_limits(self):
        k = self.create(scopes=("profile:read",))
        c = self.key_client(k["secret"])
        for _ in range(3):
            self.assertEqual(c.get("/api/v1/dev/me").status_code, 200)
        self.assertEqual(c.get("/api/v1/dev/stats").status_code, 403)  # no scope: counted as an error
        self.assertEqual(APIClient().get("/api/v1/dev/me").status_code, 401)  # no key: not counted for anyone
        u = self.c.get(f"/api/v1/auth/api-keys/{k['id']}/usage").json()
        self.assertEqual((u["total"], u["errors"], u["rate_limited"]), (4, 1, 0))
        self.assertEqual(len(u["per_day"]), 30)
        self.assertEqual(u["per_day"][-1]["calls"], 4)
        self.assertEqual({e["endpoint"]: e["calls"] for e in u["per_endpoint"]}, {"/dev/me": 3, "/dev/stats": 1})

    def test_usage_is_private_and_keeps_history_after_revoking(self):
        k = self.create()
        self.key_client(k["secret"]).get("/api/v1/dev/me")
        other = APIClient()
        other.force_authenticate(User.objects.create_user("nosy", password="x" * 12))
        self.assertEqual(other.get(f"/api/v1/auth/api-keys/{k['id']}/usage").status_code, 404)
        self.c.delete(f"/api/v1/auth/api-keys/{k['id']}")
        self.assertEqual(self.c.get(f"/api/v1/auth/api-keys/{k['id']}/usage").json()["total"], 1)

    def test_old_rows_are_pruned_and_days_validated(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import ApiKeyUsage
        k = self.create()
        key = ApiKey.objects.get()
        ApiKeyUsage.objects.create(key=key, day=timezone.now().date() - timedelta(days=120), endpoint="/dev/me", status=200, count=9)
        self.assertEqual(self.c.get(f"/api/v1/auth/api-keys/{k['id']}/usage?days=abc").status_code, 400)
        self.assertEqual(self.c.get(f"/api/v1/auth/api-keys/{k['id']}/usage?days=500").json()["days"], 90)
        self.assertEqual(ApiKeyUsage.objects.count(), 0)

    def test_usage_is_deleted_with_the_key_owner(self):
        k = self.create()
        self.key_client(k["secret"]).get("/api/v1/dev/me")
        self.u.delete()
        from .models import ApiKeyUsage
        self.assertEqual(ApiKeyUsage.objects.count(), 0)
