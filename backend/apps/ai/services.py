"""RAG/AI services. Authorization always runs before retrieval, per docs/rag-architecture.md:
a SearchProvider is only ever handed IDs already cleared by matter/ethical-wall policy —
it never sees, or decides access to, the full corpus.
"""

from django.conf import settings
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

from .extraction import PAGE_BREAK
from .legal_sources import (
    JurisdictionRequired,
    LegalContext,
    describe_jurisdiction,
    is_jurisdiction_dependent,
    legal_chunk_label,
    resolve_governing_jurisdiction,
    retrieve_legal_chunks,
)
from .models import AIApproval, AIExecution, AIOutput, SearchChunk, SourceCitation
from .providers import (
    AIGenerationRequest,
    AIProviderError,
    SearchContext,
    get_ai_provider,
    get_embedding_provider,
    get_search_provider,
)

MAX_CHUNK_CHARS = 800
DEFAULT_MAX_CONTEXT_CHUNKS = 12


def _split_into_chunks(text: str, *, max_chars: int = MAX_CHUNK_CHARS) -> list[tuple[int, int]]:
    """Contiguous windows of at most `max_chars` covering all of `text` with no gaps/overlaps.

    Each window ends at the latest page break, paragraph break, sentence end or whitespace in
    its final 30%, so chunks rarely split a word or sentence; text with no such boundary falls
    back to a hard cut at `max_chars`. Returns (start_offset, end_offset) pairs.
    """
    if not text:
        return []
    offsets: list[tuple[int, int]] = []
    start = 0
    length = len(text)
    while start < length:
        hard_end = min(start + max_chars, length)
        end = hard_end
        if hard_end < length:
            floor = start + int(max_chars * 0.7)
            window = text[floor:hard_end]
            for boundary in (PAGE_BREAK, "\n\n", ". ", "\n", " "):
                position = window.rfind(boundary)
                if position != -1:
                    end = floor + position + len(boundary)
                    break
        offsets.append((start, end))
        start = end
    return offsets


def _page_number_at(text: str, offset: int) -> int | None:
    """1-based page for an offset when the extractor emitted page breaks, else None."""
    if PAGE_BREAK not in text:
        return None
    return text.count(PAGE_BREAK, 0, offset) + 1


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
        page = _page_number_at(text, start)
        SearchChunk.objects.create(
            organization=document.organization,
            matter=document.matter,
            document=document,
            document_version=version,
            chunk_index=index,
            page_number=page,
            start_offset=start,
            end_offset=end,
            chunk_text_reference=(
                f"documents/{version.id}#p{page}-chunk{index}"
                if page
                else f"documents/{version.id}#chunk{index}"
            ),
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
    return text[chunk.start_offset : chunk.end_offset].replace(PAGE_BREAK, "\n")


def _chunk_label(chunk: SearchChunk) -> str:
    label = chunk.document.title or "Document"
    if chunk.page_number:
        label += f", p. {chunk.page_number}"
    return label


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


def ask_matter_question(
    *,
    membership: OrganizationMembership,
    matter: Matter,
    user,
    query: str,
    task_type: str = AIExecution.TaskType.MATTER_QA,
    jurisdiction_code: str = "",
) -> AIOutput:
    """The RAG entry point: authorization -> pre-scoped search -> generation -> auditable output.

    Context = the matter's authorized document chunks, plus public legal sources of the governing
    jurisdiction and the law above it (never any other jurisdiction's).

    Deliberately not one big transaction: the provider call may be a slow network request, and a
    failed call must still leave a FAILED `AIExecution` behind for audit/cost tracking.
    Raises AIProviderError when generation fails, JurisdictionRequired when the question is about
    the law and no governing jurisdiction is known, ValidationError for an unknown jurisdiction.
    """
    if membership.organization_id != matter.organization_id:
        raise ValidationError("Membership does not belong to this matter's organization.")

    jurisdiction = resolve_governing_jurisdiction(matter=matter, code=jurisdiction_code)
    if jurisdiction is None and is_jurisdiction_dependent(query):
        # Asking costs one click; answering under the wrong law can cost the case.
        raise JurisdictionRequired

    execution = AIExecution.objects.create(
        organization=membership.organization,
        user=user,
        matter=matter,
        jurisdiction=jurisdiction,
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
    by_id = {
        chunk.id: chunk
        for chunk in authorized.filter(id__in=ranked_chunk_ids).select_related(
            "document", "document_version"
        )
    }
    # Keep the provider's ranking (the queryset's default ordering would discard it), then cap
    # how much context reaches generation.
    max_chunks = getattr(settings, "AI_MAX_CONTEXT_CHUNKS", DEFAULT_MAX_CONTEXT_CHUNKS)
    chunks = [by_id[chunk_id] for chunk_id in dict.fromkeys(ranked_chunk_ids) if chunk_id in by_id]
    chunks = chunks[:max_chunks]
    legal: LegalContext | None = (
        retrieve_legal_chunks(query=query, jurisdiction=jurisdiction) if jurisdiction else None
    )
    legal_chunks = legal.chunks if legal else []

    try:
        result = get_ai_provider().generate(
            AIGenerationRequest(
                prompt=query,
                task_type=task_type,
                context_chunks=[resolve_chunk_text(chunk) for chunk in chunks]
                + [chunk.text for chunk in legal_chunks],
                context_titles=[_chunk_label(chunk) for chunk in chunks]
                + [legal_chunk_label(chunk) for chunk in legal_chunks],
                professional_context=_professional_context(membership=membership),
                jurisdiction_context=describe_jurisdiction(legal.chain) if legal else "",
                legal_source_count=len(legal_chunks),
            )
        )
    except AIProviderError as error:
        execution.status = AIExecution.Status.FAILED
        execution.failure_reason = error.public_message[:255]
        execution.completed_at = timezone.now()
        execution.save(update_fields=["status", "failure_reason", "completed_at"])
        record_audit_event(
            action="ai.execution_failed",
            resource_type="ai_execution",
            resource_id=execution.id,
            organization_id=membership.organization_id,
            actor_id=user.id,
            success=False,
            metadata={"task_type": task_type, "retryable": error.retryable},
        )
        raise

    # Context indexes: matter chunks first, then legal-source chunks.
    if result.cited_context_indexes is None:
        cited_indexes = list(range(len(chunks) + len(legal_chunks)))
    else:
        cited_indexes = sorted(set(result.cited_context_indexes))
    cited_chunks = [chunks[i] for i in cited_indexes if 0 <= i < len(chunks)]
    cited_legal = [
        legal_chunks[i - len(chunks)]
        for i in cited_indexes
        if len(chunks) <= i < len(chunks) + len(legal_chunks)
    ]

    with transaction.atomic():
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
        for chunk in cited_chunks:
            SourceCitation.objects.create(
                output=output, search_chunk=chunk, excerpt_reference=chunk.chunk_text_reference
            )
        for legal_chunk in cited_legal:
            SourceCitation.objects.create(
                output=output,
                legal_source_chunk=legal_chunk,
                excerpt_reference=f"legal-sources/{legal_chunk.source_id}#chunk{legal_chunk.chunk_index}",
            )

        record_audit_event(
            action="ai.execution_completed",
            resource_type="ai_output",
            resource_id=output.id,
            organization_id=membership.organization_id,
            actor_id=user.id,
            metadata={
                "task_type": task_type,
                "citation_count": len(cited_chunks) + len(cited_legal),
                "legal_citation_count": len(cited_legal),
                "context_chunk_count": len(chunks) + len(legal_chunks),
                "jurisdiction": jurisdiction.code if jurisdiction else None,
            },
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
