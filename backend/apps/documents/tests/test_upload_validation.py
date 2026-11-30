import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.documents.models import Document
from apps.documents.tests.test_document_security import _authenticated_client, _setup_matter


def _post(owner, upload):
    result, _client_record, matter = _setup_matter(owner)
    api_client = _authenticated_client(owner)
    api_client.put(
        reverse("organization-active"),
        {"organization_id": str(result.organization.id)},
        format="json",
    )
    return api_client.post(
        reverse("document-upload"),
        {"matter_id": str(matter.id), "title": "Upload", "file": upload},
        format="multipart",
    )


@pytest.fixture
def owner():
    return get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")


@pytest.mark.django_db
def test_allowed_pdf_upload_is_accepted(owner) -> None:
    upload = SimpleUploadedFile("brief.PDF", b"%PDF-1.4 minimal", content_type="application/pdf")
    response = _post(owner, upload)
    assert response.status_code == 201
    assert Document.objects.count() == 1


@pytest.mark.django_db
def test_oversize_upload_is_rejected_before_storage(owner, settings) -> None:
    settings.DOCUMENT_MAX_UPLOAD_MB = 1
    upload = SimpleUploadedFile("big.txt", b"a" * (1024 * 1024 + 1), content_type="text/plain")
    response = _post(owner, upload)
    assert response.status_code == 400
    assert "limit" in str(response.data["file"])
    assert Document.objects.count() == 0


@pytest.mark.parametrize("filename", ["page.html", "logo.svg", "run.exe", "script.js", "noext"])
@pytest.mark.django_db
def test_disallowed_extensions_are_rejected(owner, filename) -> None:
    upload = SimpleUploadedFile(filename, b"content", content_type="application/octet-stream")
    response = _post(owner, upload)
    assert response.status_code == 400
    assert Document.objects.count() == 0


@pytest.mark.django_db
def test_executable_renamed_to_pdf_is_rejected(owner) -> None:
    upload = SimpleUploadedFile("invoice.pdf", b"MZ\x90\x00payload", content_type="application/pdf")
    response = _post(owner, upload)
    assert response.status_code == 400
    assert "Executable" in str(response.data["file"])


@pytest.mark.django_db
def test_empty_file_is_rejected(owner) -> None:
    upload = SimpleUploadedFile("empty.txt", b"", content_type="text/plain")
    response = _post(owner, upload)
    assert response.status_code == 400
