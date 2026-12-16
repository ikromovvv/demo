from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from matches.models import MatchPositions, PlayerMatchStat
from matches.test_analytics import STEAM, make_match

from . import gateway
from .models import AiReport, AiUsage
from .views import clean_history


class FakeProvider:
    name = "fake"

    def __init__(self, text="Coach says hello.", refused=False, fail=None, tokens=(1000, 500)):
        self.text, self.refused, self.fail, self.tokens, self.calls = text, refused, fail, tokens, []

    def complete(self, *, model, system, messages, max_tokens, effort):
        self.calls.append({"model": model, "system": system, "messages": messages, "max_tokens": max_tokens, "effort": effort})
        if self.fail:
            raise self.fail
        return gateway.Completion(text="" if self.refused else self.text, model=model, input_tokens=self.tokens[0],
                                  output_tokens=self.tokens[1], request_id="req_test", refused=self.refused)


class GatewayTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("g", email="g@example.com", password="x" * 12)

    def test_cost_uses_the_model_price_and_unknown_models_are_not_free(self):
        c = gateway.Completion(text="x", model="claude-opus-5-5", input_tokens=1_000_000, output_tokens=1_000_000, cache_read_tokens=1_000_000)
        self.assertEqual(gateway.cost_usd("claude-opus-5-5", c), Decimal("24.200000"))  # 4 + 20 + 0.20
        self.assertGreater(gateway.cost_usd("some-new-model", c), 0)

    def test_call_is_recorded_with_its_cost(self):
        p = FakeProvider(tokens=(2000, 1000))
        gateway.complete(self.u, "explain", "sys", [{"role": "user", "content": "hi"}], provider=p)
        row = AiUsage.objects.get()
        self.assertEqual((row.kind, row.input_tokens, row.output_tokens, row.request_id), ("explain", 2000, 1000, "req_test"))
        self.assertEqual(row.cost_usd, Decimal("0.028000"))  # 2000*4/1e6 + 1000*20/1e6
        self.assertEqual(p.calls[0]["effort"], "low")

    @override_settings(AI_MONTHLY_BUDGET_USD=0.01)
    def test_budget_blocks_before_calling_the_provider(self):
        gateway.complete(self.u, "chat", "s", [{"role": "user", "content": "a"}], provider=FakeProvider(tokens=(1000, 1000)))  # $0.024
        p = FakeProvider()
        with self.assertRaises(gateway.BudgetExceeded):
            gateway.complete(self.u, "chat", "s", [{"role": "user", "content": "b"}], provider=p)
        self.assertEqual(p.calls, [])  # never reached the paid API

    @override_settings(AI_ENABLED=False)
    def test_switched_off(self):
        with self.assertRaises(gateway.AiUnavailable):
            gateway.complete(self.u, "chat", "s", [], provider=FakeProvider())

    def test_refusal_is_billed_and_reported(self):
        with self.assertRaises(gateway.AiRefused):
            gateway.complete(self.u, "chat", "s", [{"role": "user", "content": "x"}], provider=FakeProvider(refused=True))
        self.assertTrue(AiUsage.objects.get().refused)  # tokens were spent, so the row stays

    def test_anthropic_provider_maps_sdk_errors_and_never_sends_banned_params(self):
        import anthropic
        import httpx2 as httpx

        resp = httpx.Response(401, request=httpx.Request("POST", "https://x"))
        client = mock.Mock()
        client.beta.messages.create.side_effect = anthropic.AuthenticationError("bad", response=resp, body=None)
        with self.assertRaises(gateway.AiUnavailable):
            gateway.AnthropicProvider(client).complete(model="claude-opus-5-5", system="s", messages=[], max_tokens=10, effort="low")
        client.beta.messages.create.side_effect = TypeError("Could not resolve authentication method")
        with self.assertRaises(gateway.AiUnavailable):
            gateway.AnthropicProvider(client).complete(model="claude-opus-5-5", system="s", messages=[], max_tokens=10, effort="low")
        ok = mock.Mock(content=[mock.Mock(type="text", text=" hi ")], usage=mock.Mock(input_tokens=5, output_tokens=7, cache_read_input_tokens=0,
                       cache_creation_input_tokens=0), stop_reason="end_turn", model="claude-opus-5-5", _request_id="req_1")
        client.beta.messages.create.side_effect = None
        client.beta.messages.create.return_value = ok
        c = gateway.AnthropicProvider(client).complete(model="claude-opus-5-5", system="s", messages=[{"role": "user", "content": "q"}], max_tokens=10, effort="low")
        self.assertEqual((c.text, c.input_tokens, c.output_tokens, c.refused), ("hi", 5, 7, False))
        kw = client.beta.messages.create.call_args.kwargs
        for banned in ("temperature", "top_p", "top_k", "tool_choice", "thinking"):
            self.assertNotIn(banned, kw)
        self.assertEqual(kw["output_config"], {"effort": "low"})
        self.assertEqual(kw["fallbacks"], "default")


class ApiTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("ai", email="ai@example.com", password="x" * 12, steam_id=STEAM)
        self.c = APIClient()
        self.c.force_authenticate(self.u)
        self.fake = FakeProvider()
        patcher = mock.patch("aigw.gateway.make_provider", return_value=self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def match(self, name="1-ai.dem", kast=40.0):
        m = make_match(self.u, name, (13, 5, 1))
        PlayerMatchStat.objects.filter(match=m, steamid=STEAM).update(kast_pct=kast, rounds=24)
        MatchPositions.objects.create(match=m, data={"rounds": {}, "utility": {}})
        return m

    def test_explain_sends_only_findings_and_caches_the_answer(self):
        m = self.match()
        r = self.c.post(f"/api/v1/ai/matches/{m.id}/explain", {"lang": "uz"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["text"], r.json()["cached"]), ("Coach says hello.", False))
        call = self.fake.calls[0]
        self.assertIn("Uzbek", call["system"])
        user_text = call["messages"][0]["content"]
        self.assertIn("low_kast", user_text)
        for private in ("ai@example.com", STEAM, "1-ai.dem"):
            self.assertNotIn(private, call["system"] + user_text)  # no identifiers go to the provider
        again = self.c.post(f"/api/v1/ai/matches/{m.id}/explain", {"lang": "uz"}, format="json").json()
        self.assertTrue(again["cached"])
        self.assertEqual(len(self.fake.calls), 1)  # the second ask was free
        self.assertEqual((AiReport.objects.count(), AiUsage.objects.count()), (1, 1))

    def test_explain_with_nothing_to_say_spends_nothing(self):
        m = self.match(kast=70.0)
        self.assertEqual(self.c.post(f"/api/v1/ai/matches/{m.id}/explain", {}, format="json").status_code, 400)
        self.assertEqual(self.fake.calls, [])

    def test_explain_is_private_to_the_players_own_matches(self):
        m = self.match()
        other = APIClient()
        other.force_authenticate(User.objects.create_user("x", email="x@example.com", password="x" * 12))
        self.assertEqual(other.post(f"/api/v1/ai/matches/{m.id}/explain", {}, format="json").status_code, 404)

    @override_settings(AI_MONTHLY_BUDGET_USD=0.0)
    def test_budget_error_is_a_clear_403(self):
        m = self.match()
        r = self.c.post(f"/api/v1/ai/matches/{m.id}/explain", {}, format="json")
        self.assertEqual((r.status_code, r.json()["code"]), (403, "budget"))

    def test_provider_failures_become_503_and_422(self):
        m = self.match()
        self.fake.fail = gateway.AiUnavailable("No AI credential is configured on the server.")
        r = self.c.post(f"/api/v1/ai/matches/{m.id}/explain", {}, format="json")
        self.assertEqual((r.status_code, r.json()["code"]), (503, "unavailable"))
        self.fake.fail, self.fake.refused = None, True
        self.assertEqual(self.c.post(f"/api/v1/ai/matches/{m.id}/explain", {}, format="json").status_code, 422)

    def test_chat_needs_data_and_validates_input(self):
        self.assertEqual(self.c.post("/api/v1/ai/chat", {"message": ""}, format="json").status_code, 400)
        self.assertEqual(self.c.post("/api/v1/ai/chat", {"message": "x" * 601}, format="json").status_code, 400)
        r = self.c.post("/api/v1/ai/chat", {"message": "what should I practise?"}, format="json")
        self.assertEqual(r.status_code, 400)  # no analysed matches yet
        self.assertEqual(self.fake.calls, [])

    def test_chat_is_grounded_and_trims_history(self):
        for i in range(3):
            self.match(f"1-c{i}.dem", kast=40.0)
        self.u.coach_drills.create(drill="low_kast")
        hist = [{"role": "assistant", "content": "stale"}] + [{"role": "user", "content": f"q{i}"} for i in range(12)]
        r = self.c.post("/api/v1/ai/chat", {"message": "what first?", "history": hist, "lang": "en"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        call = self.fake.calls[0]
        self.assertIn("low_kast", call["system"])
        for private_key in ("match_ids", "completed_drills", "completed_at"):
            self.assertNotIn(private_key, call["system"])
        self.assertEqual(call["messages"][0]["role"], "user")
        self.assertEqual(call["messages"][-1]["content"], "what first?")
        self.assertLessEqual(len(call["messages"]), 2)  # same-role turns merged

    def test_usage_endpoint(self):
        gateway.complete(self.u, "chat", "s", [{"role": "user", "content": "a"}], provider=FakeProvider(tokens=(1000, 1000)))
        r = self.c.get("/api/v1/ai/usage").json()
        self.assertEqual((r["spent_usd"], r["budget_usd"], r["enabled"]), (0.024, 1.0, True))


class HistoryTests(TestCase):
    def test_clean_history(self):
        self.assertEqual(clean_history("nope"), [])
        h = [{"role": "system", "content": "evil"}, {"role": "assistant", "content": "a"}, {"role": "user", "content": " u1 "},
             {"role": "user", "content": "u2"}, {"role": "assistant", "content": ""}, {"role": "user", "content": 5}]
        self.assertEqual(clean_history(h), [{"role": "user", "content": "u1\nu2"}])
