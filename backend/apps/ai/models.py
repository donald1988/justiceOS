"""AI/RAG execution, output, approval, and chunk-metadata models.

Per docs/ai-architecture.md and docs/rag-architecture.md.
"""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.common.tenancy import TenantQuerySet
from apps.jurisdictions.models import Jurisdiction
from apps.matters.models import Matter
from apps.organizations.models import Organization
from apps.professionals.models import PracticeArea, ProfessionalType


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


# Licences that allow storing and quoting the text. Anything else is rejected at import; adding
# one is a legal decision, so it is a setting rather than an admin field.
ALLOWED_LICENCES = frozenset(
    getattr(
        settings,
        "LEGAL_SOURCE_ALLOWED_LICENCES",
        (
            "public-domain",  # e.g. US federal/state government works, many official gazettes
            "CC0-1.0",
            "CC-BY-4.0",
            "CC-BY-SA-4.0",
            "etalab-2.0",  # France: Licence Ouverte (Légifrance, data.gouv.fr)
            "OGL-UK-3.0",  # UK Open Government Licence (legislation.gov.uk)
            "OGL-CA-2.0",  # Open Government Licence - Canada
            "EU-reuse",  # Commission Decision 2011/833/EU (EUR-Lex)
        ),
    )
)


class LegalSource(models.Model):
    """A public legal text (statute, regulation, decision, treaty, official guidance).

    Unlike matter documents this is public, non-tenant data, so its text is stored here. Only
    openly licensed texts are accepted (`ALLOWED_LICENCES`), and every
    source records where and when it was retrieved so answers can show how fresh it is.
    """

    class SourceType(models.TextChoices):
        CONSTITUTION = "CONSTITUTION", "Constitution"
        TREATY = "TREATY", "Treaty / uniform act"
        STATUTE = "STATUTE", "Statute / code"
        REGULATION = "REGULATION", "Regulation"
        CASE_LAW = "CASE_LAW", "Court decision"
        GUIDANCE = "GUIDANCE", "Official guidance"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    jurisdiction = models.ForeignKey(
        Jurisdiction, on_delete=models.PROTECT, related_name="legal_sources"
    )
    source_type = models.CharField(max_length=16, choices=SourceType.choices)
    title = models.CharField(max_length=255)
    citation = models.CharField(
        max_length=255,
        blank=True,
        help_text='How lawyers cite it, e.g. "Tex. Prop. Code § 92.103".',
    )
    language = models.CharField(max_length=8, default="en")
    publisher = models.CharField(max_length=255, blank=True)
    url = models.URLField(max_length=500, help_text="Official page the text was retrieved from.")
    licence = models.CharField(max_length=64)
    practice_areas = models.ManyToManyField(PracticeArea, blank=True, related_name="legal_sources")
    effective_date = models.DateField(null=True, blank=True)
    retrieved_at = models.DateTimeField(help_text="When the text was fetched from `url`.")
    text = models.TextField()
    content_hash = models.CharField(max_length=64, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["url", "language"], name="unique_legal_source_url")
        ]
        indexes = [models.Index(fields=["jurisdiction", "is_active"])]
        ordering = ["jurisdiction__code", "title"]

    def __str__(self) -> str:
        return self.citation or self.title

    def clean(self) -> None:
        if self.licence not in ALLOWED_LICENCES:
            raise ValidationError(
                {"licence": f"{self.licence or '(missing)'} is not an allowed open licence."}
            )


class LegalSourceChunk(models.Model):
    """A retrievable window of a legal source. Chunks are never edited: when a source's text
    changes, new chunks are created and the old ones stop being current, so citations in past
    answers still point at the exact text that was used."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(LegalSource, on_delete=models.CASCADE, related_name="chunks")
    content_hash = models.CharField(max_length=64)
    chunk_index = models.PositiveIntegerField()
    text = models.TextField()
    embedding = models.JSONField()
    is_current = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["source", "is_current"])]
        ordering = ["source", "chunk_index"]


class SourceCitation(models.Model):
    """Exact source mapping so every AI answer can cite precisely where a fact came from: either
    a chunk of one of the matter's documents or a chunk of a public legal source."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    output = models.ForeignKey(AIOutput, on_delete=models.CASCADE, related_name="citations")
    search_chunk = models.ForeignKey(
        SearchChunk, on_delete=models.PROTECT, null=True, blank=True, related_name="citations"
    )
    legal_source_chunk = models.ForeignKey(
        LegalSourceChunk,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="citations",
    )
    excerpt_reference = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(search_chunk__isnull=False, legal_source_chunk__isnull=True)
                    | models.Q(search_chunk__isnull=True, legal_source_chunk__isnull=False)
                ),
                name="citation_has_exactly_one_source",
            )
        ]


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
