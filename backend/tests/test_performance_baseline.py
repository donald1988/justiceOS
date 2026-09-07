"""Phase 1G performance baseline: catch N+1 regressions in list endpoints.

apps.matters.policies.bulk_matter_access and the document list view batch the
matter-access check so query counts stay bounded regardless of how many
matters/documents a firm has (previously one has_matter_access()/
has_document_access() call, and up to 4 extra queries, per row). These tests
pin that bound so a future per-row check does not silently reintroduce an N+1.
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.services import create_client
from apps.documents.services import upload_document
from apps.matters.services import create_matter
from apps.organizations.services import create_organization

MATTER_COUNT = 20
DOCUMENT_COUNT = 20


def _authenticated_client(user) -> APIClient:
    """force_login alone leaves no UserSession row, so revocation middleware would anonymize it."""
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


@pytest.mark.django_db
def test_matter_list_query_count_is_bounded_regardless_of_matter_count(
    django_assert_max_num_queries,
) -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    client_record = create_client(
        organization=result.organization, created_by=owner, display_name="Client"
    )
    for index in range(MATTER_COUNT):
        create_matter(
            organization=result.organization,
            created_by=owner,
            client=client_record,
            lead_lawyer=result.membership,
            title=f"Matter {index}",
        )

    api_client = _authenticated_client(owner)
    api_client.put(
        reverse("organization-active"),
        {"organization_id": str(result.organization.id)},
        format="json",
    )

    with django_assert_max_num_queries(12):
        response = api_client.get(reverse("matter-list-create"))

    assert response.status_code == 200
    assert len(response.data) == MATTER_COUNT


@pytest.mark.django_db
def test_document_list_query_count_is_bounded_regardless_of_document_count(
    django_assert_max_num_queries,
) -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    client_record = create_client(
        organization=result.organization, created_by=owner, display_name="Client"
    )
    matter = create_matter(
        organization=result.organization,
        created_by=owner,
        client=client_record,
        lead_lawyer=result.membership,
        title="Matter",
    )
    for index in range(DOCUMENT_COUNT):
        upload_document(
            organization=result.organization,
            matter=matter,
            uploaded_by=owner,
            title=f"Document {index}",
            original_filename="notes.txt",
            content_type="text/plain",
            content=f"content {index}".encode(),
            category="OTHER",
            classification="CONFIDENTIAL",
        )

    api_client = _authenticated_client(owner)
    api_client.put(
        reverse("organization-active"),
        {"organization_id": str(result.organization.id)},
        format="json",
    )

    with django_assert_max_num_queries(12):
        response = api_client.get(reverse("document-list"))

    assert response.status_code == 200
    assert len(response.data) == DOCUMENT_COUNT
