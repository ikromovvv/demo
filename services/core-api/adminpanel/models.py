from django.conf import settings
from django.db import models


class FeatureFlag(models.Model):
    """A switch operators can flip without a deploy (spec §4.3). Code asks `flags.is_on(key)`; unknown keys use the default in flags.DEFAULTS."""
    key = models.CharField(max_length=40, unique=True)
    enabled = models.BooleanField(default=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)
