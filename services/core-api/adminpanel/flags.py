"""Feature flags. Only the keys listed here exist; the row just overrides the default."""
from django.core.cache import cache

DEFAULTS = {
    "registration": (True, "Allow new accounts to be created (email/password). Steam and FACEIT sign-ups are not affected."),
    "uploads": (True, "Allow new demo uploads. Existing demos keep processing."),
}
_TTL = 15


def is_on(key: str) -> bool:
    cached = cache.get(f"flag:{key}")
    if cached is not None:
        return cached
    from .models import FeatureFlag
    row = FeatureFlag.objects.filter(key=key).first()
    value = row.enabled if row else DEFAULTS[key][0]
    cache.set(f"flag:{key}", value, _TTL)
    return value


def set_flag(key: str, enabled: bool, user) -> None:
    from .models import FeatureFlag
    FeatureFlag.objects.update_or_create(key=key, defaults={"enabled": enabled, "updated_by": user})
    cache.delete(f"flag:{key}")
