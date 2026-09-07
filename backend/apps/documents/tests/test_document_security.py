import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.services import create_client
from apps.documents.models import Document, DocumentVersion
from apps.documents.policies import client_can_access_document, has_document_access
from apps.documents.scanning import EICAR_TEST_SIGNATURE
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


@pytest.mark.django_db
def test_clean_upload_is_available_and_checksummed() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result, _client_record, matter = _setup_matter(owner)

    document = upload_document(
        organization=result.organization,
        matter=matter,
        uploaded_by=owner,
        title="Engagement Letter",
        original_filename="letter.txt",
        content_type="text/plain",
        content=b"This is a normal, safe document.",
    )

    version = document.versions.first()
    assert version.processing_status == DocumentVersion.ProcessingStatus.AVAILABLE
    assert version.scan_result == "CLEAN"
    assert len(version.checksum_sha256) == 64
    assert has_document_access(membership=result.membership, document=document)


@pytest.mark.django_db
def test_malicious_upload_is_rejected_and_never_available() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result, _client_record, matter = _setup_matter(owner)

    document = upload_document(
        organization=result.organization,
        matter=matter,
        uploaded_by=owner,
        title="Suspicious File",
        original_filename="invoice.txt",
        content_type="text/plain",
        content=EICAR_TEST_SIGNATURE,
    )

    version = document.versions.first()
    assert version.scan_result == "INFECTED"
    assert version.processing_status == DocumentVersion.ProcessingStatus.REJECTED


@pytest.mark.django_db
def test_malicious_upload_via_api_returns_422_and_is_audited() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result, _client_record, matter = _setup_matter(owner)
    api_client = _authenticated_client(owner)
    api_client.put(
        reverse("organization-active"),
        {"organization_id": str(result.organization.id)},
        format="json",
    )
    upload = SimpleUploadedFile("bad.txt", EICAR_TEST_SIGNATURE, content_type="text/plain")

    response = api_client.post(
        reverse("document-upload"),
        {"matter_id": str(matter.id), "title": "Bad File", "file": upload},
        format="multipart",
    )

    assert response.status_code == 422
    document_id = response.data["document"]["id"]
    assert (
        not Document.objects.get(id=document_id)
        .versions.filter(processing_status=DocumentVersion.ProcessingStatus.AVAILABLE)
        .exists()
    )


@pytest.mark.django_db
def test_client_cannot_access_unshared_document() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)
    document = upload_document(
        organization=result.organization,
        matter=matter,
        uploaded_by=owner,
        title="Internal Strategy Memo",
        original_filename="memo.txt",
        content_type="text/plain",
        content=b"Privileged strategy notes.",
    )

    assert not client_can_access_document(client=client_record, document=document)


@pytest.mark.django_db
def test_client_can_access_only_after_explicit_share() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
    MatterParticipant.objects.create(matter=matter, client=client_record, is_portal_visible=True)
    document = upload_document(
        organization=result.organization,
        matter=matter,
        uploaded_by=owner,
        title="Signed Agreement",
        original_filename="agreement.txt",
        content_type="text/plain",
        content=b"Executed agreement.",
    )

    assert not client_can_access_document(client=client_record, document=document)

    share_document_with_client(document=document, client=client_record, shared_by=owner)

    assert client_can_access_document(client=client_record, document=document)


@pytest.mark.django_db
def test_client_without_portal_visible_participation_is_denied_even_if_shared() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result, client_record, matter = _setup_matter(owner)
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

    assert not client_can_access_document(client=client_record, document=document)


@pytest.mark.django_db
def test_firm_a_cannot_access_firm_b_document_by_guessed_uuid() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    result_a, _client_a, _matter_a = _setup_matter(owner_a)
    result_b, _client_b, matter_b = _setup_matter(owner_b)
    document_b = upload_document(
        organization=result_b.organization,
        matter=matter_b,
        uploaded_by=owner_b,
        title="Firm B Document",
        original_filename="doc.txt",
        content_type="text/plain",
        content=b"Firm B content.",
    )

    api_client = _authenticated_client(owner_a)
    api_client.put(
        reverse("organization-active"),
        {"organization_id": str(result_a.organization.id)},
        format="json",
    )

    response = api_client.get(reverse("document-detail", args=[document_b.id]))

    assert response.status_code == 404
