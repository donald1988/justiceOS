"""Contract templates, firm branding, contracts and their electronic signatures.

A firm builds a contract from a template (structured sections with fill-in fields), edits it while
it is a draft, then sends it. Sending locks the text and records a SHA-256 fingerprint of it; the
client and a lawyer of the firm then sign. Every step is an append-only `ContractEvent`, and the
final PDF carries an audit certificate. This is a "simple electronic signature" with a strong
audit trail; documents that legally need an advanced/qualified signature or a notary are out of
scope (a provider such as DocuSign or Yousign can be added behind the same flow).
"""

import uuid

from django.conf import settings
from django.db import models

from apps.clients.models import Client
from apps.common.tenancy import TenantQuerySet
from apps.matters.models import Matter
from apps.organizations.models import Organization


class FirmBranding(models.Model):
    """How the firm's contracts look: logo, accent colour, letterhead lines and footer."""

    organization = models.OneToOneField(
        Organization, on_delete=models.CASCADE, primary_key=True, related_name="branding"
    )
    logo_key = models.CharField(max_length=255, blank=True)
    logo_content_type = models.CharField(max_length=32, blank=True)
    accent_color = models.CharField(max_length=7, default="#1F3A5F")
    letterhead = models.TextField(
        blank=True, help_text="Address, phone, registration number... one per line."
    )
    footer = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class ContractTemplate(models.Model):
    """Reusable contract. `organization` empty = a JusticeOS starter template every firm can copy.

    sections:  [{"id": "fees", "heading": "Fees", "body": "Our hourly rate is {{hourly_rate}}."}]
    variables: [{"key": "hourly_rate", "label": "Hourly rate", "type": "money", "required": true,
                 "default": ""}]  types: text, textarea, date, money, number
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="contract_templates",
    )
    name = models.CharField(max_length=128)
    description = models.CharField(max_length=255, blank=True)
    language = models.CharField(max_length=8, default="en")
    sections = models.JSONField(default=list)
    variables = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["organization_id", "name"]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        from .rendering import validate_sections, validate_variables

        validate_sections(self.sections)
        validate_variables(self.variables)


class Contract(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SENT = "SENT", "Sent for signature"
        COMPLETED = "COMPLETED", "Signed by everyone"
        DECLINED = "DECLINED", "Declined"
        VOIDED = "VOIDED", "Voided"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="contracts"
    )
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="contracts")
    matter = models.ForeignKey(
        Matter, on_delete=models.PROTECT, null=True, blank=True, related_name="contracts"
    )
    template = models.ForeignKey(
        ContractTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    title = models.CharField(max_length=255)
    language = models.CharField(max_length=8, default="en")
    sections = models.JSONField(default=list)
    variables = models.JSONField(default=list, blank=True)
    values = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    content_hash = models.CharField(
        max_length=64, blank=True, help_text="SHA-256 of the exact text sent for signature."
    )
    rendered = models.JSONField(
        default=dict, blank=True, help_text="Frozen copy of the text that was sent."
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    status_reason = models.CharField(max_length=500, blank=True)
    signed_pdf_key = models.CharField(max_length=255, blank=True)
    signed_document = models.ForeignKey(
        "documents.Document", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="contracts_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "client"]),
        ]

    def __str__(self) -> str:
        return self.title


class ContractSigner(models.Model):
    class Role(models.TextChoices):
        CLIENT = "CLIENT", "Client"
        FIRM = "FIRM", "Firm"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting to sign"
        SIGNED = "SIGNED", "Signed"
        DECLINED = "DECLINED", "Declined"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name="signers")
    role = models.CharField(max_length=8, choices=Role.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=255)
    email = models.EmailField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    signed_at = models.DateTimeField(null=True, blank=True)
    typed_name = models.CharField(max_length=255, blank=True)
    signature_image = models.TextField(blank=True, help_text="PNG data URL of the drawn signature.")
    consent_text = models.CharField(max_length=500, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    signed_hash = models.CharField(max_length=64, blank=True)
    decline_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["role", "name"]
        constraints = [
            models.UniqueConstraint(fields=["contract", "user", "role"], name="unique_signer_role")
        ]


class ContractEvent(models.Model):
    """Append-only audit trail printed on the signature certificate."""

    class Kind(models.TextChoices):
        CREATED = "CREATED", "Created"
        SENT = "SENT", "Sent for signature"
        VIEWED = "VIEWED", "Viewed"
        SIGNED = "SIGNED", "Signed"
        DECLINED = "DECLINED", "Declined"
        COMPLETED = "COMPLETED", "Completed"
        VOIDED = "VOIDED", "Voided"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    actor_name = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise RuntimeError("Contract events are append-only.")
        super().save(*args, **kwargs)
