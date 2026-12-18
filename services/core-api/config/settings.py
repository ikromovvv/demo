"""DemoLens core API settings. Twelve-factor: everything environment-driven, safe dev defaults."""
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader for local dev: KEY=value lines; real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.split(" #", 1)[0].strip().strip('"').strip("'"))


# Local profiles and restore drills must not inherit services from a checkout.
if os.environ.get("DJANGO_LOAD_DOTENV", "1") != "0":
    _load_dotenv(BASE_DIR / ".env")

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY is required when DJANGO_DEBUG=0")
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "accounts",
    "matches",
    "aigw",
    "tournaments",
    "billing",
    "adminpanel",
    "support",
]

MIDDLEWARE = [
    "config.observability.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"

# PostgreSQL in docker-compose / prod via DATABASE_URL; SQLite only for quick local runs.
DATABASES = {
    "default": dj_database_url.config(default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}", conn_max_age=60)
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("uz", "Oʻzbek"), ("ru", "Русский"), ("tr", "Türkçe"), ("es", "Español"), ("pt", "Português"), ("de", "Deutsch"), ("fr", "Français")]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Demo uploads (spec §7.4 quotas are a later decision; this is a hard safety cap)
DEMO_MAX_UPLOAD_BYTES = int(os.environ.get("DEMO_MAX_UPLOAD_BYTES", 600 * 1024 * 1024))
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.session_auth.SessionAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.UserRateThrottle", "rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"user": "600/hour", "anon": "60/hour", "upload": "30/day", "device_code": "30/hour", "device_approve": "20/hour", "ai": "30/hour", "apikey": "1000/hour", "account": "10/hour", "promo": "10/hour", "reset": "10/hour", "ticket": "60/hour", "oauth_token": "120/hour"},
}

# Account mail requires a configured transport. The console backend is a disabled sink.
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend" if os.environ.get("EMAIL_HOST") else "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "DemoLens <no-reply@localhost>")

# Hourly caps on server-side FACEIT demo downloads (per user, whole server); promised in the FACEIT Downloads access request.
FACEIT_IMPORTS_PER_HOUR_USER = int(os.environ.get("FACEIT_IMPORTS_PER_HOUR_USER", "20"))
FACEIT_IMPORTS_PER_HOUR_TOTAL = int(os.environ.get("FACEIT_IMPORTS_PER_HOUR_TOTAL", "300"))

# Web Push (VAPID). Push is off while the keys are empty. Generate a pair with `manage.py generate_vapid`; keep the private key secret.
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = os.environ.get("VAPID_SUBJECT", "mailto:admin@localhost")  # a contact the push services can reach; set a real one in production
MOBILE_PUSH_ENABLED = os.environ.get("MOBILE_PUSH_ENABLED", "0") == "1"
EXPO_ACCESS_TOKEN = os.environ.get("EXPO_ACCESS_TOKEN", "")

# Telegram bot (create one with @BotFather). Off while the token is empty. The webhook secret protects POST /api/v1/telegram/webhook;
# without a public URL use `manage.py telegram_poll` instead. Never commit these values.
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_BOT_USERNAME = os.environ.get("TELEGRAM_BOT_USERNAME", "").lstrip("@")
TELEGRAM_WEBHOOK_SECRET = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")

# Raw-demo retention in days; 0 = off (spec §7.4 leaves the period to cost/legal review). See matches/retention.py.
DEMO_RETENTION_DAYS = int(os.environ.get("DEMO_RETENTION_DAYS", "0"))

# Steam OpenID (identity only). PUBLIC_API_URL is the realm Steam shows on its sign-in page.
PUBLIC_API_URL = os.environ.get("PUBLIC_API_URL", "http://localhost:8000")
MOBILE_SOCIAL_ENABLED = os.environ.get("MOBILE_SOCIAL_ENABLED", "0") == "1"
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")
STEAM_HISTORY_AUTO_DISCOVERY_ENABLED = os.environ.get("STEAM_HISTORY_AUTO_DISCOVERY_ENABLED", "0") == "1"
STEAM_WEB_API_KEY = os.environ.get("STEAM_WEB_API_KEY", "")  # optional: persona names for new Steam users
# FACEIT Connect (OAuth app from developers.faceit.com). Redirect URI: {PUBLIC_API_URL}/api/v1/auth/faceit/callback
FACEIT_CLIENT_ID = os.environ.get("FACEIT_CLIENT_ID", "")
FACEIT_CLIENT_SECRET = os.environ.get("FACEIT_CLIENT_SECRET", "")
FACEIT_API_KEY = os.environ.get("FACEIT_API_KEY", "")
FACEIT_DOWNLOADS_TOKEN = os.environ.get("FACEIT_DOWNLOADS_TOKEN", "").strip()
FACEIT_BACKGROUND_USER_IDS = tuple(
    int(value) for value in os.environ.get("FACEIT_BACKGROUND_USER_IDS", "").split(",")[:20]
    if value.isascii() and value.isdecimal() and len(value) <= 16 and int(value) > 0
)
FACEIT_AUTO_IMPORT_ENABLED = os.environ.get("FACEIT_AUTO_IMPORT_ENABLED", "0") == "1"
FACEIT_NATIVE_BACKGROUND_SCHEDULER = os.environ.get("FACEIT_NATIVE_BACKGROUND_SCHEDULER", "0") == "1"
FACEIT_LEGACY_DOWNLOADS = os.environ.get("FACEIT_LEGACY_DOWNLOADS", "1") == "1"
# Must match the client's Redirect URI exactly. FACEIT requires https (local: https://localhost:3000/...).
FACEIT_REDIRECT_URI = os.environ.get("FACEIT_REDIRECT_URI", "")

# Google and Discord sign-in (OAuth apps from console.cloud.google.com / discord.com/developers). Redirect URI, on the web app's origin:
# {web origin}/api/v1/auth/oauth/google/callback and .../discord/callback (see accounts/oauth.py).
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "")
DISCORD_CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET", "")
DISCORD_REDIRECT_URI = os.environ.get("DISCORD_REDIRECT_URI", "")

# Shared secret render agents send as "Authorization: Agent <token>". Empty disables the agent API.
RENDER_AGENT_TOKEN = os.environ.get("RENDER_AGENT_TOKEN", "")
RENDER_OPERATOR_MAX_ACTIVE = os.environ.get("RENDER_OPERATOR_MAX_ACTIVE")
RENDER_OPERATOR_MAX_ACTIVE_CREDITS = os.environ.get("RENDER_OPERATOR_MAX_ACTIVE_CREDITS")


def _render_queue_aging_seconds(raw: str) -> int:
    # Queued jobs that stop progressing expire after 24 hours (matches.render_recovery).
    raw = raw.strip()
    if not 0 < len(raw) <= 5 or not raw.isascii() or not raw.isdecimal():
        return 0
    seconds = int(raw)
    return seconds if seconds < 86_400 else 0


RENDER_QUEUE_AGING_SECONDS = _render_queue_aging_seconds(os.environ.get("RENDER_QUEUE_AGING_SECONDS", "0"))

# Optional public sponsor copy for the Free billing page.
BILLING_SPONSOR_ENABLED = os.environ.get("BILLING_SPONSOR_ENABLED", "0") == "1"
BILLING_SPONSOR_JSON = os.environ.get("BILLING_SPONSOR_JSON", "")

# UHD is opt-in. Both eligible plan names and a surcharge must be supplied.
# Optional per-plan derived media limits in bytes. Enforcement is separately opt-in.
STORAGE_REPLAY_FREE_BYTES = os.environ.get("STORAGE_REPLAY_FREE_BYTES")
STORAGE_REPLAY_PRO_BYTES = os.environ.get("STORAGE_REPLAY_PRO_BYTES")
STORAGE_REPLAY_LINK_ENFORCE = os.environ.get("STORAGE_REPLAY_LINK_ENFORCE", "0") == "1"
STORAGE_MP4_FREE_BYTES = os.environ.get("STORAGE_MP4_FREE_BYTES")
STORAGE_MP4_PRO_BYTES = os.environ.get("STORAGE_MP4_PRO_BYTES")
STORAGE_MP4_ENFORCE = os.environ.get("STORAGE_MP4_ENFORCE", "0") == "1"
RENDER_UHD_PLANS = tuple(plan.strip() for plan in os.environ.get("RENDER_UHD_PLANS", "").split(",") if plan.strip())
RENDER_UHD_SURCHARGE = os.environ.get("RENDER_UHD_SURCHARGE", "")
METRICS_TOKEN = os.environ.get("METRICS_TOKEN", "")  # Prometheus scrape token; the endpoint is closed while unset
# Rendered clips can be large: allow uploads up to this size.
CLIP_MAX_BYTES = int(os.environ.get("CLIP_MAX_BYTES", str(300 * 1024 * 1024)))  # optional: server-side Data API key, to read the CS2 SteamID

CORS_ALLOWED_ORIGINS = os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",")

# Celery: real queue when REDIS_URL is set; otherwise run tasks inline (dev/tests).
REDIS_URL = os.environ.get("REDIS_URL")
REALTIME_ENABLED = os.environ.get("REALTIME_ENABLED", "0") == "1"
LOCAL_SUMMARY_SYNC_ENABLED = os.environ.get("LOCAL_SUMMARY_SYNC_ENABLED", "0") == "1"
REALTIME_CHANNEL = os.environ.get("REALTIME_CHANNEL", "demolens:live:v1")
CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "0" if REDIS_URL else "1") == "1"
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_TASK_ROUTES = {"matches.tasks.process_demo": {"queue": "parsing"}}
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_TIME_LIMIT = 15 * 60
CORS_EXPOSE_HEADERS = ["X-Request-ID", "Retry-After"]

# Cache: shared Redis when available (one-time login codes and OpenID nonces must be visible to
# every API process); per-process memory only for single-process dev and tests.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
    if REDIS_URL
    else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}

# Observability (spec §11.1). LOG_FORMAT=json for log shippers; text is easier to read locally.
LOG_FORMAT = os.environ.get("LOG_FORMAT", "text" if DEBUG else "json")
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "config.observability.RequestIdFilter"}},
    "formatters": {
        "json": {"()": "config.observability.JsonFormatter"},
        "text": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "filters": ["request_id"], "formatter": LOG_FORMAT}},
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.server": {"level": "WARNING"},  # the access log below replaces runserver's own lines
        "demolens.access": {"level": "INFO"},
    },
}
TRUST_FORWARDED_FOR = os.environ.get("TRUST_FORWARDED_FOR", "0") == "1"  # behind our own reverse proxy only: the client IP then comes from X-Forwarded-For
SENTRY_DSN = os.environ.get("SENTRY_DSN", "")
from config.observability import init_sentry  # noqa: E402

init_sentry(SENTRY_DSN, "development" if DEBUG else "production")

# Production hardening (spec §10.1). Off in DEBUG so local http works.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.environ.get("SECURE_SSL_REDIRECT", "1") == "1"
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", 3600))
    SECURE_CONTENT_TYPE_NOSNIFF = True

# AI gateway (docs/ROADMAP.md, Phase 5). Credentials are never stored here: the Anthropic SDK reads ANTHROPIC_API_KEY (or an
# `ant auth login` profile) from the server's environment.
AI_ENABLED = os.environ.get("AI_ENABLED", "1") == "1"
AI_CHAT_STREAM_ENABLED = os.environ.get("AI_CHAT_STREAM_ENABLED", "0") == "1"
AI_PROVIDER = os.environ.get("AI_PROVIDER", "anthropic")
AI_MODEL = os.environ.get("AI_MODEL", "claude-opus-5-5")
AI_MONTHLY_BUDGET_USD = float(os.environ.get("AI_MONTHLY_BUDGET_USD", "1.00"))  # per user, per calendar month

# Optional private S3-compatible bucket. All processes must use the same backend.
S3_BUCKET = os.environ.get("S3_BUCKET", "")
CLIP_URL_TTL = int(os.environ.get("CLIP_URL_TTL", "900"))
if not 1 <= CLIP_URL_TTL <= 3600:
    raise RuntimeError("CLIP_URL_TTL must be between 1 and 3600 seconds")
if S3_BUCKET:
    endpoint = os.environ.get("S3_ENDPOINT_URL") or None
    if endpoint and not DEBUG and not endpoint.startswith("https://"):
        raise RuntimeError("Production S3_ENDPOINT_URL requires HTTPS")
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": S3_BUCKET, "endpoint_url": endpoint,
                "region_name": os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
                "signature_version": "s3v4", "file_overwrite": False,
                "querystring_auth": True, "querystring_expire": CLIP_URL_TTL,
                "max_memory_size": 8 * 1024 * 1024,
            },
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
