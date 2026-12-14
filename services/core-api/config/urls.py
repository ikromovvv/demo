from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from .observability import health, metrics, ready

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health", health),
    path("api/v1/metrics", metrics),
    path("api/v1/ready", ready),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/", include("matches.urls")),
    path("api/v1/", include("aigw.urls")),
    path("api/v1/", include("tournaments.urls")),
    path("api/v1/", include("billing.urls")),
    path("api/v1/admin/", include("adminpanel.urls")),
    path("api/v1/", include("support.urls")),
    path("api/v1/telegram/webhook", __import__("accounts.telegram", fromlist=["x"]).WebhookView.as_view()),
    path("api/v1/", include((__import__("accounts.apikeys", fromlist=["x"]).dev_urlpatterns, "dev"))),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
