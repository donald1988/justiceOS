import uuid

from django.conf import settings
from django.db import models

from apps.clients.models import Client
from apps.common.tenancy import TenantQuerySet
from apps.jurisdictions.models import Jurisdiction
from apps.organizations.models import Organization, OrganizationMembership
from apps.professionals.models import PracticeArea


class FirmPracticeArea(models.Model):
    """A practice area a firm adds for its own matters (e.g. "Maritime law"). Kept apart from
    the shared PracticeArea list on purpose: the public directory, matching and intake read only
    the shared list, so a firm's private labels never appear there."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="firm_practice_areas"
    )
    name = models.CharField(max_length=64)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_firm_area_name")
        ]

    def __str__(self) -> str:
        return self.name


class Matter(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ON_HOLD = "ON_HOLD", "On hold"
        CLOSED = "CLOSED", "Closed"
        ARCHIVED = "ARCHIVED", "Archived"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="matters")
    matter_number = models.CharField(max_length=32)
    title = models.CharField(max_length=255)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="matters")
    matter_type = models.CharField(max_length=64, blank=True)
    practice_area = models.ForeignKey(
        PracticeArea, on_delete=models.PROTECT, related_name="matters", null=True, blank=True
    )
    firm_practice_area = models.ForeignKey(
        FirmPracticeArea, on_delete=models.SET_NULL, related_name="matters", null=True, blank=True
    )
    court = models.CharField(max_length=128, blank=True)
    judge = models.CharField(max_length=128, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    stage = models.CharField(max_length=64, blank=True)
    priority = models.CharField(max_length=16, choices=Priority.choices, default=Priority.MEDIUM)
    lead_lawyer = models.ForeignKey(
        OrganizationMembership, on_delete=models.PROTECT, related_name="led_matters"
    )
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="matters_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "matter_number"], name="unique_matter_number_per_org"
            )
        ]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "client"]),
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.matter_number} {self.title}"


class MatterJurisdiction(models.Model):
    class Purpose(models.TextChoices):
        PRIMARY = "PRIMARY", "Primary"
        SECONDARY = "SECONDARY", "Secondary"
        GOVERNING_LAW = "GOVERNING_LAW", "Governing law"
        COURT = "COURT", "Court"
        REGULATORY = "REGULATORY", "Regulatory"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="jurisdictions")
    jurisdiction = models.ForeignKey(
        Jurisdiction, on_delete=models.PROTECT, related_name="matter_links"
    )
    purpose = models.CharField(max_length=16, choices=Purpose.choices, default=Purpose.PRIMARY)
    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=["matter", "purpose"])]


class MatterParticipant(models.Model):
    class Role(models.TextChoices):
        PRIMARY_CLIENT = "PRIMARY_CLIENT", "Primary client"
        OPPOSING_PARTY = "OPPOSING_PARTY", "Opposing party"
        WITNESS = "WITNESS", "Witness"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="participants")
    client = models.ForeignKey(
        Client, on_delete=models.CASCADE, related_name="matter_participations"
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.PRIMARY_CLIENT)
    is_portal_visible = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["matter", "client"], name="unique_matter_participant")
        ]


class MatterAssignment(models.Model):
    class AssignmentRole(models.TextChoices):
        OWNER = "OWNER", "Owner"
        LEAD_ATTORNEY = "LEAD_ATTORNEY", "Lead attorney"
        ASSIGNED_LAWYER = "ASSIGNED_LAWYER", "Assigned lawyer"
        STAFF_COLLABORATOR = "STAFF_COLLABORATOR", "Staff collaborator"
        READ_ONLY_COLLABORATOR = "READ_ONLY_COLLABORATOR", "Read-only collaborator"
        EXTERNAL_COUNSEL = "EXTERNAL_COUNSEL", "External counsel"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="assignments")
    membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="matter_assignments"
    )
    assignment_role = models.CharField(max_length=32, choices=AssignmentRole.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["matter", "membership"], name="unique_matter_assignment"
            )
        ]
        indexes = [models.Index(fields=["matter", "is_active"])]


class MatterPermission(models.Model):
    """Explicit matter-level allow/deny; explicit deny overrides inherited org access."""

    class Effect(models.TextChoices):
        ALLOW = "ALLOW", "Allow"
        DENY = "DENY", "Deny"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="permissions")
    membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="matter_permissions"
    )
    effect = models.CharField(max_length=8, choices=Effect.choices)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["matter", "membership"], name="unique_matter_permission"
            )
        ]


class EthicalWall(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="ethical_walls")
    reason = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)


class EthicalWallMembership(models.Model):
    """A walled-off member; denial always overrides assignment, permission, and grants."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ethical_wall = models.ForeignKey(EthicalWall, on_delete=models.CASCADE, related_name="members")
    membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="ethical_wall_memberships"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["ethical_wall", "membership"], name="unique_ethical_wall_member"
            )
        ]


class TemporaryAccessGrant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="temporary_grants")
    membership = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="temporary_matter_grants"
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    reason = models.CharField(max_length=255)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["matter", "membership"])]


class EmergencyAccessRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        DENIED = "DENIED", "Denied"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(
        Matter, on_delete=models.CASCADE, related_name="emergency_access_requests"
    )
    requested_by = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="emergency_access_requests"
    )
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["matter", "status"])]


class MatterMessage(models.Model):
    """A private, matter-scoped question/answer between a client and the firm.

    The secure, relationship-based analog of a public legal-Q&A forum: unlike a public
    forum post, only the client's own portal access and the firm's matter-access rules
    (ethical walls included) gate who can read or write a given thread.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    author_is_client = models.BooleanField(default=False)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["matter", "created_at"])]
