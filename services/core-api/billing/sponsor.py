"""Validate operator-supplied public sponsor copy before including it in billing."""
import json
import re

from django.conf import settings

SUPPORTED_LANGUAGES = {"en", "uz", "ru", "tr", "es", "pt", "de", "fr"}
MAX_CONFIG_LENGTH = 8192
# Keep copy textual and reject domain names, common credential labels and token shapes.
UNSAFE_COPY = re.compile(
    r'[<>\[\]{}@/\\=]|\w\.\w{2,}|\b(?:api[-_ ]key|password|secret|bearer|token)\s*[:=]|'
    r'\b(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[0-9A-Z]{16})|\b[\w+-]{32,}\b',
    re.IGNORECASE,
)


def _distinct_keys(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate sponsor field")
    return fields


def _valid_text(value, max_length):
    return (
        isinstance(value, str)
        and 0 < len(value) <= max_length
        and value == value.strip()
        and value.isprintable()
        and bool(re.search(r"[^\W\d_]", value))
        and not UNSAFE_COPY.search(value)
    )


def configured_sponsor():
    if not settings.BILLING_SPONSOR_ENABLED:
        return None
    raw = settings.BILLING_SPONSOR_JSON
    if not isinstance(raw, str) or not raw or len(raw) > MAX_CONFIG_LENGTH:
        return None
    try:
        payload = json.loads(raw, object_pairs_hook=_distinct_keys)
    except (ValueError, RecursionError):
        return None
    if not isinstance(payload, dict) or payload.keys() != {"name", "messages"}:
        return None
    messages = payload["messages"]
    if not _valid_text(payload["name"], 64) or not isinstance(messages, dict):
        return None
    if not messages or not messages.keys() <= SUPPORTED_LANGUAGES:
        return None
    if not all(_valid_text(message, 280) for message in messages.values()):
        return None
    return payload
