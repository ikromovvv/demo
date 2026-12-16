from __future__ import annotations

import hashlib
import json

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from matches.analytics import _mine, _visible
from matches.coach import _match_findings, career_recommendations

from . import gateway, grounding, prompts
from .models import AiReport

MAX_MESSAGE = 600
MAX_HISTORY = 8
MAX_HISTORY_CHARS = 1000

ERROR_STATUS = {gateway.BudgetExceeded: 403, gateway.AiUnavailable: 503, gateway.AiRefused: 422, gateway.AiBusy: 503}


def _fail(e: gateway.AiError) -> Response:
    code = next((v for k, v in ERROR_STATUS.items() if isinstance(e, k)), 502)
    return Response({"code": e.code, "detail": str(e)}, status=code)


def _lang(request) -> str:
    return "uz" if request.data.get("lang") == "uz" else "en"


def _money(request) -> dict:
    return {"spent_usd": float(round(gateway.month_spend(request.user), 4)), "budget_usd": float(gateway.budget(request.user))}


class AiBase(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"


class UsageView(APIView):
    """GET ai/usage → this month's spend against the allowance (the UI shows it next to every AI button)."""

    def get(self, request):
        from django.conf import settings

        return Response({**_money(request), "enabled": settings.AI_ENABLED, "model": settings.AI_MODEL})


class ExplainView(AiBase):
    """POST ai/matches/<id>/explain {lang} → a short coach note phrased from this match's findings.

    The server recomputes the findings itself (the client cannot supply facts) and caches the note per exact findings,
    so reopening a match, or asking twice, costs nothing."""

    def post(self, request, match_id):
        match = _visible(request, match_id)
        stat = _mine(request.user).filter(match=match).first()
        if stat is None:
            raise ValidationError({"detail": "You are not in this match."})
        findings = _match_findings(match, stat)
        if not findings:
            raise ValidationError({"detail": "Nothing stood out in this match, so there is nothing to explain."})
        lang = _lang(request)
        payload = {"rounds_played": stat.rounds, "findings": findings}
        body = json.dumps(payload, sort_keys=True)
        key = hashlib.sha256(f"{lang}|{body}".encode()).hexdigest()
        saved = AiReport.objects.filter(user=request.user, match=match, lang=lang, input_hash=key).first()
        if saved:
            return Response({"text": saved.text, "cached": True, "ungrounded": grounding.check(saved.text, body)["ungrounded"], **_money(request)})
        try:
            c = gateway.complete(request.user, "explain", prompts.explain_system(lang),
                                 [{"role": "user", "content": prompts.EXPLAIN_TASK + "\n\nFindings (JSON):\n" + body}])
        except gateway.AiError as e:
            return _fail(e)
        verdict = grounding.check(c.text, body)
        if verdict["accusation"]:  # never show or cache an answer that accuses the player
            raise ValidationError({"detail": "The AI answer was discarded because it did not follow the coaching rules. Try again.", "code": "ai_unsafe"})
        AiReport.objects.update_or_create(user=request.user, match=match, lang=lang, input_hash=key, defaults={"text": c.text, "model": c.model[:48]})
        return Response({"text": c.text, "cached": False, "ungrounded": verdict["ungrounded"], **_money(request)})


def clean_history(raw) -> list[dict]:
    """Keep the last few user/assistant turns, trimmed, starting with a user turn; anything else is dropped."""
    out = []
    for m in raw if isinstance(raw, list) else []:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"].strip():
            out.append({"role": m["role"], "content": m["content"].strip()[:MAX_HISTORY_CHARS]})
    out = out[-MAX_HISTORY:]
    while out and out[0]["role"] != "user":
        out.pop(0)
    merged: list[dict] = []
    for m in out:  # the API accepts consecutive same-role turns, but merging keeps the transcript honest and short
        if merged and merged[-1]["role"] == m["role"]:
            merged[-1]["content"] += "\n" + m["content"]
        else:
            merged.append(m)
    return merged


class ChatView(AiBase):
    """POST ai/chat {message, history, lang, match_id?} → an answer grounded in the player's career coach data
    (and one match's findings when match_id is given). Nothing else about the player is sent."""

    def post(self, request):
        message = str(request.data.get("message") or "").strip()
        if not message:
            raise ValidationError({"message": "Write a question first."})
        if len(message) > MAX_MESSAGE:
            raise ValidationError({"message": f"Keep the question under {MAX_MESSAGE} characters."})
        career = career_recommendations(request.user)
        if not career["enough_data"]:
            raise ValidationError({"detail": "The coach needs at least 3 analysed matches before it can chat."})
        context = {"matches_analysed": career["analysed"], "recurring_issues": career["issues"], "recurring_strengths": career["strengths"],
                   "training_plan": career["plan"]}
        for k in ("issues", "strengths"):
            for item in context["recurring_" + k]:
                item.pop("match_ids", None)  # ids of our own rows mean nothing to the model
        mid = request.data.get("match_id")
        if mid is not None:
            match = _visible(request, mid)
            stat = _mine(request.user).filter(match=match).first()
            if stat is not None:
                context["this_match"] = {"rounds_played": stat.rounds, "findings": _match_findings(match, stat)}
        lang = _lang(request)
        history = clean_history(request.data.get("history"))
        messages = history + [{"role": "user", "content": message}]
        try:
            c = gateway.complete(request.user, "chat", prompts.chat_system(lang, json.dumps(context, sort_keys=True)), messages, max_tokens=1500)
        except gateway.AiError as e:
            return _fail(e)
        evidence = json.dumps(context, sort_keys=True) + " " + message + " " + " ".join(m["content"] for m in history)
        verdict = grounding.check(c.text, evidence)
        if verdict["accusation"]:
            raise ValidationError({"detail": "The AI answer was discarded because it did not follow the coaching rules. Try again.", "code": "ai_unsafe"})
        return Response({"reply": c.text, "ungrounded": verdict["ungrounded"], **_money(request)}, status=status.HTTP_200_OK)
