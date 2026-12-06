from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.organizations.models import Permission, UserPermission
from apps.organizations.policies import has_permission
from apps.organizations.services import (
    accept_invitation,
    create_organization,
    invite_member,
    set_direct_permission,
)


@pytest.mark.django_db
def test_user_cannot_activate_another_users_organization() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    intruder = get_user_model().objects.create_user("intruder@example.com", "Strong-password-2026")
    organization = create_organization(
        owner=owner, name="Owner Firm", timezone="America/New_York"
    ).organization
    client = APIClient()
    client.force_login(intruder)

    response = client.put(
        reverse("organization-active"), {"organization_id": str(organization.id)}, format="json"
    )

    assert response.status_code == 403
    assert "active_organization_id" not in client.session


@pytest.mark.django_db
def test_expired_deny_does_not_override_role_permission() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Owner Firm", timezone="America/New_York")
    permission = Permission.objects.get(code="audit.view")

    set_direct_permission(
        membership=result.membership,
        permission=permission,
        effect=UserPermission.Effect.DENY,
        expires_at=timezone.now() - timedelta(seconds=1),
    )

    assert has_permission(membership=result.membership, permission_code="audit.view")

    set_direct_permission(
        membership=result.membership,
        permission=permission,
        effect=UserPermission.Effect.DENY,
    )

    assert not has_permission(membership=result.membership, permission_code="audit.view")


@pytest.mark.django_db
def test_invitation_requires_matching_email_and_is_single_use() -> None:
    user_model = get_user_model()
    owner = user_model.objects.create_user("owner@example.com", "Strong-password-2026")
    invitee = user_model.objects.create_user("invitee@example.com", "Strong-password-2026")
    other_user = user_model.objects.create_user("other@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Owner Firm", timezone="America/New_York")
    token = invite_member(
        organization=result.organization,
        invited_by=owner,
        email=invitee.email,
        role=result.membership.role,
    )

    other_user.is_email_verified = True
    other_user.save()
    with pytest.raises(ValidationError):
        accept_invitation(user=other_user, token=token)
    with pytest.raises(ValidationError, match="Confirm your email"):
        accept_invitation(user=invitee, token=token)
    invitee.is_email_verified = True
    invitee.save()

    membership = accept_invitation(user=invitee, token=token)

    assert membership.organization_id == result.organization.id
    with pytest.raises(ValidationError):
        accept_invitation(user=invitee, token=token)
