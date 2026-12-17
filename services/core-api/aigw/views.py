from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from contextlib import closing

from django.conf import settings
from django.http import StreamingHttpResponse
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
LANG_TAG = re.compile(r"([a-z]{2})(?:-[a-z]{4})?(?:-(?:[a-z]{2}|[0-9]{3}))?", re.ASCII | re.I)
PROGRESS_INTERVAL_SECONDS = 0.1
UNSAFE_REPLY = "The AI answer was discarded because it did not follow the coaching rules. Try again."
logger = logging.getLogger(__name__)

ERROR_STATUS = {gateway.BudgetExceeded: 403, gateway.AiUnavailable: 503, gateway.AiRefused: 422, gateway.AiBusy: 503}
STREAM_ERROR_DETAILS = {
    gateway.BudgetExceeded.code: "Your monthly AI allowance is used up.",
    gateway.AiUnavailable.code: "AI coaching is unavailable on this server.",
    gateway.AiRefused.code: "The AI could not answer this request.",
    gateway.AiBusy.code: "The AI provider is busy. Try again shortly.",
}
STREAM_FAILED = "The AI chat could not finish. Try again."


def _fail(e: gateway.AiError) -> Response:
    code = next((v for k, v in ERROR_STATUS.items() if isinstance(e, k)), 502)
    return Response({"code": e.code, "detail": str(e)}, status=code)


def _lang(request) -> str:
    value = request.data.get("lang", request.user.language)
    match = LANG_TAG.fullmatch(value) if isinstance(value, str) else None
    language = match[1].lower() if match else "en"
    return language if language in prompts.LANGS else "en"


def _checked_numbers(answer: str, evidence: str) -> list[str]:
    verdict = grounding.check(answer, evidence)
    if verdict["accusation"]:
        raise ValidationError({"detail": UNSAFE_REPLY, "code": "ai_unsafe"})
    return verdict["ungrounded"]


def _money(request) -> dict:
    return {"spent_usd": float(round(gateway.month_spend(request.user), 4)), "budget_usd": float(gateway.budget(request.user))}


class AiBase(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"


class UsageView(APIView):
    """GET ai/usage → this month's spend against the allowance (the UI shows it next to every AI button)."""

    def get(self, request):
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
            ungrounded = _checked_numbers(saved.text, body)
            return Response({"text": saved.text, "cached": True, "ungrounded": ungrounded, **_money(request)})
        try:
            c = gateway.complete(request.user, "explain", prompts.explain_system(lang),
                                 [{"role": "user", "content": prompts.EXPLAIN_TASK + "\n\nFindings (JSON):\n" + body}])
        except gateway.AiError as e:
            return _fail(e)
        ungrounded = _checked_numbers(c.text, body)
        AiReport.objects.update_or_create(user=request.user, match=match, lang=lang, input_hash=key, defaults={"text": c.text, "model": c.model[:48]})
        return Response({"text": c.text, "cached": False, "ungrounded": ungrounded, **_money(request)})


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
        body = json.dumps(context, sort_keys=True)
        system = prompts.chat_system(lang, body)
        if settings.AI_CHAT_STREAM_ENABLED and request.data.get("stream") is True:
            return StreamingHttpResponse(
                self.stream(request, system, messages, body),
                content_type="application/x-ndjson; charset=utf-8",
                headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
            )
        try:
            c = gateway.complete(request.user, "chat", system, messages, max_tokens=1500)
        except gateway.AiError as e:
            return _fail(e)
        return Response(self.reply(request, c, body), status=status.HTTP_200_OK)

    @staticmethod
    def reply(request, c, evidence):
        ungrounded = _checked_numbers(c.text, evidence)
        return {"reply": c.text, "ungrounded": ungrounded, **_money(request)}

    def stream(self, request, system, messages, evidence):
        yield _event("start")
        last_progress = float("-inf")
        completion = None
        try:
            with closing(gateway.stream_complete(request.user, "chat", system, messages, max_tokens=1500)) as events:
                try:
                    for item in events:
                        if isinstance(item, gateway.Completion):
                            completion = item
                            break
                        if type(item) is not int or item < 0:
                            continue
                        now = time.monotonic()
                        if now - last_progress >= PROGRESS_INTERVAL_SECONDS:
                            last_progress = now
                            yield _event("progress", characters=item)
                except GeneratorExit:
                    # A request already sent upstream may be billed. Drain final
                    # usage within the provider limits when the client disconnects.
                    try:
                        for _ in events:
                            pass
                    except gateway.AiError:
                        pass  # Provider records unavailable usage when appropriate.
                    except Exception:
                        logger.error("AI chat stream failed during disconnect cleanup")
                    raise
            if completion is None:
                yield _event("error", code="ai_error", detail="The AI provider did not finish its response.")
            else:
                yield _event("done", **self.reply(request, completion, evidence))
        except gateway.AiError as exc:
            yield _event("error", code=exc.code, detail=STREAM_ERROR_DETAILS.get(exc.code, STREAM_FAILED))
        except ValidationError:
            yield _event("error", code="ai_unsafe", detail=UNSAFE_REPLY)
        except Exception:
            logger.error("AI chat stream failed")
            yield _event("error", code="ai_error", detail=STREAM_FAILED)


def _event(kind, **values):
    return json.dumps({"type": kind, **values}, separators=(",", ":")) + "\n"
