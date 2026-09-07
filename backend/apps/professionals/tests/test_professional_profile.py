import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationMembership, Role
from apps.organizations.services import create_organization
from apps.professionals.models import LegalProfessional, ProfessionalType
from apps.professionals.services import create_legal_professional, update_professional_type


def _authenticated_client(user) -> APIClient:
    """force_login alone leaves no UserSession row, so revocation middleware would anonymize it."""
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


@pytest.mark.django_db
def test_changing_professional_type_does_not_alter_role_or_permission() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Family Firm", timezone="America/New_York")
    original_type = ProfessionalType.objects.get(code="GENERAL_PRACTICE_ATTORNEY")
    new_type = ProfessionalType.objects.get(code="IMMIGRATION_ATTORNEY")
    profile = create_legal_professional(
        organization=result.organization, user=owner, professional_type=original_type
    )
    role_before = result.membership.role_id
    permission_codes_before = set(
        result.membership.role.role_permissions.values_list("permission__code", flat=True)
    )

    update_professional_type(legal_professional=profile, new_type=new_type, changed_by=owner)

    result.membership.refresh_from_db()
    profile.refresh_from_db()
    assert profile.professional_type_id == new_type.id
    assert result.membership.role_id == role_before
    permission_codes_after = set(
        result.membership.role.role_permissions.values_list("permission__code", flat=True)
    )
    assert permission_codes_after == permission_codes_before
    assert AuditEvent.objects.filter(
        organization=result.organization,
        action="professional.type_changed",
    ).exists()
    assert profile.type_history.filter(
        previous_professional_type=original_type, new_professional_type=new_type
    ).exists()


@pytest.mark.django_db
def test_user_cannot_create_second_profile_in_same_organization() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Family Firm", timezone="America/New_York")
    professional_type = ProfessionalType.objects.get(code="GENERAL_PRACTICE_ATTORNEY")
    create_legal_professional(
        organization=result.organization, user=owner, professional_type=professional_type
    )

    with pytest.raises(Exception, match="already exists"):
        create_legal_professional(
            organization=result.organization, user=owner, professional_type=professional_type
        )
    assert (
        LegalProfessional.objects.filter(organization=result.organization, user=owner).count() == 1
    )


@pytest.mark.django_db
def test_professional_type_alone_cannot_grant_client_access() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    other_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Family Firm", timezone="America/New_York")
    professional_type = ProfessionalType.objects.get(code="CRIMINAL_DEFENSE_ATTORNEY")
    create_legal_professional(
        organization=result.organization, user=other_user, professional_type=professional_type
    )
    permissionless_role = Role.objects.create(
        organization=result.organization, key="observer", name="Observer"
    )
    membership = OrganizationMembership.objects.create(
        organization=result.organization, user=other_user, role=permissionless_role
    )

    client = _authenticated_client(other_user)
    activate_response = client.put(
        reverse("organization-active"),
        {"organization_id": str(result.organization.id)},
        format="json",
    )

    response = client.get(reverse("client-list-create"))

    assert activate_response.status_code == 200
    assert response.status_code == 403
    assert membership.role_id == permissionless_role.id
