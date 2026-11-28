import uuid

from django.conf import settings
from django.db import models

from apps.clients.models import Client
from apps.common.tenancy import TenantQuerySet
from apps.matters.models import Matter
from apps.organizations.models import Organization, OrganizationMembership
from apps.professionals.models import PracticeArea


class Document(models.Model):
    class Category(models.TextChoices):
        PLEADINGS = "PLEADINGS", "Pleadings"
        CONTRACTS = "CONTRACTS", "Contracts"
        CORRESPONDENCE = "CORRESPONDENCE", "Correspondence"
        EVIDENCE = "EVIDENCE", "Evidence"
        DISCOVERY = "DISCOVERY", "Discovery"
        MEDICAL_RECORDS = "MEDICAL_RECORDS", "Medical records"
        POLICE_REPORTS = "POLICE_REPORTS", "Police reports"
        FINANCIAL_RECORDS = "FINANCIAL_RECORDS", "Financial records"
        COURT_ORDERS = "COURT_ORDERS", "Court orders"
        WITNESS_STATEMENTS = "WITNESS_STATEMENTS", "Witness statements"
        DEPOSITIONS = "DEPOSITIONS", "Depositions"
        EXHIBITS = "EXHIBITS", "Exhibits"
        RESEARCH = "RESEARCH", "Research"
        CLIENT_DOCUMENTS = "CLIENT_DOCUMENTS", "Client documents"
        OTHER = "OTHER", "Other"

    class Classification(models.TextChoices):
        PUBLIC = "PUBLIC", "Public"
        INTERNAL = "INTERNAL", "Internal"
        CONFIDENTIAL = "CONFIDENTIAL", "Confidential"
        PRIVILEGED = "PRIVILEGED", "Privileged"
        HIGHLY_RESTRICTED = "HIGHLY_RESTRICTED", "Highly restricted"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        ARCHIVED = "ARCHIVED", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="documents"
    )
    matter = models.ForeignKey(Matter, on_delete=models.PROTECT, related_name="documents")
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=32, choices=Category.choices, default=Category.OTHER)
    classification = models.CharField(
        max_length=32, choices=Classification.choices, default=Classification.CONFIDENTIAL
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documents_uploaded"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["organization", "matter"]),
            models.Index(fields=["organization", "classification"]),
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class DocumentVersion(models.Model):
    """Append-only: only the scan-completion step updates status/scan fields after creation."""

    class ProcessingStatus(models.TextChoices):
        QUARANTINED = "QUARANTINED", "Quarantined"
        AVAILABLE = "AVAILABLE", "Available"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    storage_key = models.CharField(max_length=512)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=128)
    size_bytes = models.PositiveBigIntegerField()
    checksum_sha256 = models.CharField(max_length=64)
    processing_status = models.CharField(
        max_length=16, choices=ProcessingStatus.choices, default=ProcessingStatus.QUARANTINED
    )
    scan_result = models.CharField(max_length=16, blank=True)
    extracted_text = models.TextField(
        blank=True,
        default="",
        help_text="Populated by the text-extraction pipeline once AVAILABLE; empty until then.",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["document", "version_number"], name="unique_document_version_number"
            )
        ]
        ordering = ["-version_number"]


class DocumentShare(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="shares")
    client = models.ForeignKey(
        Client, on_delete=models.CASCADE, related_name="document_shares", null=True, blank=True
    )
    membership = models.ForeignKey(
        OrganizationMembership,
        on_delete=models.CASCADE,
        related_name="document_shares",
        null=True,
        blank=True,
    )
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["document", "is_active"])]


class DocumentTemplate(models.Model):
    """A reusable, organization-owned draft a lawyer can turn into a real matter document
    in one step, instead of starting from a blank page or a public generic form."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="document_templates"
    )
    practice_area = models.ForeignKey(
        PracticeArea, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    title = models.CharField(max_length=255)
    category = models.CharField(
        max_length=32, choices=Document.Category.choices, default=Document.Category.OTHER
    )
    description = models.CharField(max_length=500, blank=True)
    body_text = models.TextField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        indexes = [models.Index(fields=["organization", "practice_area"])]

    def __str__(self) -> str:
        return self.title
