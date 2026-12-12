from django.conf import settings
from django.db import models


class AiUsage(models.Model):
    """One billed model call: who, what for, how many tokens and what it cost (spec §5.8: cost tracking per user/request).
    The monthly budget is the sum of these rows, so a row is written even when the answer is later discarded."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_usage")
    kind = models.CharField(max_length=24)  # "explain" | "chat"
    provider = models.CharField(max_length=16)
    model = models.CharField(max_length=48)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cache_read_tokens = models.PositiveIntegerField(default=0)
    cache_write_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    request_id = models.CharField(max_length=64, blank=True)
    refused = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"])]


class AiReport(models.Model):
    """A saved explanation, keyed by the exact findings it explains, so reopening a match never pays twice."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_reports")
    match = models.ForeignKey("matches.Match", on_delete=models.CASCADE, related_name="ai_reports")
    lang = models.CharField(max_length=5)
    input_hash = models.CharField(max_length=64)
    text = models.TextField()
    model = models.CharField(max_length=48)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "match", "lang", "input_hash"], name="uniq_ai_report")]
