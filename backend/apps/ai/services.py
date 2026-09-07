"""RAG/AI services. Authorization always runs before retrieval, per docs/rag-architecture.md:
a SearchProvider is only ever handed IDs already cleared by matter/ethical-wall policy —
it never sees, or decides access to, the full corpus.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.matters.models import Matter
from apps.matters.policies import has_matter_access
from apps.organizations.models import OrganizationMembership

from .models import AIApproval, AIExecution, AIOutput, SearchChunk, SourceCitation
from .providers import AIGenerationRequest, SearchContext, get_ai_provider, get_search_provider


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
            context_chunks=[chunk.chunk_text_reference for chunk in chunks],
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
