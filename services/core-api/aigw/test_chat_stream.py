import json
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from accounts.models import User
from matches.test_analytics import make_match

from . import gateway
from .models import AiUsage


@override_settings(
    AI_ENABLED=True,
    AI_CHAT_STREAM_ENABLED=True,
    AI_MONTHLY_BUDGET_USD="1",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "chat-stream-tests"}},
)
class ChatStreamTests(TransactionTestCase):
    path = "/api/v1/ai/chat"

    def setUp(self):
        self.user = User.objects.create_user("stream-coach")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        cache.clear()
        career = {"enough_data": True, "analysed": 3, "issues": [], "strengths": [], "plan": []}
        patcher = patch("aigw.views.career_recommendations", return_value=career)
        patcher.start()
        self.addCleanup(patcher.stop)

    def request_stream(self, **fields):
        return self.client.post(
            self.path, {"message": "What should I practise?", "stream": True, **fields}, format="json",
        )

    def completion(self, text="Mashqni bugun boshlang."):
        return gateway.Completion(text=text, model="fake", input_tokens=20, output_tokens=24)

    def fake_provider(self, completion=None):
        def stream(**kwargs):
            yield 3
            yield 10
            yield completion or self.completion()

        provider = Mock(stream=Mock(side_effect=stream))
        provider.name = "fake"
        return provider

    def test_stream_shares_grounding_and_delivers_only_checked_text(self):
        provider = self.fake_provider()
        with (
            patch("aigw.gateway.make_provider", return_value=provider),
            patch("aigw.gateway.complete", side_effect=AssertionError("Stream must use its provider once")),
        ):
            response = self.request_stream(lang="uz")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/x-ndjson; charset=utf-8")
            self.assertEqual(response["Cache-Control"], "no-store, no-transform")
            self.assertEqual(response["X-Accel-Buffering"], "no")
            events = list(map(json.loads, response.streaming_content))
            response.close()
        self.assertEqual(events[0], {"type": "start"})
        self.assertEqual(events[1], {"type": "progress", "characters": 3})
        self.assertTrue(all(set(event) == {"type", "characters"} for event in events[1:-1]))
        self.assertEqual(events[-1], {
            "type": "done", "reply": "Mashqni bugun boshlang.", "ungrounded": [], "spent_usd": 0.0006, "budget_usd": 1.0,
        })
        provider.stream.assert_called_once()
        usage = AiUsage.objects.get()
        self.assertEqual((usage.input_tokens, usage.output_tokens), (20, 24))

    def test_unsafe_final_fragment_is_discarded_without_exposing_text(self):
        provider = self.fake_provider(self.completion("Good start. You used an aimbot."))
        with patch("aigw.gateway.make_provider", return_value=provider):
            response = self.request_stream()
            events = list(map(json.loads, response.streaming_content))
            response.close()
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["code"], "ai_unsafe")
        self.assertNotIn("aimbot", json.dumps(events))
        self.assertNotIn("Good start", json.dumps(events))
        self.assertEqual(AiUsage.objects.count(), 1)

    def test_close_before_first_provider_event_does_not_start_provider(self):
        with patch("aigw.gateway.make_provider") as upstream:
            response = self.request_stream()
            self.assertEqual(json.loads(next(iter(response.streaming_content))), {"type": "start"})
            response.close()
            upstream.assert_not_called()
        self.assertFalse(AiUsage.objects.exists())

    def test_close_after_progress_finishes_accounting_once(self):
        provider = self.fake_provider()
        with patch("aigw.gateway.make_provider", return_value=provider):
            response = self.request_stream()
            stream = iter(response.streaming_content)
            self.assertEqual(json.loads(next(stream))["type"], "start")
            self.assertEqual(json.loads(next(stream))["type"], "progress")
            self.assertFalse(AiUsage.objects.exists())
            response.close()
            response.close()
            provider.stream.assert_called_once()
        self.assertEqual(AiUsage.objects.count(), 1)

    def test_budget_disabled_and_refusal_terminate_without_retry(self):
        refused = self.completion()
        refused.refused = True
        provider = self.fake_provider(refused)
        with patch("aigw.gateway.make_provider", return_value=provider):
            with override_settings(AI_ENABLED=False):
                self.assert_stream_error("unavailable")
            self.assert_stream_error("refused")
            self.assertTrue(AiUsage.objects.get().refused)
            AiUsage.objects.update(cost_usd=1)
            self.assert_stream_error("budget")
        provider.stream.assert_called_once()

    def test_budget_uses_committed_plan_when_stream_starts_after_downgrade(self):
        self.user.role = User.Role.PRO
        self.user.save(update_fields=["role"])
        usage = AiUsage.objects.create(user=self.user, kind="chat", provider="fake", model="fake", cost_usd=2)
        provider = self.fake_provider()
        with patch("aigw.gateway.make_provider", return_value=provider) as make_provider:
            response = self.request_stream()
            stream = iter(response.streaming_content)
            self.assertEqual(json.loads(next(stream)), {"type": "start"})
            User.objects.filter(pk=self.user.pk).update(role=User.Role.USER)
            events = list(map(json.loads, stream))
            response.close()
            self.assertEqual([(event["type"], event.get("code")) for event in events], [("error", "budget")])
            make_provider.assert_not_called()
            self.assertEqual(list(AiUsage.objects.values_list("pk", "cost_usd")), [(usage.pk, usage.cost_usd)])

            User.objects.filter(pk=self.user.pk).update(role=User.Role.PRO)
            response = self.request_stream()
            events = list(map(json.loads, response.streaming_content))
            response.close()
        self.assertEqual((events[-1]["type"], events[-1]["budget_usd"]), ("done", 5.0))
        provider.stream.assert_called_once()

    def test_suspended_after_stream_start_never_calls_provider(self):
        with patch("aigw.gateway.make_provider") as make_provider:
            response = self.request_stream()
            stream = iter(response.streaming_content)
            self.assertEqual(json.loads(next(stream)), {"type": "start"})
            User.objects.filter(pk=self.user.pk).update(is_active=False)
            events = list(map(json.loads, stream))
            response.close()
        self.assertEqual([(event["type"], event.get("code")) for event in events], [("error", "unavailable")])
        make_provider.assert_not_called()
        self.assertFalse(AiUsage.objects.filter(user=self.user).exists())

    def assert_stream_error(self, code):
        response = self.request_stream()
        events = list(map(json.loads, response.streaming_content))
        response.close()
        self.assertEqual(events[0], {"type": "start"})
        self.assertEqual((events[-1]["type"], events[-1]["code"]), ("error", code))

    def test_upstream_ending_without_completion_never_reports_success(self):
        with patch("aigw.gateway.stream_complete", return_value=(count for count in (3, 20))):
            response = self.request_stream()
            events = list(map(json.loads, response.streaming_content))
            response.close()
        self.assertEqual(events[-1]["type"], "error")

    def test_provider_error_does_not_expose_upstream_detail(self):
        with patch("aigw.gateway.stream_complete", side_effect=gateway.AiError("private upstream detail")):
            response = self.request_stream()
            events = list(map(json.loads, response.streaming_content))
            response.close()
        self.assertEqual((events[-1]["type"], events[-1]["code"]), ("error", "ai_error"))
        self.assertNotIn("private upstream detail", json.dumps(events))

    def test_validation_and_authentication_happen_before_stream(self):
        with patch("aigw.gateway.stream_complete") as upstream:
            invalid = self.request_stream(message="")
            self.assertEqual(invalid.status_code, 400)
            self.assertFalse(invalid.streaming)
            self.client.force_authenticate(user=None)
            unauthorized = self.request_stream()
            self.assertEqual(unauthorized.status_code, 401)
            upstream.assert_not_called()

    def test_match_visibility_and_throttling_happen_before_stream(self):
        other = User.objects.create_user("other-player", email="other@example.test")
        match = make_match(other, "private.dem", (13, 5, 1))
        with patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"ai": "1/minute"}):
            with patch("aigw.gateway.make_provider") as upstream:
                invisible = self.request_stream(match_id=match.pk)
                self.assertEqual(invisible.status_code, 404)
                self.assertFalse(invisible.streaming)
                over_limit = self.request_stream()
                self.assertEqual(over_limit.status_code, 429)
                self.assertFalse(over_limit.streaming)
                upstream.assert_not_called()

    def test_json_for_default_clients_and_disabled_flag(self):
        normal = {"reply": self.completion().text, "ungrounded": [], "spent_usd": 0.0, "budget_usd": 1.0}
        with patch("aigw.gateway.complete", return_value=self.completion()) as complete:
            without_flag = self.client.post(self.path, {"message": "hello"}, format="json")
            self.assertEqual(without_flag.json(), normal)
            self.assertEqual(self.request_stream(stream="true").json(), normal)
            with override_settings(AI_CHAT_STREAM_ENABLED=False):
                self.assertEqual(self.request_stream().json(), normal)
            self.assertEqual(complete.call_count, 3)
