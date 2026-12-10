import uuid

from django.conf import settings
from django.db import models

from apps.organizations.models import Organization


class Notification(models.Model):
    """One in-app notice for one user. `kind` + `params` let the UI render it in the viewer's
    language; `title`/`body` are an English fallback (and what emails reuse).

    Notifications are deliberately minimal: names and numbers the recipient is already allowed
    to see, never document contents or privileged matter details."""

    class Kind(models.TextChoices):
        INQUIRY_RECEIVED = "INQUIRY_RECEIVED", "New consultation request"
        INQUIRY_ACCEPTED = "INQUIRY_ACCEPTED", "Consultation request accepted"
        INQUIRY_DECLINED = "INQUIRY_DECLINED", "Consultation request declined"
        BOOKING_CREATED = "BOOKING_CREATED", "Consultation booked"
        BOOKING_CANCELLED = "BOOKING_CANCELLED", "Consultation cancelled"
        MESSAGE_RECEIVED = "MESSAGE_RECEIVED", "New secure message"
        INVOICE_ISSUED = "INVOICE_ISSUED", "New invoice"
        PAYMENT_RECEIVED = "PAYMENT_RECEIVED", "Payment received"
        CREDENTIAL_REVIEWED = "CREDENTIAL_REVIEWED", "Credential reviewed"
        DEADLINE_REMINDER = "DEADLINE_REMINDER", "Deadline reminder"
        CLIENT_ACCOUNT_CONNECTED = "CLIENT_ACCOUNT_CONNECTED", "Client account connected"
        CONTRACT_SENT = "CONTRACT_SENT", "Contract sent for signature"
        CONTRACT_SIGNED = "CONTRACT_SIGNED", "Contract signed by a party"
        CONTRACT_COMPLETED = "CONTRACT_COMPLETED", "Contract signed by everyone"
        CONTRACT_DECLINED = "CONTRACT_DECLINED", "Contract declined"
        CONTRACT_VOIDED = "CONTRACT_VOIDED", "Contract withdrawn"
        VERIFICATION_STATUS = "VERIFICATION_STATUS", "Verification status changed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    params = models.JSONField(default=dict, blank=True)
    title = models.CharField(max_length=255)
    body = models.CharField(max_length=500, blank=True)
    link = models.CharField(max_length=255, blank=True)
    resource_type = models.CharField(max_length=64, blank=True)
    resource_id = models.UUIDField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "read_at"]),
            models.Index(fields=["recipient", "created_at"]),
        ]
