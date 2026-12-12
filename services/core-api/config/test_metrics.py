from django.test import TestCase, override_settings


class MetricsTests(TestCase):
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
                     "demolens_render_agent_last_seen_seconds"):
            self.assertIn(name, body)
