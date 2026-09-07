"""RAG/AI services. Authorization always runs before retrieval, per docs/rag-architecture.md:
a SearchProvider is only ever handed IDs already cleared by matter/ethical-wall policy —
it never sees, or decides access to, the full corpus.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.documents.models import DocumentVersion
from apps.matters.models import Matter
from apps.matters.policies import has_matter_access
from apps.organizations.models import OrganizationMembership
from apps.professionals.models import LegalProfessional

from .models import AIApproval, AIExecution, AIOutput, SearchChunk, SourceCitation
from .providers import (
    AIGenerationRequest,
    SearchContext,
    get_ai_provider,
    get_embedding_provider,
    get_search_provider,
)

MAX_CHUNK_CHARS = 800


def _split_into_chunks(text: str, *, max_chars: int = MAX_CHUNK_CHARS) -> list[tuple[int, int]]:
    """Fixed-size character windows over `text`; returns (start_offset, end_offset) pairs.

    Deliberately naive (no paragraph/layout awareness) until OCR layout data exists to chunk
    against instead — see docs/rag-production-plan.md.
    """
    if not text:
        return []
    return [(start, min(start + max_chars, len(text))) for start in range(0, len(text), max_chars)]


def chunk_document_version(version: DocumentVersion) -> int:
    """Populates SearchChunk rows (with local embeddings) from already-extracted text.

    Idempotent: a version that already has chunks is left untouched. The privileged text
    itself is never copied here — only start/end offsets into `version.extracted_text`.
    """
    if SearchChunk.objects.filter(document_version=version).exists():
        return 0
    text = version.extracted_text or ""
    offsets = _split_into_chunks(text)
    if not offsets:
        return 0
    document = version.document
    embeddings = get_embedding_provider().embed([text[start:end] for start, end in offsets])
    created = 0
    for index, (start, end) in enumerate(offsets):
        SearchChunk.objects.create(
            organization=document.organization,
            matter=document.matter,
            document=document,
            document_version=version,
            chunk_index=index,
            start_offset=start,
            end_offset=end,
            chunk_text_reference=f"documents/{version.id}#chunk{index}",
            classification=document.classification,
            embedding=embeddings[index],
            embedding_status=SearchChunk.EmbeddingStatus.INDEXED,
        )
        created += 1
    return created


def resolve_chunk_text(chunk: SearchChunk) -> str:
    """Fetches the actual text a chunk points to; never stored redundantly on the chunk itself."""
    if chunk.start_offset is None or chunk.end_offset is None:
        return chunk.chunk_text_reference  # legacy/hand-created chunk with no real text pipeline
    text = chunk.document_version.extracted_text or ""
    return text[chunk.start_offset : chunk.end_offset]


def _professional_context(*, membership: OrganizationMembership) -> str:
    professional = (
        LegalProfessional.objects.filter(
            organization_id=membership.organization_id, user_id=membership.user_id
        )
        .select_related("professional_type")
        .first()
    )
    if professional is None:
        return ""
    return f"Answering for a {professional.professional_type.display_name}"


def authorized_chunks_for_matter(
    *, membership: OrganizationMembership, matter: Matter
) -> QuerySet[SearchChunk]:
    """The single authorization gate for retrieval: no chunk is visible without matter access."""
    if not has_matter_access(membership=membership, matter=matter):
        return SearchChunk.objects.none()
    return SearchChunk.objects.filter(organization_id=membership.organization_id, matter=matter)


@transaction.atomic
def ask_matter_question(
    *,
    membership: OrganizationMembership,
    matter: Matter,
    user,
    query: str,
    task_type: str = AIExecution.TaskType.MATTER_QA,
) -> AIOutput:
    """The RAG entry point: authorization -> pre-scoped search -> generation -> auditable output."""
    if membership.organization_id != matter.organization_id:
        raise ValidationError("Membership does not belong to this matter's organization.")

    execution = AIExecution.objects.create(
        organization=membership.organization,
        user=user,
        matter=matter,
        task_type=task_type,
        status=AIExecution.Status.RUNNING,
    )

    authorized = authorized_chunks_for_matter(membership=membership, matter=matter)
    context = SearchContext(
        organization_id=membership.organization_id,
        matter_id=matter.id,
        allowed_chunk_ids=list(authorized.values_list("id", flat=True)),
    )
    ranked_chunk_ids = get_search_provider().search(query, context)
    # Re-filter by the authorized queryset even though the provider was only given
    # authorized IDs: a misbehaving/compromised provider can never smuggle in extra rows.
    chunks = list(authorized.filter(id__in=ranked_chunk_ids))

    result = get_ai_provider().generate(
        AIGenerationRequest(
            prompt=query,
            task_type=task_type,
            context_chunks=[resolve_chunk_text(chunk) for chunk in chunks],
            professional_context=_professional_context(membership=membership),
        )
    )

    execution.provider = result.provider
    execution.model = result.model
    execution.token_usage = result.token_usage
    execution.estimated_cost = result.estimated_cost
    execution.status = AIExecution.Status.SUCCEEDED
    execution.completed_at = timezone.now()
    execution.save(
        update_fields=[
            "provider",
            "model",
            "token_usage",
            "estimated_cost",
            "status",
            "completed_at",
        ]
    )

    output = AIOutput.objects.create(
        execution=execution,
        organization=membership.organization,
        matter=matter,
        query=query,
        content=result.content,
        status=AIOutput.Status.NEEDS_REVIEW,
    )
    for chunk in chunks:
        SourceCitation.objects.create(
            output=output, search_chunk=chunk, excerpt_reference=chunk.chunk_text_reference
        )

    record_audit_event(
        action="ai.execution_completed",
        resource_type="ai_output",
        resource_id=output.id,
        organization_id=membership.organization_id,
        actor_id=user.id,
        metadata={"task_type": task_type, "citation_count": len(chunks)},
    )
    return output


@transaction.atomic
def approve_ai_output(*, output: AIOutput, decided_by, decision: str, notes: str = "") -> AIOutput:
    if output.status not in (AIOutput.Status.GENERATED, AIOutput.Status.NEEDS_REVIEW):
        raise ValidationError("Only a generated or needs-review output can be decided.")
    AIApproval.objects.create(output=output, decided_by=decided_by, decision=decision, notes=notes)
    output.status = (
        AIOutput.Status.APPROVED
        if decision == AIApproval.Decision.APPROVED
        else AIOutput.Status.REJECTED
    )
    output.save(update_fields=["status", "updated_at"])
    record_audit_event(
        action="ai.output_decided",
        resource_type="ai_output",
        resource_id=output.id,
        organization_id=output.organization_id,
        actor_id=decided_by.id,
        metadata={"decision": decision},
    )
    return output
