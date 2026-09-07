"""Adversarial security tests for the Phase 7 client-portal browsing foundation.

Reuses the same `MatterParticipant.is_portal_visible`/`DocumentShare` authorization
state that apps.documents.policies already enforces internally (no parallel model),
per docs/permissions.md's "Client Portal" section.
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.models import ClientPortalAccess
from apps.clients.services import create_client
from apps.documents.services import share_document_with_client, upload_document
from apps.matters.models import MatterParticipant
from apps.matters.services import create_matter
from apps.organizations.services import create_organization


def _authenticated_client(user) -> APIClient:
    """force_login alone leaves no UserSession row, so revocation middleware would anonymize it."""
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


def _setup_matter(owner):
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    client_record = create_client(
        organization=result.organization, created_by=owner, display_name="Client"
    )
    matter = create_matter(
        organization=result.organization,
        created_by=owner,
        client=client_record,
        lead_lawyer=result.membership,
        title="Case One",
    )
    return result, client_record, matter


def _grant_portal_access(*, client_record, user) -> ClientPortalAccess:
    return ClientPortalAccess.objects.create(
        organization=client_record.organization, client=client_record, user=user
    )


@pytest.mark.django_db
def test_portal_user_sees_only_their_own_client_and_portal_visible_matter() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)
    _grant_portal_access(client_record=client_record, user=client_user)

    api_client = _authenticated_client(client_user)

    clients_response = api_client.get(reverse("portal-client-list"))
    assert [row["id"] for row in clients_response.data] == [str(client_record.id)]

    matters_response = api_client.get(reverse("portal-matter-list", args=[client_record.id]))
    assert [row["id"] for row in matters_response.data] == [str(matter.id)]


@pytest.mark.django_db
def test_portal_user_cannot_see_a_matter_that_is_not_portal_visible() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=False)
    _grant_portal_access(client_record=client_record, user=client_user)

    api_client = _authenticated_client(client_user)

    matters_response = api_client.get(reverse("portal-matter-list", args=[client_record.id]))
    assert matters_response.data == []

    detail_response = api_client.get(
        reverse("portal-matter-detail", args=[client_record.id, matter.id])
    )
    assert detail_response.status_code == 404


@pytest.mark.django_db
def test_portal_user_cannot_view_document_without_explicit_share() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)
    _grant_portal_access(client_record=client_record, user=client_user)
    document = upload_document(
        organization=result.organization,
        matter=matter,
        uploaded_by=owner,
        title="Internal Strategy Memo",
        original_filename="memo.txt",
        content_type="text/plain",
        content=b"Privileged strategy notes.",
    )

    api_client = _authenticated_client(client_user)

    list_response = api_client.get(
        reverse("portal-matter-document-list", args=[client_record.id, matter.id])
    )
    assert list_response.data == []

    detail_response = api_client.get(
        reverse("portal-document-detail", args=[client_record.id, document.id])
    )
    assert detail_response.status_code == 404


@pytest.mark.django_db
def test_portal_user_gains_document_access_only_after_explicit_share() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)
    _grant_portal_access(client_record=client_record, user=client_user)
    document = upload_document(
        organization=result.organization,
        matter=matter,
        uploaded_by=owner,
        title="Signed Agreement",
        original_filename="agreement.txt",
        content_type="text/plain",
        content=b"Executed agreement.",
    )
    share_document_with_client(document=document, client=client_record, shared_by=owner)

    api_client = _authenticated_client(client_user)

    list_response = api_client.get(
        reverse("portal-matter-document-list", args=[client_record.id, matter.id])
    )
    assert [row["id"] for row in list_response.data] == [str(document.id)]

    detail_response = api_client.get(
        reverse("portal-document-detail", args=[client_record.id, document.id])
    )
    assert detail_response.status_code == 200


@pytest.mark.django_db
def test_user_without_portal_access_cannot_reach_another_clients_data() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    outsider = get_user_model().objects.create_user("outsider@example.com", "Strong-password-2026")
    _result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)

    api_client = _authenticated_client(outsider)

    clients_response = api_client.get(reverse("portal-client-list"))
    assert clients_response.data == []

    matters_response = api_client.get(reverse("portal-matter-list", args=[client_record.id]))
    assert matters_response.status_code == 404


@pytest.mark.django_db
def test_revoked_portal_access_is_denied() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    _result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)
    access = _grant_portal_access(client_record=client_record, user=client_user)
    access.is_active = False
    access.save(update_fields=["is_active"])

    api_client = _authenticated_client(client_user)

    matters_response = api_client.get(reverse("portal-matter-list", args=[client_record.id]))

    assert matters_response.status_code == 404


@pytest.mark.django_db
def test_internal_lawyer_without_portal_access_gets_empty_client_list() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    _result, _client_record, _matter = _setup_matter(owner)

    api_client = _authenticated_client(owner)

    response = api_client.get(reverse("portal-client-list"))

    assert response.data == []
