"""AI/RAG execution, output, approval, and chunk-metadata models.

Per docs/ai-architecture.md and docs/rag-architecture.md.
"""

import uuid

from django.conf import settings
from django.db import models

from apps.common.tenancy import TenantQuerySet
from apps.jurisdictions.models import Jurisdiction
from apps.matters.models import Matter
from apps.organizations.models import Organization
from apps.professionals.models import ProfessionalType


class AIExecution(models.Model):
    """Every AI call is persisted for audit, cost tracking, and model evaluation."""

    class TaskType(models.TextChoices):
        CLASSIFICATION = "CLASSIFICATION", "Classification"
        SUMMARY = "SUMMARY", "Summary"
        MATTER_QA = "MATTER_QA", "Matter question answering"
        DRAFT = "DRAFT", "Client communication draft"
        COURT_PREP = "COURT_PREP", "Court preparation reasoning"
        INTAKE_TRIAGE = "INTAKE_TRIAGE", "Intake triage"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="ai_executions"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ai_executions"
    )
    professional_type = models.ForeignKey(
        ProfessionalType, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    matter = models.ForeignKey(
        Matter, on_delete=models.PROTECT, null=True, blank=True, related_name="ai_executions"
    )
    jurisdiction = models.ForeignKey(
        Jurisdiction, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    task_type = models.CharField(max_length=32, choices=TaskType.choices)
    provider = models.CharField(max_length=64, blank=True)
    model = models.CharField(max_length=128, blank=True)
    prompt_version = models.CharField(max_length=32, default="v1")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    token_usage = models.PositiveIntegerField(default=0)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    failure_reason = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["organization", "matter"]),
            models.Index(fields=["organization", "started_at"]),
        ]
        ordering = ["-started_at"]


class SearchChunk(models.Model):
    """Chunk metadata/provenance; the privileged text itself lives in document storage, not here."""

    class EmbeddingStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        INDEXED = "INDEXED", "Indexed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="search_chunks"
    )
    matter = models.ForeignKey(Matter, on_delete=models.PROTECT, related_name="search_chunks")
    document = models.ForeignKey(
        "documents.Document", on_delete=models.CASCADE, related_name="search_chunks"
    )
    document_version = models.ForeignKey(
        "documents.DocumentVersion", on_delete=models.CASCADE, related_name="search_chunks"
    )
    page_number = models.PositiveIntegerField(null=True, blank=True)
    section = models.CharField(max_length=255, blank=True)
    paragraph = models.PositiveIntegerField(null=True, blank=True)
    chunk_index = models.PositiveIntegerField(default=0)
    start_offset = models.PositiveIntegerField(
        null=True, blank=True, help_text="Character offset into document_version.extracted_text."
    )
    end_offset = models.PositiveIntegerField(null=True, blank=True)
    chunk_text_reference = models.CharField(max_length=512)
    classification = models.CharField(max_length=32)
    search_provider_reference = models.CharField(max_length=255, blank=True)
    embedding = models.JSONField(
        null=True,
        blank=True,
        help_text="Local, no-vendor similarity vector; never a copy of privileged text.",
    )
    embedding_status = models.CharField(
        max_length=16, choices=EmbeddingStatus.choices, default=EmbeddingStatus.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["organization", "matter"]),
            models.Index(fields=["document_version"]),
        ]
        ordering = ["document_version", "page_number", "paragraph"]


class AIOutput(models.Model):
    """`GENERATED`/`NEEDS_REVIEW` content is never authoritative until an `AIApproval` exists."""

    class Status(models.TextChoices):
        GENERATED = "GENERATED", "Generated"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        SUPERSEDED = "SUPERSEDED", "Superseded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    execution = models.OneToOneField(AIExecution, on_delete=models.CASCADE, related_name="output")
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="ai_outputs"
    )
    matter = models.ForeignKey(
        Matter, on_delete=models.PROTECT, null=True, blank=True, related_name="ai_outputs"
    )
    query = models.TextField(blank=True, default="")
    content = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.NEEDS_REVIEW)
    superseded_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="supersedes"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["organization", "matter"])]
        ordering = ["-created_at"]


class SourceCitation(models.Model):
    """Exact source mapping so every AI answer can cite precisely where a fact came from."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    output = models.ForeignKey(AIOutput, on_delete=models.CASCADE, related_name="citations")
    search_chunk = models.ForeignKey(
        SearchChunk, on_delete=models.PROTECT, related_name="citations"
    )
    excerpt_reference = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class AIApproval(models.Model):
    """Immutable decision record; this is the only mechanism that moves an output out of review."""

    class Decision(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    output = models.ForeignKey(AIOutput, on_delete=models.PROTECT, related_name="approvals")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ai_approvals"
    )
    decision = models.CharField(max_length=16, choices=Decision.choices)
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise RuntimeError("AI approvals are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("AI approvals cannot be deleted.")
