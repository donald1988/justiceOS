import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from apps.common.tenancy import TenantQuerySet


class Organization(models.Model):
    class OrganizationType(models.TextChoices):
        INDIVIDUAL = "INDIVIDUAL", "Individual legal professional"
        LAW_FIRM = "LAW_FIRM", "Law firm / legal organization"
        LEGAL_DEPARTMENT = "LEGAL_DEPARTMENT", "Legal department"
        PUBLIC_DEFENDER = "PUBLIC_DEFENDER", "Public defender office"
        LEGAL_AID = "LEGAL_AID", "Legal aid organization"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True, max_length=80)
    organization_type = models.CharField(
        max_length=32, choices=OrganizationType.choices, default=OrganizationType.LAW_FIRM
    )
    home_region = models.CharField(max_length=32, default="US")
    timezone = models.CharField(max_length=64, default="America/New_York")
    country = models.ForeignKey(
        "jurisdictions.Country",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="organizations",
        help_text="Country of establishment; selects legal-pack defaults and data region.",
    )
    default_language = models.ForeignKey(
        "jurisdictions.Language",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    working_languages = models.ManyToManyField(
        "jurisdictions.Language",
        blank=True,
        related_name="organizations",
        help_text="Languages the firm serves clients in (bilingual firms, e.g. CA/CM/BE/CH).",
    )
    currency_code = models.CharField(max_length=3, default="USD", help_text="ISO 4217.")
    # Public firm profile (shown only when the firm has at least one publicly listed lawyer).
    public_description = models.TextField(blank=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    require_mfa = models.BooleanField(
        default=False,
        help_text="Members must use two-factor authentication to open this workspace.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Role(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="roles")
    key = models.CharField(max_length=64, validators=[RegexValidator(r"^[a-z_]+$")])
    name = models.CharField(max_length=128)
    description = models.TextField(blank=True)
    is_system = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "key"], name="unique_role_key")
        ]


class Permission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=128, unique=True)
    description = models.CharField(max_length=255)


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(
        Permission, on_delete=models.CASCADE, related_name="role_permissions"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["role", "permission"], name="unique_role_permission")
        ]


class OrganizationMembership(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="memberships")
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"], name="unique_organization_member"
            )
        ]
        indexes = [models.Index(fields=["user", "is_active"])]


class UserPermission(models.Model):
    class Effect(models.TextChoices):
        ALLOW = "ALLOW", "Allow"
        DENY = "DENY", "Deny"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="direct_permissions"
    )
    permission = models.ForeignKey(
        Permission, on_delete=models.CASCADE, related_name="user_permissions"
    )
    effect = models.CharField(max_length=8, choices=Effect.choices)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "permission"], name="unique_user_permission"
            ),
        ]


class OrganizationInvitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="invitations"
    )
    email = models.EmailField()
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="invitations")
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_organization_invitations",
    )
    token_hash = models.CharField(max_length=128, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["organization", "email"])]


class TenantOwnedModel(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True
