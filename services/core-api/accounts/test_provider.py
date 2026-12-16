import base64
import hashlib
import secrets
import urllib.parse
from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import OAuthApp, OAuthCode, OAuthGrant, User
from .sessions import end_all

URI = "https://app.example.com/cb"
PW = "Chk-pass-12345!"


def pkce():
    v = secrets.token_urlsafe(48)
    return v, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


class ProviderTests(TestCase):
    def setUp(self):
        cache.clear()
        self.dev = User.objects.create_user("builder", email="b@x.test", password=PW)
        self.me = User.objects.create_user("gamer", email="g@x.test", password=PW)
        self.devc, self.mec = APIClient(), APIClient()
        self.devc.force_authenticate(self.dev)
        self.mec.force_authenticate(self.me)
        r = self.devc.post("/api/v1/auth/apps", {"name": "Stats bot", "redirect_uris": [URI]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.app = r.json()

    def params(self, challenge, **kw):
        return {"client_id": self.app["client_id"], "redirect_uri": URI, "response_type": "code", "scope": "profile:read",
                "state": "xyz", "code_challenge": challenge, "code_challenge_method": "S256", **kw}

    def consent(self, **kw):
        verifier, challenge = pkce()
        r = self.mec.post("/api/v1/auth/authorize", {**self.params(challenge, **kw), "approve": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(r.json()["redirect"]).query)
        self.assertEqual(q["state"], ["xyz"])
        return q["code"][0], verifier

    def token(self, **data):
        data = {"client_id": self.app["client_id"], "client_secret": self.app["client_secret"], **data}
        return APIClient().post("/api/v1/oauth/token", urllib.parse.urlencode(data), content_type="application/x-www-form-urlencoded")

    def exchange(self, code, verifier, **kw):
        return self.token(**{"grant_type": "authorization_code", "code": code, "code_verifier": verifier, "redirect_uri": URI, **kw})

    def tokens(self, **kw):
        r = self.exchange(*self.consent(**kw))
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def api(self, access, path="/api/v1/dev/me"):
        return APIClient(HTTP_AUTHORIZATION=f"Bearer {access}").get(path)

    def test_registration_rules(self):
        self.assertTrue(self.app["client_secret"].startswith("dls_"))
        self.assertNotIn(self.app["client_secret"], OAuthApp.objects.get().secret_hash)
        self.assertNotIn("client_secret", self.devc.get("/api/v1/auth/apps").json()["results"][0])
        for bad in ["http://evil.example.com/cb", "https://a.example.com/cb#x", "https://*.example.com/cb", "javascript:alert(1)",
                    "https://user:pw@example.com/cb"]:
            r = self.devc.post("/api/v1/auth/apps", {"name": "Other", "redirect_uris": [bad]}, format="json")
            self.assertEqual(r.status_code, 400, bad)
        r = self.devc.post("/api/v1/auth/apps", {"name": "Local", "redirect_uris": ["http://localhost:8765/cb"], "confidential": False}, format="json")
        self.assertEqual((r.status_code, r.json()["client_secret"]), (201, None))

    def test_existing_workers_can_register_apps_without_the_disabled_column(self):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO accounts_oauthapp (owner_id, name, client_id, secret_hash, redirect_uris, created_at)
                SELECT owner_id, name, %s, secret_hash, redirect_uris, created_at
                FROM accounts_oauthapp WHERE id = %s
                """,
                ["dlc_legacy_worker", self.app["id"]],
            )
        self.assertFalse(OAuthApp.objects.get(client_id="dlc_legacy_worker").disabled)

    def test_consent_screen_and_refusals(self):
        _, ch = pkce()
        r = self.mec.get("/api/v1/auth/authorize", self.params(ch))
        self.assertEqual((r.json()["app"], r.json()["developer"], r.json()["redirect_host"]), ("Stats bot", "builder", "app.example.com"))
        for bad in [{"redirect_uri": URI + "/x"}, {"client_id": "dlc_nope"}, {"scope": "admin"}, {"scope": ""},
                    {"response_type": "token"}, {"code_challenge_method": "plain"}, {"code_challenge": ""}]:
            r = self.mec.post("/api/v1/auth/authorize", {**self.params(ch, **bad), "approve": True}, format="json")
            self.assertEqual(r.status_code, 400, bad)
            self.assertNotIn("redirect", r.json())
        self.assertFalse(OAuthCode.objects.exists())
        r = self.mec.post("/api/v1/auth/authorize", {**self.params(ch), "approve": False}, format="json")
        self.assertIn("error=access_denied", r.json()["redirect"])
        self.assertEqual(APIClient().get("/api/v1/auth/authorize", self.params(ch)).status_code, 401)

    def test_full_flow_scopes_and_hashed_storage(self):
        t = self.tokens()
        self.assertEqual((t["token_type"], t["scope"], t["expires_in"]), ("Bearer", "profile:read", 3600))
        self.assertEqual(self.api(t["access_token"]).json()["username"], "gamer")
        self.assertEqual(self.api(t["access_token"], "/api/v1/dev/stats").status_code, 403)
        g = OAuthGrant.objects.get()
        self.assertNotIn(t["access_token"], (g.access_hash, g.refresh_hash))
        # an app token is not a login
        self.assertEqual(APIClient(HTTP_AUTHORIZATION=f"Token {t['access_token']}").get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(APIClient(HTTP_AUTHORIZATION=f"Bearer {t['access_token']}").get("/api/v1/auth/apps").status_code, 401)
        OAuthGrant.objects.update(access_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.api(t["access_token"]).status_code, 401)

    def test_code_needs_secret_verifier_uri_and_works_once(self):
        code, v = self.consent()
        self.assertEqual(self.exchange(code, v, client_secret="dls_wrong").status_code, 401)
        self.assertEqual(self.exchange(code, v).status_code, 200)
        r = self.exchange(code, v)  # replay: refused, and the tokens it produced are withdrawn
        self.assertEqual((r.status_code, r.json()["error"]), (400, "invalid_grant"))
        self.assertFalse(OAuthGrant.objects.exists())
        for wrong in [{"code_verifier": pkce()[0]}, {"redirect_uri": URI + "x"}]:
            code, v = self.consent()
            self.assertEqual(self.exchange(code, v, **wrong).status_code, 400, wrong)
            self.assertEqual(self.exchange(code, v).status_code, 400, "a failed try spends the code")
        code, v = self.consent()
        OAuthCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.exchange(code, v).status_code, 400)

    def test_basic_auth_and_public_client(self):
        code, v = self.consent()
        basic = base64.b64encode(f"{self.app['client_id']}:{self.app['client_secret']}".encode()).decode()
        r = APIClient(HTTP_AUTHORIZATION=f"Basic {basic}").post(
            "/api/v1/oauth/token", {"grant_type": "authorization_code", "code": code, "code_verifier": v, "redirect_uri": URI}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.app = self.devc.post("/api/v1/auth/apps", {"name": "Phone", "redirect_uris": [URI], "confidential": False}, format="json").json()
        self.app["client_secret"] = ""
        self.assertEqual(self.exchange(*self.consent()).status_code, 200)

    def test_refresh_rotates_and_reuse_ends_the_grant(self):
        t = self.tokens()
        r = self.token(grant_type="refresh_token", refresh_token=t["refresh_token"])
        self.assertEqual(r.status_code, 200)
        new = r.json()
        self.assertNotEqual(new["refresh_token"], t["refresh_token"])
        self.assertEqual(self.api(t["access_token"]).status_code, 401)
        self.assertEqual(self.api(new["access_token"]).status_code, 200)
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=t["refresh_token"]).status_code, 400)
        self.assertEqual(self.api(new["access_token"]).status_code, 401)  # both holders are cut off
        self.assertEqual(self.token(grant_type="password").json()["error"], "unsupported_grant_type")

    def test_another_app_cannot_use_my_tokens(self):
        t = self.tokens()
        other = self.devc.post("/api/v1/auth/apps", {"name": "Thief", "redirect_uris": [URI]}, format="json").json()
        self.app = other
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=t["refresh_token"]).status_code, 400)
        APIClient().post("/api/v1/oauth/revoke", {"client_id": other["client_id"], "client_secret": other["client_secret"],
                                                  "token": t["access_token"]}, format="json")
        self.assertEqual(self.api(t["access_token"]).status_code, 200)

    def test_every_way_of_ending_access(self):
        def revoke(t):
            r = APIClient().post("/api/v1/oauth/revoke", {"client_id": self.app["client_id"], "client_secret": self.app["client_secret"],
                                                          "token": t["refresh_token"]}, format="json")
            self.assertEqual(r.status_code, 200)

        def disconnect(_):
            app_id = self.mec.get("/api/v1/auth/connected-apps").json()["results"][0]["app_id"]
            self.assertEqual(self.mec.delete(f"/api/v1/auth/connected-apps/{app_id}").status_code, 204)

        def password_change(_):
            end_all(self.me)

        def suspend(_):
            User.objects.filter(pk=self.me.pk).update(is_active=False)

        def delete_app(_):
            self.assertEqual(self.devc.delete(f"/api/v1/auth/apps/{self.app['id']}").status_code, 204)

        for how in (revoke, disconnect, password_change, suspend, delete_app):
            t = self.tokens()
            self.assertEqual(self.api(t["access_token"]).status_code, 200)
            how(t)
            self.assertEqual(self.api(t["access_token"]).status_code, 401, how.__name__)
            User.objects.filter(pk=self.me.pk).update(is_active=True)

    def test_only_the_owner_deletes_an_app(self):
        self.assertEqual(self.mec.delete(f"/api/v1/auth/apps/{self.app['id']}").status_code, 404)
        self.assertEqual(self.mec.get("/api/v1/auth/apps").json()["results"], [])

    def test_suspended_developers_apps_can_still_be_disconnected(self):
        existing = self.tokens()
        developer = User.objects.filter(pk=self.dev.pk)
        developer.update(is_active=False)
        self.assertEqual(self.api(existing["access_token"]).status_code, 401)
        response = self.mec.get("/api/v1/auth/connected-apps")
        self.assertEqual([row["app_id"] for row in response.json()["results"]], [self.app["id"]])
        self.assertEqual(self.mec.delete(f"/api/v1/auth/connected-apps/{self.app['id']}").status_code, 204)
        developer.update(is_active=True)
        self.assertEqual(self.api(existing["access_token"]).status_code, 401)
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=existing["refresh_token"]).json()["error"], "invalid_grant")

    def test_only_owner_edits_and_only_removed_redirect_codes_are_revoked(self):
        path = f"/api/v1/auth/apps/{self.app['id']}"
        kept_uri = "https://app.example.com/kept"
        for client, status in ((self.mec, 404), (APIClient(), 401)):
            self.assertEqual(client.patch(path, {"name": "Hijacked"}, format="json").status_code, status)
        for data in ([{"name": "Bad shape"}], {"name": " "}, {"redirect_uris": []}, {"redirect_uris": ["https://[malformed"]},
                     {"disabled": False}, {"confidential": False}, {"owner": self.me.pk}):
            self.assertEqual(self.devc.patch(path, data, format="json").status_code, 400)
        self.assertEqual(self.devc.patch(path, {"redirect_uris": [URI, kept_uri]}, format="json").status_code, 200)
        existing = self.tokens()
        removed = self.consent()
        kept = self.consent(redirect_uri=kept_uri)
        response = self.devc.patch(path, {"name": "Updated app", "redirect_uris": [kept_uri]}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Updated app")
        self.assertEqual(response.json()["client_id"], self.app["client_id"])
        self.assertNotIn("client_secret", response.json())
        self.assertEqual(self.exchange(*removed).json()["error"], "invalid_grant")
        self.assertEqual(self.exchange(*kept, redirect_uri=kept_uri).status_code, 200)
        self.assertEqual(self.api(existing["access_token"]).status_code, 200)

    def test_owner_rotates_confidential_secret_and_revokes_every_authorization(self):
        path = f"/api/v1/auth/apps/{self.app['id']}/rotate-secret"
        existing = self.tokens()
        pending = self.consent()
        self.assertEqual(self.mec.post(path).status_code, 404)
        self.assertEqual(self.api(existing["access_token"]).status_code, 200)
        self.assertEqual(APIClient(HTTP_AUTHORIZATION=f"Bearer {existing['access_token']}").post(path).status_code, 401)
        response = self.devc.post(path)
        self.assertEqual(response.status_code, 200)
        rotated = response.json()
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotEqual(rotated["client_secret"], self.app["client_secret"])
        self.assertEqual(rotated["client_id"], self.app["client_id"])
        self.assertEqual(OAuthApp.objects.get().secret_hash, hashlib.sha256(rotated["client_secret"].encode()).hexdigest())
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=existing["refresh_token"]).json()["error"], "invalid_client")
        self.app = rotated
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=existing["refresh_token"]).json()["error"], "invalid_grant")
        self.assertEqual(self.exchange(*pending).json()["error"], "invalid_grant")
        self.assertEqual(self.api(existing["access_token"]).status_code, 401)
        self.assertEqual(self.mec.get("/api/v1/auth/connected-apps").json()["results"], [])
        self.assertNotIn("client_secret", self.devc.get("/api/v1/auth/apps").json()["results"][0])
        self.assertTrue(self.tokens()["access_token"])

        public = self.devc.post("/api/v1/auth/apps", {"name": "Phone", "redirect_uris": [URI], "confidential": False}, format="json").json()
        self.assertEqual(self.devc.post(f"/api/v1/auth/apps/{public['id']}/rotate-secret").status_code, 400)

    def test_staff_moderation_requires_permission_and_permanently_revokes_grants(self):
        existing = self.tokens()
        pending = self.consent()
        moderator = User.objects.create_user("mod", is_staff=True)
        self.client.force_login(moderator)
        path = reverse("admin:accounts_oauthapp_changelist")
        request = {"action": "disable_apps", "_selected_action": [self.app["id"]], "index": "0"}
        moderator.user_permissions.add(Permission.objects.get(content_type__app_label="accounts", codename="view_oauthapp"))
        self.assertEqual(self.client.post(path, request).status_code, 200)
        self.assertFalse(OAuthApp.objects.get().disabled)

        moderator.user_permissions.add(Permission.objects.get(content_type__app_label="accounts", codename="change_oauthapp"))
        self.assertEqual(self.client.post(path, request).status_code, 302)
        self.assertTrue(OAuthApp.objects.get().disabled)
        self.assertTrue(LogEntry.objects.filter(user=moderator, object_id=self.app["id"], change_message="OAuth application disabled.").exists())
        self.assertFalse(OAuthGrant.objects.exists())
        self.assertFalse(OAuthCode.objects.exists())
        self.assertTrue(self.devc.get("/api/v1/auth/apps").json()["results"][0]["disabled"])
        self.assertEqual(self.devc.post(f"/api/v1/auth/apps/{self.app['id']}/rotate-secret").status_code, 400)
        self.assertEqual(self.api(existing["access_token"]).status_code, 401)
        self.assertEqual(self.exchange(*pending).json()["error"], "invalid_client")
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=existing["refresh_token"]).json()["error"], "invalid_client")
        _, challenge = pkce()
        consent_path = "/api/v1/auth/authorize"
        self.assertEqual(self.mec.get(consent_path, self.params(challenge)).status_code, 400)
        self.assertEqual(self.mec.post(consent_path, {**self.params(challenge), "approve": True}, format="json").status_code, 400)

        self.assertEqual(self.client.post(path, {**request, "action": "enable_apps"}).status_code, 302)
        self.assertFalse(OAuthApp.objects.get().disabled)
        self.assertEqual(self.api(existing["access_token"]).status_code, 401)
        self.assertEqual(self.exchange(*pending).json()["error"], "invalid_grant")
        self.assertEqual(self.token(grant_type="refresh_token", refresh_token=existing["refresh_token"]).json()["error"], "invalid_grant")
        self.assertTrue(self.tokens()["access_token"])
