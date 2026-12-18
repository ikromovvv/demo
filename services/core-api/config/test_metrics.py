from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import User
from matches.clips import RENDER_OPERATOR_LAST_SEEN_KEY
from matches.models import Clip, Demo
from matches.test_crosscheck import STEAM, make_match


class MetricsTests(TestCase):
    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id()}}))

    @override_settings(METRICS_TOKEN="")
    def test_closed_without_token(self):
        self.assertEqual(self.client.get("/api/v1/metrics").status_code, 403)
        with override_settings(METRICS_TOKEN="m-token"):
            self.assertEqual(self.client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer wrong").status_code, 403)

    @override_settings(METRICS_TOKEN="m-token")
    def test_exposes_queue_and_agent_gauges(self):
        r = self.client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer m-token")
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        for name in ("demolens_demos{status=\"failed\"}", "demolens_clips{status=\"queued\"}",
                     "demolens_render_queue_oldest_seconds", "demolens_render_stuck_jobs",
                     "demolens_render_agent_last_seen_seconds",
                     "demolens_parse_recovery_due 0\n",
                     "demolens_parse_expired_leases 0\n",
                     "demolens_parse_overdue_retries 0\n",
                     "# TYPE demolens_render_operator_last_seen_seconds gauge",
                     "demolens_render_operator_last_seen_seconds -1\n"):
            self.assertIn(name, body)

    @override_settings(METRICS_TOKEN="m-token")
    def test_parser_metrics_count_only_recovery_eligible_jobs_without_identifiers(self):
        now = timezone.now()
        later = now + timedelta(seconds=1)
        grace_cutoff = now - timedelta(seconds=60)
        rows = [
            (Demo.Status.DOWNLOADED, grace_cutoff, None, None),
            (Demo.Status.DOWNLOADED, grace_cutoff + timedelta(microseconds=1), None, None),
            (Demo.Status.PARSING, now, now, None),
            (Demo.Status.PARSING, now, None, now),
            (Demo.Status.PARSING, now, None, later),
            (Demo.Status.PARSING, now, later, None),
            (Demo.Status.PARSING, now, now, later),
            (Demo.Status.PARSING, now, later, now),
            (Demo.Status.PARSING, now, None, None),
            (Demo.Status.ANALYZED, now, now, now),
            (Demo.Status.FAILED, now, now, now),
        ]
        for i, (status, created, lease, retry) in enumerate(rows):
            demo = Demo.objects.create(
                status=status, sha256=f"{i + 16:064x}", size_bytes=12, original_name="private-parse.dem",
                error="private parser error", parse_lease_until=lease, parse_retry_at=retry,
                parse_notification_pending=(status == Demo.Status.ANALYZED),
            )
            Demo.objects.filter(pk=demo.pk).update(created_at=created)

        with patch("django.utils.timezone.now", return_value=now):
            with CaptureQueriesContext(connection) as queries:
                denied = self.client.get("/api/v1/metrics")
            self.assertEqual(denied.status_code, 403)
            self.assertFalse(any("parse_lease_until" in q["sql"] for q in queries))
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer m-token")

        self.assertEqual(response.status_code, 200)
        parser_queries = [q["sql"] for q in queries if "parse_lease_until" in q["sql"]]
        self.assertEqual(len(parser_queries), 1)
        self.assertIn("COUNT(", parser_queries[0])
        samples = response.content.decode().splitlines()
        for name, count in (("recovery_due", 4), ("expired_leases", 1), ("overdue_retries", 1)):
            self.assertIn(f"# TYPE demolens_parse_{name} gauge", samples)
            self.assertIn(f"demolens_parse_{name} {count}", samples)
        for private in ("private-parse.dem", "private parser error", demo.sha256):
            self.assertNotContains(response, private)

    @override_settings(METRICS_TOKEN="m-token")
    def test_operator_age_changes_independently_of_generic_agent_age(self):
        cache.set(RENDER_OPERATOR_LAST_SEEN_KEY, 1000, None)
        cache.set("render-agent-last-seen", 1010, None)
        for now, operator_age, agent_age in [(1010, 10, 0), (1360, 360, 350)]:
            with self.subTest(now=now), patch("config.observability.time.time", return_value=now):
                r = self.client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer m-token")
                self.assertEqual(r.status_code, 200)
                body = r.content.decode()
                self.assertIn(f"demolens_render_operator_last_seen_seconds {operator_age}\n", body)
                self.assertIn(f"demolens_render_agent_last_seen_seconds {agent_age}\n", body)

    def assert_operator_gauges(self, **expected):
        response = self.client.get("/api/v1/metrics", HTTP_AUTHORIZATION="Bearer m-token")
        self.assertEqual(response.status_code, 200)
        samples = response.content.decode().splitlines()
        for name, value in expected.items():
            self.assertIn(f"demolens_render_operator_{name} {value}", samples)
        return response

    @override_settings(METRICS_TOKEN="m-token", RENDER_OPERATOR_MAX_ACTIVE="2", RENDER_OPERATOR_MAX_ACTIVE_CREDITS="9")
    def test_operator_capacity_counts_operator_and_legacy_claims(self):
        owner = User.objects.create_user("metrics-user", email="metrics-user@example.test")
        match = make_match(owner, "private.dem", (10, 8, 2))
        for status, operator, cost in (
            (Clip.Status.RENDERING, True, 5),
            (Clip.Status.RENDERING, None, 3),
            (Clip.Status.RENDERING, False, 6),
            (Clip.Status.QUEUED, None, 8),
            (Clip.Status.QUEUED, True, 9),
            (Clip.Status.QUEUED, False, 10),
            (Clip.Status.FAILED, True, 15),
        ):
            Clip.objects.create(
                match=match, requested_by=owner, kind=Clip.Kind.ROUND, round_number=1,
                steamid=STEAM, player_name="private-player", start_tick=100, end_tick=900,
                status=status, operator_claim=operator, credit_cost=cost,
            )
        response = self.assert_operator_gauges(
            active_jobs=2, active_credits=8, capacity_enabled=1, capacity_valid=1,
            max_active_jobs=2, max_active_credits=9, queued_above_credit_limit=1,
        )
        for sensitive in ("metrics-user", "private.dem", "private-player", STEAM):
            self.assertNotContains(response, sensitive)

    @override_settings(METRICS_TOKEN="m-token")
    def test_operator_capacity_config_states(self):
        for active, credits, enabled, valid, max_jobs, max_credits, above in (
            (None, None, 0, 1, -1, -1, -1),
            ("2", None, 1, 0, -1, -1, -1),
            ("2", "invalid-private-value", 1, 0, -1, -1, -1),
            ("0", "0", 1, 1, 0, 0, 0),
        ):
            with self.subTest(active=active, credits=credits), override_settings(
                RENDER_OPERATOR_MAX_ACTIVE=active,
                RENDER_OPERATOR_MAX_ACTIVE_CREDITS=credits,
            ):
                response = self.assert_operator_gauges(
                    active_jobs=0, active_credits=0, capacity_enabled=enabled, capacity_valid=valid,
                    max_active_jobs=max_jobs, max_active_credits=max_credits, queued_above_credit_limit=above,
                )
                self.assertNotContains(response, "invalid-private-value")
