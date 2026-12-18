"""A separate, revocable publication for one specific rendered file."""
from uuid import uuid4

from django.conf import settings
from django.db import models


class Reel(models.Model):
    class Audience(models.TextChoices):
        FRIENDS = "friends"
        PUBLIC = "public"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    clip = models.OneToOneField("matches.Clip", on_delete=models.CASCADE)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    filename = models.CharField(max_length=100, editable=False)
    audience = models.CharField(max_length=10, choices=Audience.choices)
    published_at = models.DateTimeField(auto_now_add=True, db_index=True)


class ReelLike(models.Model):
    reel = models.ForeignKey(Reel, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["reel", "user"], name="one_like_per_reel")]
