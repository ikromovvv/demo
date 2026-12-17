from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from matches.clips import RENDER_OPERATOR_LAST_SEEN_KEY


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
                     "# TYPE demolens_render_operator_last_seen_seconds gauge",
                     "demolens_render_operator_last_seen_seconds -1\n"):
            self.assertIn(name, body)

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
