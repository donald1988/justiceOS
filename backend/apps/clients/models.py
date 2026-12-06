import uuid

from django.conf import settings
from django.db import models

from apps.common.tenancy import TenantQuerySet
from apps.organizations.models import Organization


class Client(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        ARCHIVED = "ARCHIVED", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="clients")
    display_name = models.CharField(max_length=255)
    primary_email = models.EmailField(blank=True)
    primary_phone = models.CharField(max_length=32, blank=True)
    country = models.ForeignKey(
        "jurisdictions.Country",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="clients",
    )
    preferred_language = models.ForeignKey(
        "jurisdictions.Language",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="clients",
        help_text="Language for client communications and portal.",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="clients_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        ordering = ["display_name"]
        indexes = [models.Index(fields=["organization", "status"])]

    def __str__(self) -> str:
        return self.display_name


class ClientPortalAccess(models.Model):
    """A portal principal; kept separate from LegalProfessional at the model level."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="client_portal_accesses"
    )
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="portal_accesses")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="client_portal_accesses"
    )
    is_active = models.BooleanField(default=True)
    invited_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client", "user"], name="unique_client_portal_access")
        ]
        indexes = [models.Index(fields=["organization", "is_active"])]


class ClientPortalInvitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="client_portal_invitations"
    )
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="portal_invitations")
    email = models.EmailField()
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_client_portal_invitations",
    )
    token_hash = models.CharField(max_length=128, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["organization", "email"])]


class ClientConnectCode(models.Model):
    """A one-time code a client gives their lawyer so the firm can connect this exact account to
    its client file. There is deliberately no way to search or browse client accounts: the
    client decides who can connect by sharing the code. It changes after every use."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="client_connect_code"
    )
    code = models.CharField(max_length=9, unique=True)
    created_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Connect code for {self.user_id}"
