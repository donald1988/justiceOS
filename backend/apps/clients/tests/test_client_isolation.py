from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.models import ClientPortalAccess, ClientPortalInvitation
from apps.clients.services import (
    accept_client_portal_invitation,
    create_client,
    invite_client_portal_access,
)
from apps.organizations.services import create_organization


def _authenticated_client(user) -> APIClient:
    """force_login alone leaves no UserSession row, so revocation middleware would anonymize it."""
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


@pytest.mark.django_db
def test_firm_a_cannot_view_firm_b_clients() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")
    client_b = create_client(
        organization=firm_b.organization, created_by=owner_b, display_name="Firm B Client"
    )

    api_client = _authenticated_client(owner_a)
    activate_response = api_client.put(
        reverse("organization-active"),
        {"organization_id": str(firm_a.organization.id)},
        format="json",
    )

    list_response = api_client.get(reverse("client-list-create"))
    detail_response = api_client.get(reverse("client-detail", args=[client_b.id]))

    assert activate_response.status_code == 200
    assert list_response.status_code == 200
    assert list_response.data == []
    assert detail_response.status_code == 404


@pytest.mark.django_db
def test_client_portal_invitation_requires_matching_email() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    intruder = get_user_model().objects.create_user("intruder@example.com", "Strong-password-2026")
    firm = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    client_record = create_client(
        organization=firm.organization,
        created_by=owner,
        display_name="Client",
        primary_email="client@example.com",
    )
    token = invite_client_portal_access(
        client=client_record, invited_by=owner, email="client@example.com"
    )

    with pytest.raises(ValidationError):
        accept_client_portal_invitation(user=intruder, token=token)

    assert not ClientPortalAccess.objects.filter(client=client_record, user=intruder).exists()


@pytest.mark.django_db
def test_client_portal_invitation_is_single_use() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    firm = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    client_record = create_client(
        organization=firm.organization,
        created_by=owner,
        display_name="Client",
        primary_email="client@example.com",
    )
    token = invite_client_portal_access(
        client=client_record, invited_by=owner, email="client@example.com"
    )

    # Accepting is tied to the email address, so it has to be confirmed first.
    with pytest.raises(ValidationError, match="Confirm your email"):
        accept_client_portal_invitation(user=client_user, token=token)
    client_user.is_email_verified = True
    client_user.save()

    access = accept_client_portal_invitation(user=client_user, token=token)

    assert access.is_active
    with pytest.raises(ValidationError):
        accept_client_portal_invitation(user=client_user, token=token)


@pytest.mark.django_db
def test_expired_client_portal_invitation_is_rejected() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    client_user = get_user_model().objects.create_user("client@example.com", "Strong-password-2026")
    firm = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    client_record = create_client(
        organization=firm.organization,
        created_by=owner,
        display_name="Client",
        primary_email="client@example.com",
    )
    token = invite_client_portal_access(
        client=client_record, invited_by=owner, email="client@example.com"
    )
    invitation = ClientPortalInvitation.objects.get(client=client_record)
    invitation.expires_at = timezone.now() - timedelta(seconds=1)
    invitation.save(update_fields=["expires_at"])

    with pytest.raises(ValidationError):
        accept_client_portal_invitation(user=client_user, token=token)
