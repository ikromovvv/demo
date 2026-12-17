"""Opt-in Chat Completions transport using a single operator-configured origin."""

import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings

from .gateway import AiBusy, AiError, AiUnavailable, Completion

from .provider_stream import MAX_SECONDS, READ_SECONDS, StreamText, object_event, sse_events, valid_usage

MAX_RESPONSE_BYTES = 256 * 1024


def _setting(name):
    return getattr(settings, name, os.environ.get(name, ""))


def _price(name):
    try:
        rate = Decimal(_setting(name))
        if not rate.is_finite() or rate < 0 or rate > 10_000:
            raise InvalidOperation
        return rate
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise AiUnavailable("Configure valid input and output token prices for this AI provider.") from exc


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class OpenAICompatibleProvider:
    name = "openai_compat"
    endpoint: str
    key: str = field(repr=False)
    input_rate: Decimal
    output_rate: Decimal
    served_model: str

    @classmethod
    def from_settings(cls):
        if _setting("AI_OPENAI_ENABLED") not in ("1", True):
            raise AiUnavailable("The OpenAI-compatible provider is switched off.")
        endpoint = _setting("AI_OPENAI_ENDPOINT")
        key = _setting("AI_OPENAI_API_KEY")
        try:
            url = urlsplit(endpoint)
            if (url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None
                    or url.query or url.fragment or not url.path.endswith("/chat/completions")
                    or any(ord(c) < 33 for c in endpoint)):
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise AiUnavailable("Configure an HTTPS Chat Completions endpoint.") from exc
        if not key or any(c.isspace() for c in key):
            raise AiUnavailable("No valid credential is configured for the AI provider.")
        input_rate = _price("AI_OPENAI_INPUT_USD_PER_MTOK")
        output_rate = _price("AI_OPENAI_OUTPUT_USD_PER_MTOK")
        return cls(endpoint, key, input_rate, output_rate, _setting("AI_OPENAI_SERVED_MODEL") or settings.AI_MODEL)

    def complete(self, *, model, system, messages, max_tokens, effort):
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_completion_tokens": max_tokens,
            "store": False,
            "stream": False,
        }
        with self._open(payload, "application/json", 30) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)

        try:
            if len(body) > MAX_RESPONSE_BYTES:
                raise ValueError("Response too large")
            data = json.loads(body)
            served = data["model"]
            if served != self.served_model:
                raise ValueError("Unconfigured model in response")
            usage = data["usage"]
            counts = usage["prompt_tokens"], usage["completion_tokens"]
            if not all(type(n) is int and 0 <= n <= 1_000_000 for n in counts):
                raise ValueError("Invalid token usage")
        except (TypeError, KeyError, ValueError) as exc:
            raise AiError("The AI provider returned an invalid or unpriced response.") from exc

        request_id = data.get("id")
        completion = Completion(
            text="", model=served, input_tokens=counts[0], output_tokens=counts[1],
            request_id=request_id if isinstance(request_id, str) else "",
        )
        try:
            choice, = data["choices"]
            message = choice["message"]
            text = message.get("content")
            if text is not None and not isinstance(text, str):
                raise ValueError("Invalid answer text")
            completion.refused = choice["finish_reason"] != "stop" or bool(message.get("refusal"))
            completion.text = (text or "").strip()
        except (AttributeError, TypeError, KeyError, ValueError):
            # The gateway can record verified usage before rejecting the answer.
            completion.invalid_response = True
        return completion

    @contextmanager
    def _open(self, payload, accept, timeout):
        request = Request(self.endpoint, json.dumps(payload).encode(), {
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
            "Accept": accept,
        })
        try:
            with build_opener(_NoRedirect).open(request, timeout=timeout) as response:
                yield response
        except HTTPError as exc:
            exc.close()
            if exc.code in (401, 403, 404):
                raise AiUnavailable("The configured AI endpoint rejected the credential or model.") from exc
            if exc.code in (408, 429) or exc.code >= 500:
                raise AiBusy("The AI provider is busy; try again shortly.") from exc
            raise AiError("The configured AI endpoint rejected the request.") from exc
        except (OSError, HTTPException) as exc:
            raise AiBusy("Could not reach the AI provider.") from exc

    def stream(self, *, model, system, messages, max_tokens, effort):
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *messages],
            "max_completion_tokens": max_tokens,
            "store": False,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        output = StreamText()
        request_id, finish, completion = None, None, None
        invalid, refusal, done = False, False, False
        deadline = monotonic() + MAX_SECONDS
        try:
            with self._open(payload, "text/event-stream", READ_SECONDS) as response:
                chunks = iter(lambda: response.read1(8192), b"")
                for raw in sse_events(chunks, deadline):
                    if raw == b"[DONE]":
                        done = True
                        break
                    data = object_event(raw)
                    if data.get("model") != self.served_model:
                        raise AiError("The AI provider returned an unpriced response.")
                    if request_id is None:
                        request_id = data.get("id")
                    elif data.get("id") != request_id:
                        invalid = True
                    choices = data.get("choices")
                    usage = data.get("usage")
                    if usage is not None:
                        counts = (usage.get("prompt_tokens"), usage.get("completion_tokens")) if isinstance(usage, dict) else ()
                        if completion is not None or len(counts) != 2 or not valid_usage(*counts):
                            raise AiError("The AI provider returned invalid usage.")
                        invalid |= choices != [] or finish is None
                        completion = Completion(
                            text=output.text, model=self.served_model,
                            input_tokens=counts[0], output_tokens=counts[1],
                            request_id=request_id if isinstance(request_id, str) else "",
                            refused=refusal or finish != "stop",
                        )
                        continue
                    try:
                        if completion is not None or finish is not None:
                            raise ValueError
                        choice, = choices
                        delta = choice["delta"]
                        piece = delta.get("content")
                        if piece is not None and not isinstance(piece, str):
                            raise ValueError
                        refusal |= bool(delta.get("refusal"))
                        finish = choice.get("finish_reason")
                        if piece and output.append(piece):
                            yield output.characters
                    except (AttributeError, KeyError, TypeError, ValueError):
                        invalid = True
        except AiError:
            if completion is None:
                raise
            invalid = True
        if completion is None:
            raise AiError("The AI response ended without final usage.")
        completion.invalid_response = invalid or output.exceeded or not done
        yield completion

    def price(self, completion):
        total = self.input_rate * completion.input_tokens + self.output_rate * completion.output_tokens
        return (total / Decimal(1_000_000)).quantize(Decimal("0.000001"))
