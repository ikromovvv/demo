from uuid import uuid4

from django.conf import settings
from django.db import models


class Ticket(models.Model):
    """A support request from a signed-in user (spec §4.3: support ticket management). The user and staff exchange TicketMessages."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"  # waiting for staff
        ANSWERED = "answered", "Answered"  # waiting for the user
        CLOSED = "closed", "Closed"

    class Category(models.TextChoices):
        ACCOUNT = "account", "Account"
        BILLING = "billing", "Billing / Pro"
        DEMO = "demo", "Demo or analysis problem"
        CLIPS = "clips", "Clips and rendering"
        INTEGRITY = "integrity", "Integrity / appeals"
        OTHER = "other", "Other"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tickets")
    subject = models.CharField(max_length=120)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.OTHER)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    match = models.ForeignKey("matches.Match", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")  # optional context
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-updated_at"]


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    from_staff = models.BooleanField(default=False)
    internal = models.BooleanField(default=False)  # a staff-only note the user never sees
    body = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class TicketAttachment(models.Model):
    """Small private support files. Message and account deletion cascade to the payload."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    message = models.ForeignKey(TicketMessage, on_delete=models.CASCADE, related_name="attachments")
    filename = models.CharField(max_length=120)
    size = models.PositiveIntegerField()
    data = models.BinaryField()
