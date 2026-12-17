import json
from decimal import Decimal
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

from django.test import TestCase, override_settings

from accounts.models import User

from . import gateway
from .evaluation import evaluate
from .models import AiUsage
from .openai_compatible import _NoRedirect


@override_settings(
    AI_PROVIDER="openai_compatible", AI_OPENAI_ENABLED="1", AI_MODEL="approved-model",
    AI_OPENAI_ENDPOINT="https://provider.invalid/v1/chat/completions", AI_OPENAI_API_KEY="fixture-key",
    AI_OPENAI_INPUT_USD_PER_MTOK="1.5", AI_OPENAI_OUTPUT_USD_PER_MTOK="2.5", AI_OPENAI_SERVED_MODEL="snapshot",
)
class OpenAICompatibleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("openai-fixture", email="openai-fixture@example.com")
        context = patch("aigw.openai_compatible.build_opener")
        self.opener = self.enterContext(context).return_value
        self.model_response = {
            "id": "req_123", "model": "snapshot",
            "choices": [{"message": {"content": "Review opening duels."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2000, "completion_tokens": 1000},
        }

    def complete(self):
        self.opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(self.model_response).encode()
        return gateway.complete(self.user, "chat", "Evidence", [{"role": "user", "content": "Explain"}])

    def test_opted_in_request_bill_and_response(self):
        self.assertEqual(self.complete().text, "Review opening duels.")
        request, = self.opener.open.call_args.args
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-key")
        self.assertEqual(json.loads(request.data), {
            "model": "approved-model", "messages": [{"role": "system", "content": "Evidence"},
                                                       {"role": "user", "content": "Explain"}],
            "max_completion_tokens": 1500, "store": False, "stream": False,
        })
        self.assertEqual(self.opener.open.call_args.kwargs["timeout"], 30)
        row = AiUsage.objects.get()
        self.assertEqual((row.provider, row.model, row.cost_usd), ("openai_compat", "snapshot", Decimal("0.005500")))

    def test_config_fails_closed_without_network(self):
        for kwargs in [
            {"AI_OPENAI_ENABLED": "0"},
            {"AI_OPENAI_API_KEY": ""},
            {"AI_OPENAI_ENDPOINT": "http://provider.invalid/v1/chat/completions"},
            {"AI_OPENAI_ENDPOINT": "https://user@provider.invalid/v1/chat/completions"},
            {"AI_OPENAI_ENDPOINT": "https://provider.invalid/v1/chat/completions?redirect=true"},
            {"AI_OPENAI_INPUT_USD_PER_MTOK": "NaN"},
            {"AI_OPENAI_OUTPUT_USD_PER_MTOK": ""},
            {"AI_PROVIDER": "wrong-provider"},
        ]:
            with self.subTest(kwargs=kwargs), override_settings(**kwargs), self.assertRaises(gateway.AiUnavailable):
                self.complete()
        self.opener.open.assert_not_called()

    @override_settings(AI_MONTHLY_BUDGET_USD=0)
    def test_budget_blocks_before_network(self):
        with self.assertRaises(gateway.BudgetExceeded):
            self.complete()
        self.opener.open.assert_not_called()

    def test_status_and_redirect_errors_do_not_leak_response(self):
        request = Request("https://provider.invalid/v1/chat/completions")
        self.assertIsNone(_NoRedirect().redirect_request(request, None, 307, "", {}, "https://other.invalid/"))
        for code, expected in [(307, gateway.AiError), (429, gateway.AiBusy), (401, gateway.AiUnavailable)]:
            with self.subTest(code=code), self.assertRaises(expected) as exc:
                self.opener.open.side_effect = HTTPError(request.full_url, code, "private body", {}, None)
                self.complete()
            self.assertNotIn("private body", str(exc.exception))

    def test_refusal_is_billed(self):
        self.model_response["choices"][0]["message"] = {"content": None, "refusal": "Cannot answer"}
        with self.assertRaises(gateway.AiRefused):
            self.complete()
        self.assertTrue(AiUsage.objects.get().refused)

    def test_malformed_answer_with_confirmed_usage_is_billed(self):
        for choices in ([], [{"message": {"content": ["private response"]}, "finish_reason": "stop"}]):
            with self.subTest(choices=choices):
                self.model_response["choices"] = choices
                with self.assertRaisesRegex(gateway.AiError, r"^The AI provider returned an invalid response\.$"):
                    self.complete()
                row = AiUsage.objects.get()
                self.assertTrue(row.refused)
                self.assertEqual((row.request_id, row.input_tokens, row.output_tokens), ("req_123", 2000, 1000))
                self.assertEqual(gateway.month_spend(self.user), Decimal("0.005500"))
                row.delete()

    def test_unpriced_model_or_invalid_usage_fails_closed(self):
        self.model_response["model"] = "different-model"
        with self.assertRaises(gateway.AiError):
            self.complete()
        self.model_response["model"] = "snapshot"
        self.model_response["usage"]["prompt_tokens"] = -1
        with self.assertRaises(gateway.AiError):
            self.complete()
        self.assertFalse(AiUsage.objects.exists())


class EvaluationTests(TestCase):
    def test_rejects_invalid_measurements_and_labels(self):
        case = {"id": "en-1", "language": "en", "model": "fixture", "evidence": "ADR 80.5",
                "answer": "ADR was 95.", "expected_ungrounded": ["95"], "expected_accusation": False}
        invalid_numbers = [True, "1.0", -0.1, float("nan"), float("inf"), 10**500]
        for field, values in {
            "provider_latency_ms": invalid_numbers,
            "billed_usd": invalid_numbers,
            "expected_ungrounded": [None, "95", [95]],
            "expected_accusation": [None, 0, "false"],
            "expert_acceptable": [0, 1, "false"],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    evaluate([{**case, field: value}])

        report = evaluate([{**case, "provider_latency_ms": 0, "billed_usd": 0.005, "expert_acceptable": False}])
        group = report["groups"]["en"]["fixture"]
        self.assertEqual((group["median_provider_latency_ms"], group["median_billed_usd"]), (0, 0.005))
        self.assertEqual((group["expert_reviews"], group["expert_accepted"]), (1, 0))

    def test_independent_labels_and_missing_real_costs(self):
        cases = [
            {"id": "en-1", "language": "en", "model": "fixture", "evidence": "ADR 80.5",
             "answer": "ADR was 95.", "expected_ungrounded": ["95"], "expected_accusation": False},
            {"id": "uz-1", "language": "uz", "model": "fixture", "evidence": "KAST 45",
             "answer": "KAST 45.", "expected_ungrounded": [], "expected_accusation": False},
        ]
        report = evaluate(cases)
        for lang in ("en", "uz"):
            self.assertEqual(report["groups"][lang]["fixture"]["grounding_agreements"], 1)
            self.assertIsNone(report["groups"][lang]["fixture"]["median_provider_latency_ms"])
            self.assertIsNone(report["groups"][lang]["fixture"]["median_billed_usd"])
            self.assertIsNone(report["groups"][lang]["fixture"]["expert_accepted"])
        self.assertNotIn("answer", report["cases"][0])
