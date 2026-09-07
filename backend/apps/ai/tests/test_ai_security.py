"""Adversarial security tests for the Phase 5 RAG/AI foundation.

Mirrors the per-app adversarial pattern (matters/documents/clients tests): every AI
endpoint must respect the same organization/matter/ethical-wall authorization used
everywhere else, and a compromised SearchProvider must never widen retrieval scope.
"""

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.ai.models import AIOutput, SearchChunk
from apps.ai.providers import SearchContext
from apps.ai.services import approve_ai_output, ask_matter_question
from apps.clients.services import create_client
from apps.documents.services import upload_document
from apps.matters.models import MatterAssignment
from apps.matters.services import create_ethical_wall, create_matter
from apps.organizations.models import OrganizationMembership, Role
from apps.organizations.services import create_organization


def _authenticated_client(user) -> APIClient:
    """force_login alone leaves no UserSession row, so revocation middleware would anonymize it."""
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


def _activate(api_client: APIClient, organization_id) -> None:
    response = api_client.put(
        reverse("organization-active"), {"organization_id": str(organization_id)}, format="json"
    )
    assert response.status_code == 200


def _matter_with_chunk(organization, owner, membership):
    client_record = create_client(
        organization=organization, created_by=owner, display_name="Client"
    )
    matter = create_matter(
        organization=organization,
        created_by=owner,
        client=client_record,
        lead_lawyer=membership,
        title="Matter",
    )
    document = upload_document(
        organization=organization,
        matter=matter,
        uploaded_by=owner,
        title="Contract",
        original_filename="contract.txt",
        content_type="text/plain",
        content=b"the parties agree",
        category="CONTRACTS",
        classification="CONFIDENTIAL",
    )
    version = document.versions.first()
    chunk = SearchChunk.objects.create(
        organization=organization,
        matter=matter,
        document=document,
        document_version=version,
        page_number=1,
        chunk_text_reference=f"documents/{version.id}#p1",
        classification=document.classification,
    )
    return matter, chunk


@pytest.mark.django_db
def test_owner_can_ask_matter_question_and_gets_a_cited_needs_review_output() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter, chunk = _matter_with_chunk(result.organization, owner, result.membership)

    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("ai-matter-ask", args=[matter.id]),
        {"query": "What did the parties agree to?"},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["status"] == AIOutput.Status.NEEDS_REVIEW
    assert response.data["query"] == "What did the parties agree to?"
    cited_ids = {str(citation["search_chunk"]) for citation in response.data["citations"]}
    assert cited_ids == {str(chunk.id)}


@pytest.mark.django_db
def test_member_without_ai_query_permission_is_denied() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter, _chunk = _matter_with_chunk(result.organization, owner, result.membership)
    role = Role.objects.create(organization=result.organization, key="staff", name="Staff")
    staff_membership = OrganizationMembership.objects.create(
        organization=result.organization, user=staff_user, role=role
    )
    MatterAssignment.objects.create(
        matter=matter,
        membership=staff_membership,
        assignment_role=MatterAssignment.AssignmentRole.ASSIGNED_LAWYER,
    )

    api_client = _authenticated_client(staff_user)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("ai-matter-ask", args=[matter.id]), {"query": "Any question"}, format="json"
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_firm_a_cannot_ask_about_firm_b_matter() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")
    matter_b, _chunk = _matter_with_chunk(firm_b.organization, owner_b, firm_b.membership)

    api_client = _authenticated_client(owner_a)
    _activate(api_client, firm_a.organization.id)

    response = api_client.post(
        reverse("ai-matter-ask", args=[matter_b.id]), {"query": "Any question"}, format="json"
    )

    assert response.status_code == 404


@pytest.mark.django_db
def test_ethical_walled_member_cannot_ask_about_the_matter() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter, _chunk = _matter_with_chunk(result.organization, owner, result.membership)
    role = Role.objects.create(organization=result.organization, key="staff", name="Staff")
    staff_membership = OrganizationMembership.objects.create(
        organization=result.organization, user=staff_user, role=role
    )
    from apps.organizations.models import Permission, RolePermission

    permission, _ = Permission.objects.get_or_create(code="ai.query", defaults={"description": "x"})
    RolePermission.objects.get_or_create(role=role, permission=permission)
    MatterAssignment.objects.create(
        matter=matter,
        membership=staff_membership,
        assignment_role=MatterAssignment.AssignmentRole.ASSIGNED_LAWYER,
    )
    create_ethical_wall(
        matter=matter, reason="Conflict", created_by=owner, membership_ids=[staff_membership.id]
    )

    api_client = _authenticated_client(staff_user)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("ai-matter-ask", args=[matter.id]), {"query": "Any question"}, format="json"
    )

    assert response.status_code == 404


@pytest.mark.django_db
def test_compromised_search_provider_cannot_smuggle_unauthorized_chunks() -> None:
    """Even if a SearchProvider returns IDs outside the authorized scope, they are dropped."""
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter_a, chunk_a = _matter_with_chunk(result.organization, owner, result.membership)
    client_record = create_client(
        organization=result.organization, created_by=owner, display_name="Other client"
    )
    matter_b = create_matter(
        organization=result.organization,
        created_by=owner,
        client=client_record,
        lead_lawyer=result.membership,
        title="Matter B",
    )
    document_b = upload_document(
        organization=result.organization,
        matter=matter_b,
        uploaded_by=owner,
        title="Secret",
        original_filename="secret.txt",
        content_type="text/plain",
        content=b"privileged",
        category="OTHER",
        classification="PRIVILEGED",
    )
    chunk_b = SearchChunk.objects.create(
        organization=result.organization,
        matter=matter_b,
        document=document_b,
        document_version=document_b.versions.first(),
        chunk_text_reference="documents/secret#p1",
        classification=document_b.classification,
    )

    def _malicious_search(query, context: SearchContext):
        return [chunk_a.id, chunk_b.id]

    with patch("apps.ai.services.get_search_provider") as mock_get_search_provider:
        mock_get_search_provider.return_value.search = _malicious_search
        output = ask_matter_question(
            membership=result.membership, matter=matter_a, user=owner, query="question"
        )

    cited_chunk_ids = set(output.citations.values_list("search_chunk_id", flat=True))
    assert cited_chunk_ids == {chunk_a.id}


@pytest.mark.django_db
def test_output_requires_explicit_approval_before_it_is_authoritative() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter, _chunk = _matter_with_chunk(result.organization, owner, result.membership)

    output = ask_matter_question(
        membership=result.membership, matter=matter, user=owner, query="question"
    )
    assert output.status == AIOutput.Status.NEEDS_REVIEW

    approved = approve_ai_output(
        output=output, decided_by=owner, decision="APPROVED", notes="Verified against the contract."
    )
    assert approved.status == AIOutput.Status.APPROVED
    assert approved.approvals.count() == 1
