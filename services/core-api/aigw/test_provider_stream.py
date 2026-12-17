import io
import json
from decimal import Decimal
from unittest import TestCase as UnitTestCase
from unittest.mock import patch

import anthropic
import httpx2
from django.test import TestCase, override_settings

from accounts.models import User
from .gateway import AiBusy, AiError, AiRefused, AnthropicProvider, BudgetExceeded, stream_complete
from .models import AiUsage
from .openai_compatible import OpenAICompatibleProvider
from .provider_stream import MAX_BYTES, sse_events


MODEL = "claude-sonnet-5-5"
EXPECTED = [{"role": "user", "content": "question"}]


def sse(*events):
    return b"".join(
        b"data: " + (json.dumps(event, ensure_ascii=False).encode() if isinstance(event, dict) else event) + b"\r\n\r\n"
        for event in events
    )


def anthropic_response(*, finish="end_turn", stop=True, output_tokens=12):
    events = [
        {"type": "message_start", "message": {"model": MODEL, "usage": {"input_tokens": 30, "output_tokens": 1}}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Salom "}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "do‘stim"}},
        {"type": "message_delta", "delta": {"stop_reason": finish}, "usage": {"output_tokens": output_tokens}},
    ]
    if stop:
        events.append({"type": "message_stop"})
    return sse(*events)


class TrackedBody(httpx2.SyncByteStream):
    def __init__(self, body):
        self.body = body
        self.closed = False

    def __iter__(self):
        for offset in range(0, len(self.body), 7):
            yield self.body[offset:offset + 7]

    def close(self):
        self.closed = True


class StreamFramingTests(UnitTestCase):
    def test_sse_discards_incomplete_frames_and_bounds_size(self):
        with patch("aigw.provider_stream.monotonic", return_value=0):
            self.assertEqual(list(sse_events(iter([b"data: {}\n"]), 1)), [])
            with self.assertRaises(AiError):
                list(sse_events(iter([b":" + b"x" * MAX_BYTES]), 1))

    def test_expired_deadline_rejects_a_buffered_frame(self):
        with patch("aigw.provider_stream.monotonic", side_effect=[0, 0, 0, 2]):
            events = sse_events(iter([sse(b"{}", b"{}")]), 1)
            self.assertEqual(next(events), b"{}")
            with self.assertRaises(AiBusy):
                next(events)


@override_settings(AI_ENABLED=True, AI_MODEL=MODEL)
class ProviderStreamTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("coach-stream")

    def events(self, provider):
        return stream_complete(self.user, "chat", "system", EXPECTED, provider=provider)

    def anthropic_provider(self, data):
        body = TrackedBody(data)
        requests = []

        def response(request):
            requests.append(request)
            return httpx2.Response(
                200, headers={"content-type": "text/event-stream", "request-id": "synthetic"},
                stream=body, request=request,
            )

        client = anthropic.Anthropic(
            api_key="synthetic-key", http_client=httpx2.Client(transport=httpx2.MockTransport(response)),
        )
        self.addCleanup(client.close)
        return AnthropicProvider(client), body, requests

    def test_anthropic_streams_real_progress_and_bills_once_before_delivering_answer(self):
        provider, body, requests = self.anthropic_provider(anthropic_response())
        events = self.events(provider)
        self.assertEqual(next(events), 6)
        self.assertFalse(body.closed)
        self.assertFalse(AiUsage.objects.exists())
        self.assertEqual(next(events), 13)
        self.assertEqual(next(events).text, "Salom do‘stim")
        self.assertTrue(body.closed)
        self.assertEqual(list(events), [])
        self.assertEqual(AiUsage.objects.count(), 1)
        row = AiUsage.objects.get()
        self.assertEqual((row.input_tokens, row.output_tokens, row.request_id), (30, 12, "synthetic"))
        self.assertEqual(len(requests), 1)
        self.assertTrue(json.loads(requests[0].content)["stream"])

    def test_anthropic_closes_an_unconfirmed_stream_when_consumer_cancels(self):
        provider, body, requests = self.anthropic_provider(anthropic_response())
        events = self.events(provider)
        self.assertEqual(next(events), 6)
        with self.assertLogs("aigw.gateway", level="WARNING") as logs:
            events.close()
        self.assertTrue(body.closed)
        self.assertFalse(AiUsage.objects.exists())
        self.assertEqual(len(requests), 1)
        self.assertNotIn("Salom", str(logs.output))

    def test_anthropic_records_confirmed_usage_even_if_stop_is_lost(self):
        provider, body, _ = self.anthropic_provider(anthropic_response(stop=False))
        with self.assertRaises(AiError):
            list(self.events(provider))
        self.assertTrue(body.closed)
        self.assertEqual(AiUsage.objects.get().output_tokens, 12)
        self.assertTrue(AiUsage.objects.get().refused)

    def test_anthropic_never_uses_initial_or_invalid_output_count(self):
        provider, _, _ = self.anthropic_provider(anthropic_response(output_tokens=False))
        with self.assertLogs("aigw.gateway", level="WARNING"), self.assertRaises(AiError):
            list(self.events(provider))
        self.assertFalse(AiUsage.objects.exists())

    def test_anthropic_refusal_is_billed_before_rejection(self):
        provider, _, _ = self.anthropic_provider(anthropic_response(finish="refusal"))
        with self.assertRaises(AiRefused):
            list(self.events(provider))
        self.assertTrue(AiUsage.objects.get().refused)

    def test_budget_is_checked_before_opening_the_upstream(self):
        provider, _, requests = self.anthropic_provider(anthropic_response())
        with patch("aigw.gateway.budget", return_value=Decimal(0)), self.assertRaises(BudgetExceeded):
            list(self.events(provider))
        self.assertEqual(requests, [])

    def test_openai_requires_done_but_bills_confirmed_usage_if_done_is_lost(self):
        provider = OpenAICompatibleProvider(
            "https://provider.test/chat/completions", "synthetic-key", Decimal("2"), Decimal("4"), MODEL,
        )
        identity = {"model": MODEL, "id": "answer"}
        data = sse(
            {**identity, "choices": [{"delta": {"content": "First "}, "finish_reason": None}]},
            {**identity, "choices": [{"delta": {"content": "second"}, "finish_reason": "stop"}]},
            {**identity, "choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 12}},
        )
        for ending in (b"", sse(b"[DONE]")):
            with self.subTest(done=bool(ending)):
                body = io.BytesIO(data + ending)
                with patch("aigw.openai_compatible.build_opener") as opener:
                    opener.return_value.open.return_value = body
                    events = self.events(provider)
                    self.assertEqual(next(events), 6)
                    self.assertEqual(next(events), 12)
                    if ending:
                        self.assertEqual(next(events).text, "First second")
                        events.close()
                    else:
                        with self.assertRaises(AiError):
                            next(events)
                    request = opener.return_value.open.call_args.args[0]
                    self.assertTrue(json.loads(request.data)["stream_options"]["include_usage"])
                    self.assertTrue(body.closed)
                self.assertEqual(AiUsage.objects.latest("id").cost_usd, Decimal("0.000148"))
        self.assertEqual(AiUsage.objects.count(), 2)

    def test_openai_bills_once_after_1500_frames_with_realistic_wire_overhead(self):
        provider = OpenAICompatibleProvider(
            "https://provider.test/chat/completions", "synthetic-key", Decimal("2"), Decimal("4"), MODEL,
        )
        identity = {
            "model": MODEL, "id": "answer", "object": "chat.completion.chunk",
            "created": 1730000000, "service_tier": "default", "system_fingerprint": "test-fingerprint",
        }
        events = [
            {**identity, "choices": [{"index": 0, "delta": {"content": "a"}, "finish_reason": None}],
             "usage": None, "obfuscation": "test-padding"}
            for _ in range(1500)
        ]
        events += [
            {**identity, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            {**identity, "choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 1500}},
        ]
        wire = sse(*events, b"[DONE]")
        self.assertGreater(len(wire), 256 * 1024)
        with patch("aigw.openai_compatible.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(wire)
            *progress, result = list(self.events(provider))
        self.assertEqual(progress, list(range(1, 1501)))
        self.assertEqual(result.text, "a" * 1500)
        self.assertEqual(AiUsage.objects.count(), 1)
        self.assertEqual(AiUsage.objects.get().output_tokens, 1500)

    def test_escaped_anthropic_text_limit_still_records_confirmed_usage(self):
        # Four upstream frames fit framing budgets but exceed the escaped downstream answer cap.
        data = anthropic_response()
        frames = sse(*[
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "\U0001f642" * 800}}
            for _ in range(4)
        ])
        start, rest = data.split(b"\r\n\r\n", 1)
        provider, body, _ = self.anthropic_provider(start + b"\r\n\r\n" + frames + rest)
        with self.assertRaises(AiError):
            list(self.events(provider))
        self.assertTrue(body.closed)
        self.assertEqual(AiUsage.objects.get().output_tokens, 12)
        self.assertTrue(AiUsage.objects.get().refused)
