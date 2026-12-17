"""Regression coverage for manually authored examples and simulated provider accounting."""

import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings

from . import gateway, grounding, prompts
from .evaluation import evaluate
from .models import AiUsage


LANGUAGES = {"en", "uz", "ru", "tr", "es", "pt", "de", "fr"}
DATASET = Path(__file__).resolve().parent / "fixtures" / "synthetic_multilingual_coach.json"


def synthetic_cases():
    return json.loads(DATASET.read_text(encoding="utf-8"))


class MultilingualEvaluationTests(SimpleTestCase):
    def test_synthetic_cases_agree_with_expected_flags_in_all_eight_languages(self):
        cases = synthetic_cases()
        report = evaluate(cases)
        self.assertEqual(set(report["groups"]), LANGUAGES)
        self.assertEqual(len({case["id"] for case in cases}), len(cases))
        for row in report["cases"]:
            with self.subTest(case=row["id"]):
                self.assertTrue(row["checks_agree"])
                self.assertNotIn("answer", row)
                self.assertNotIn("evidence", row)
        for language in sorted(LANGUAGES):
            with self.subTest(language=language):
                group = report["groups"][language]["synthetic"]
                self.assertEqual(group["cases"], 4)
                self.assertEqual(group["grounding_agreements"], 4)
                self.assertEqual(group["provider_latency_samples"], 0)
                self.assertIsNone(group["median_provider_latency_ms"])
                self.assertEqual(group["price_samples"], 0)
                self.assertIsNone(group["median_billed_usd"])
                self.assertEqual(group["expert_reviews"], 0)
                self.assertIsNone(group["expert_accepted"])

    def test_zero_measurements_count_as_samples(self):
        case = synthetic_cases()[0]
        report = evaluate([
            case,
            {**case, "id": "explicit-none", "provider_latency_ms": None, "billed_usd": None},
            {**case, "id": "simulated-zero", "provider_latency_ms": 0, "billed_usd": 0},
        ])
        group = report["groups"]["en"]["synthetic"]
        self.assertEqual(group["provider_latency_samples"], 1)
        self.assertEqual(group["median_provider_latency_ms"], 0)
        self.assertEqual(group["price_samples"], 1)
        self.assertEqual(group["median_billed_usd"], 0)


@override_settings(AI_ENABLED=True, AI_MONTHLY_BUDGET_USD="1", AI_MODEL="claude-sonnet-5-5")
class MultilingualUsageTests(TestCase):
    def test_every_completion_records_one_charge_even_when_the_answer_is_discarded(self):
        user = get_user_model().objects.create_user(username="synthetic-coach")
        provider = Mock(name="simulated-provider")
        provider.name = "anthropic"
        cases = [case for case in synthetic_cases() if case["expected_accusation"]]
        # At the configured Sonnet rates, 400 input + 110 output + 300 cache reads + 50 cache writes.
        expected_cost = Decimal("0.002055")

        for count, case in enumerate(cases, start=1):
            with self.subTest(language=case["language"]):
                provider.complete.return_value = gateway.Completion(
                    text=case["answer"],
                    model="claude-sonnet-5-5",
                    input_tokens=400,
                    output_tokens=110,
                    cache_read_tokens=300,
                    cache_write_tokens=50,
                    request_id=case["id"],
                )
                completion = gateway.complete(
                    user, "chat", prompts.chat_system(case["language"], case["evidence"]),
                    [{"role": "user", "content": "Next?"}],
                    provider=provider,
                )
                self.assertTrue(grounding.check(completion.text, case["evidence"])["accusation"])
                row = AiUsage.objects.get(user=user, request_id=case["id"])
                self.assertEqual(row.kind, "chat")
                self.assertEqual(row.cost_usd, expected_cost)
                self.assertEqual(
                    (row.input_tokens, row.output_tokens, row.cache_read_tokens, row.cache_write_tokens),
                    (400, 110, 300, 50),
                )
                self.assertEqual(AiUsage.objects.filter(user=user).count(), count)
                self.assertEqual(gateway.month_spend(user), expected_cost * count)

        self.assertEqual(provider.complete.call_count, len(LANGUAGES))
