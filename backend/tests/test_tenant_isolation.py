"""Phase 1G cross-cutting authorization sweep.

Per-app adversarial tests already exist (apps/clients, apps/matters, apps/documents
tests). This suite adds a single cross-cutting sweep across every tenant-scoped
resource type and the session/rate-limit boundaries called out in
docs/threat-model.md, so a regression in any one resource's tenant scoping is
caught here even if the per-app suite is not updated.
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.services import create_client
from apps.documents.services import upload_document
from apps.matters.services import create_matter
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


@pytest.mark.django_db
def test_firm_a_gets_generic_404_for_every_firm_b_resource_type() -> None:
    """A guessed UUID for any other firm's client, matter, or document must 404, never leak."""
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")

    client_b = create_client(
        organization=firm_b.organization, created_by=owner_b, display_name="Firm B Client"
    )
    matter_b = create_matter(
        organization=firm_b.organization,
        created_by=owner_b,
        client=client_b,
        lead_lawyer=firm_b.membership,
        title="Firm B Matter",
    )
    document_b = upload_document(
        organization=firm_b.organization,
        matter=matter_b,
        uploaded_by=owner_b,
        title="Firm B Document",
        original_filename="notes.txt",
        content_type="text/plain",
        content=b"privileged content",
        category="OTHER",
        classification="CONFIDENTIAL",
    )

    api_client = _authenticated_client(owner_a)
    _activate(api_client, firm_a.organization.id)

    assert api_client.get(reverse("client-detail", args=[client_b.id])).status_code == 404
    assert api_client.get(reverse("matter-detail", args=[matter_b.id])).status_code == 404
    assert api_client.get(reverse("document-detail", args=[document_b.id])).status_code == 404

    # List endpoints must never include the other firm's rows either.
    assert api_client.get(reverse("client-list-create")).data == []
    assert api_client.get(reverse("matter-list-create")).data == []
    assert api_client.get(reverse("document-list")).data == []


@pytest.mark.django_db
def test_cross_tenant_active_organization_activation_is_denied() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")

    api_client = _authenticated_client(owner_a)
    response = api_client.put(
        reverse("organization-active"),
        {"organization_id": str(firm_b.organization.id)},
        format="json",
    )

    assert response.status_code in (400, 403, 404)


@pytest.mark.django_db
def test_revoked_session_cannot_reuse_cookie_for_authenticated_request() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    create_organization(owner=owner, name="Firm", timezone="America/New_York")
    api_client = _authenticated_client(owner)

    assert api_client.get(reverse("session")).status_code == 200

    UserSession.objects.filter(user=owner).update(revoked_at=timezone.now())

    response = api_client.get(reverse("session"))
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_login_endpoint_is_rate_limited() -> None:
    from django.core.cache import cache

    cache.clear()
    api_client = APIClient()
    responses = [
        api_client.post(
            reverse("login"),
            {"email": "nobody@example.com", "password": "wrong-password"},
            format="json",
        )
        for _ in range(15)
    ]

    statuses = {response.status_code for response in responses}
    assert 429 in statuses, "login endpoint must throttle repeated attempts (docs/security.md)"
