"""AI Gateway (spec §5.8): the one place that talks to an LLM provider.

Rules it enforces for every caller:
  * the rule-based layer computes the facts; the model only phrases them (callers pass structured evidence, never `.dem`);
  * a per-user monthly budget is checked BEFORE a call and every call is recorded with its cost;
  * a missing/invalid credential, an exhausted budget, a refusal and a busy provider each become a distinct error the
    API turns into a clear message, never a silent empty answer.
Provider selection belongs to server configuration."""
from __future__ import annotations

import logging
from contextlib import closing
from dataclasses import dataclass, field
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from accounts.models import User

from .models import AiUsage

# USD per million tokens: (input, output, cache read). Cache writes are billed at 1.25x input. Source: Anthropic pricing.
PRICES = {
    "claude-opus-5-5": (Decimal("4"), Decimal("20"), Decimal("0.20")),
    "claude-sonnet-5-5": (Decimal("2"), Decimal("10"), Decimal("0.10")),
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50"), Decimal("0.01")),
}
FALLBACK_PRICE = PRICES["claude-opus-5-5"]  # an unknown model is billed at the dearest known rate, never at zero


class AiError(Exception):
    code = "ai_error"


class AiUnavailable(AiError):
    code = "unavailable"  # no credential configured, or the provider rejected it


class BudgetExceeded(AiError):
    code = "budget"


class AiRefused(AiError):
    code = "refused"


class AiBusy(AiError):
    code = "busy"


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    request_id: str = ""
    refused: bool = False
    raw: object = field(default=None, repr=False)
    invalid_response: bool = False


def cost_usd(model: str, c: Completion) -> Decimal:
    inp, out, cache = PRICES.get(model, FALLBACK_PRICE)
    total = (inp * c.input_tokens + out * c.output_tokens + cache * c.cache_read_tokens + inp * Decimal("1.25") * c.cache_write_tokens)
    return (total / Decimal(1_000_000)).quantize(Decimal("0.000001"))


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, client=None):
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic

            # Zero-argument client: it resolves ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN or an `ant auth login` profile.
            self._client = anthropic.Anthropic(max_retries=2, timeout=90.0)
        return self._client

    def stream(self, *, model, system, messages, max_tokens, effort):
        import anthropic
        import httpx2
        from time import monotonic

        from .provider_stream import MAX_SECONDS, READ_SECONDS, anthropic_events

        deadline = monotonic() + MAX_SECONDS
        try:
            client = self.client.with_options(max_retries=0, timeout=READ_SECONDS)
            # Streaming accounts for one provider call at the served model's rate.
            with client.beta.messages.with_streaming_response.create(
                model=model, max_tokens=max_tokens, system=system, messages=messages, stream=True,
                output_config={"effort": effort},
            ) as response:
                yield from anthropic_events(response.iter_bytes(), response.headers.get("request-id", ""), deadline)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise AiUnavailable("The AI provider rejected the credential.") from exc
        except (anthropic.RateLimitError, anthropic.APIConnectionError, httpx2.RequestError) as exc:
            raise AiBusy("Could not reach the AI provider.") from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                raise AiBusy("The AI provider had a server error.") from exc
            raise AiError("The AI provider rejected the request.") from exc
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise AiError("The AI provider returned an invalid response.") from exc

    def complete(self, *, model: str, system: str, messages: list[dict], max_tokens: int, effort: str) -> Completion:
        import anthropic

        try:
            # Server-side fallback is opted in: if the model declines a request for policy reasons, the API re-runs it on
            # a substitute instead of returning nothing. Opus 5.5 does not accept forced tool_choice, temperature or a
            # disabled thinking block, so none of those are sent; depth is controlled with effort alone.
            r = self.client.beta.messages.create(
                model=model, max_tokens=max_tokens, system=system, messages=messages,
                output_config={"effort": effort}, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            )
        except anthropic.AuthenticationError as e:
            raise AiUnavailable("The AI provider rejected the credential.") from e
        except anthropic.PermissionDeniedError as e:
            raise AiUnavailable("The AI credential lacks permission for this model.") from e
        except anthropic.RateLimitError as e:
            raise AiBusy("The AI provider is busy; try again shortly.") from e
        except anthropic.APIConnectionError as e:
            raise AiBusy("Could not reach the AI provider.") from e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500:
                raise AiBusy("The AI provider had a server error.") from e
            raise AiError(f"The AI provider rejected the request ({e.status_code}).") from e
        except TypeError as e:  # the SDK raises this when no credential can be resolved at all
            raise AiUnavailable("No AI credential is configured on the server.") from e
        u = r.usage
        text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()
        return Completion(text=text, model=getattr(r, "model", model) or model, input_tokens=u.input_tokens or 0,
                          output_tokens=u.output_tokens or 0, cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                          cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
                          request_id=getattr(r, "_request_id", "") or "", refused=r.stop_reason == "refusal", raw=r)


PROVIDERS = {"anthropic": AnthropicProvider}


def make_provider():
    if settings.AI_PROVIDER == "openai_compatible":
        from .openai_compatible import OpenAICompatibleProvider

        return OpenAICompatibleProvider.from_settings()
    factory = PROVIDERS.get(settings.AI_PROVIDER)
    if factory is None:
        raise AiUnavailable("The configured AI provider is unsupported.")
    return factory()


def month_spend(user) -> Decimal:
    now = timezone.now()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return AiUsage.objects.filter(user=user, created_at__gte=start).aggregate(s=Sum("cost_usd"))["s"] or Decimal("0")


def budget(user=None) -> Decimal:
    """This month's allowance: the plan decides (Pro gets a multiple of the Free allowance)."""
    if user is None:
        return Decimal(str(settings.AI_MONTHLY_BUDGET_USD))
    from accounts.entitlements import ai_budget_usd

    return Decimal(str(ai_budget_usd(user)))


def complete(user, kind: str, system: str, messages: list[dict], *, max_tokens: int = 1500, effort: str = "low", provider=None) -> Completion:
    """Run one call for `user`: budget check, provider call, usage row. Raises an AiError subclass on any failure."""
    provider = _checked_provider(user, provider)
    c = provider.complete(model=settings.AI_MODEL, system=system, messages=messages, max_tokens=max_tokens, effort=effort)
    _save_usage(user, kind, provider, c)
    return _validate_completion(c)


def _checked_provider(user, provider):
    if not settings.AI_ENABLED:
        raise AiUnavailable("AI features are switched off on this server.")
    # A streaming response can open its provider after the request has authenticated.
    try:
        user.refresh_from_db(fields=("role",), from_queryset=User.objects.filter(is_active=True))
    except User.DoesNotExist as exc:
        raise AiUnavailable("AI features are unavailable for this account.") from exc
    if month_spend(user) >= budget(user):
        raise BudgetExceeded("Your monthly AI allowance is used up.")
    return provider or make_provider()


def _save_usage(user, kind, provider, c):
    price = provider.price(c) if provider.name == "openai_compat" else cost_usd(c.model, c)
    AiUsage.objects.create(user=user, kind=kind, provider=provider.name, model=c.model[:48], input_tokens=c.input_tokens,
                           output_tokens=c.output_tokens, cache_read_tokens=c.cache_read_tokens, cache_write_tokens=c.cache_write_tokens,
                           cost_usd=price, request_id=c.request_id[:64], refused=c.refused or c.invalid_response)


def _validate_completion(c):
    if c.invalid_response:
        raise AiError("The AI provider returned an invalid response.")
    if c.refused or not c.text:
        raise AiRefused("The AI could not answer this request.")
    return c


def stream_complete(user, kind: str, system: str, messages: list[dict], *, max_tokens: int = 1500,
                    effort: str = "low", provider=None):
    """Yield cumulative character counts and then the accounted answer."""
    provider = _checked_provider(user, provider)
    recorded = False
    try:
        with closing(provider.stream(model=settings.AI_MODEL, system=system, messages=messages,
                                     max_tokens=max_tokens, effort=effort)) as upstream:
            for event in upstream:
                if isinstance(event, Completion):
                    _save_usage(user, kind, provider, event)
                    recorded = True
                    break
                yield event
            else:
                raise AiError("The AI provider ended the response early.")
        yield _validate_completion(event)
    finally:
        if not recorded:
            logging.getLogger(__name__).warning("AI chat stream ended without final provider usage")
