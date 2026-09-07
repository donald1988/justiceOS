from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.services import create_client
from apps.matters.models import (
    EmergencyAccessRequest,
    MatterAssignment,
    MatterPermission,
)
from apps.matters.policies import has_matter_access
from apps.matters.services import (
    assign_member,
    create_ethical_wall,
    create_matter,
    decide_emergency_access,
    grant_temporary_access,
    request_emergency_access,
    set_matter_permission,
)
from apps.organizations.models import OrganizationMembership, Role
from apps.organizations.services import create_organization


def _authenticated_client(user) -> APIClient:
    """force_login alone leaves no UserSession row, so revocation middleware would anonymize it."""
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


def _add_member(organization, user, key="staff"):
    role = Role.objects.create(organization=organization, key=key, name=key.title())
    return OrganizationMembership.objects.create(organization=organization, user=user, role=role)


@pytest.mark.django_db
def test_matter_owner_gets_automatic_assignment_and_access() -> None:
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
        title="Case One",
    )

    assert MatterAssignment.objects.filter(
        matter=matter,
        membership=result.membership,
        assignment_role=MatterAssignment.AssignmentRole.OWNER,
    ).exists()
    assert has_matter_access(membership=result.membership, matter=matter)


@pytest.mark.django_db
def test_firm_a_cannot_access_firm_b_matter_by_guessed_uuid() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")
    client_b = create_client(
        organization=firm_b.organization, created_by=owner_b, display_name="Client B"
    )
    matter_b = create_matter(
        organization=firm_b.organization,
        created_by=owner_b,
        client=client_b,
        lead_lawyer=firm_b.membership,
        title="Firm B Matter",
    )

    api_client = _authenticated_client(owner_a)
    api_client.put(
        reverse("organization-active"),
        {"organization_id": str(firm_a.organization.id)},
        format="json",
    )

    response = api_client.get(reverse("matter-detail", args=[matter_b.id]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_assigned_member_without_matter_access_is_denied() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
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
    staff_membership = _add_member(result.organization, staff_user)

    assert not has_matter_access(membership=staff_membership, matter=matter)


@pytest.mark.django_db
def test_ethical_wall_overrides_assignment_and_temporary_grant() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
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
    staff_membership = _add_member(result.organization, staff_user)
    assign_member(
        matter=matter,
        membership=staff_membership,
        assignment_role=MatterAssignment.AssignmentRole.ASSIGNED_LAWYER,
        assigned_by=owner,
    )
    grant_temporary_access(
        matter=matter,
        membership=staff_membership,
        granted_by=owner,
        reason="Coverage",
        expires_at=timezone.now() + timedelta(days=1),
    )
    assert has_matter_access(membership=staff_membership, matter=matter)

    create_ethical_wall(
        matter=matter,
        reason="Conflict of interest",
        created_by=owner,
        membership_ids=[staff_membership.id],
    )

    assert not has_matter_access(membership=staff_membership, matter=matter)


@pytest.mark.django_db
def test_explicit_matter_deny_overrides_org_role_permission() -> None:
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
        title="Case One",
    )
    assert has_matter_access(membership=result.membership, matter=matter)

    set_matter_permission(
        matter=matter,
        membership=result.membership,
        effect=MatterPermission.Effect.DENY,
        changed_by=owner,
    )

    assert not has_matter_access(membership=result.membership, matter=matter)


@pytest.mark.django_db
def test_expired_deny_falls_back_to_assignment() -> None:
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
        title="Case One",
    )

    set_matter_permission(
        matter=matter,
        membership=result.membership,
        effect=MatterPermission.Effect.DENY,
        changed_by=owner,
        expires_at=timezone.now() - timedelta(seconds=1),
    )

    assert has_matter_access(membership=result.membership, matter=matter)


@pytest.mark.django_db
def test_emergency_access_approval_still_respects_ethical_wall() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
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
    staff_membership = _add_member(result.organization, staff_user)
    create_ethical_wall(
        matter=matter,
        reason="Conflict of interest",
        created_by=owner,
        membership_ids=[staff_membership.id],
    )

    access_request = request_emergency_access(
        matter=matter, requested_by=staff_membership, reason="Client emergency"
    )
    decide_emergency_access(
        request=access_request, approve=True, decided_by=owner, grant_duration=timedelta(hours=24)
    )

    access_request.refresh_from_db()
    assert access_request.status == EmergencyAccessRequest.Status.APPROVED
    assert not has_matter_access(membership=staff_membership, matter=matter)


@pytest.mark.django_db
def test_emergency_access_approval_grants_access_when_no_wall_exists() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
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
    staff_membership = _add_member(result.organization, staff_user)
    assert not has_matter_access(membership=staff_membership, matter=matter)

    access_request = request_emergency_access(
        matter=matter, requested_by=staff_membership, reason="Client emergency"
    )
    decide_emergency_access(
        request=access_request, approve=True, decided_by=owner, grant_duration=timedelta(hours=24)
    )

    assert has_matter_access(membership=staff_membership, matter=matter)
