"""Adversarial security tests for the billing/subscription foundation.

Mirrors the per-app adversarial pattern used elsewhere: plan changes are gated by an explicit
`organization.billing_manage` permission, and one organization can never see or affect another
organization's subscription.
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.billing.models import OrganizationSubscription
from apps.billing.services import current_subscription
from apps.organizations.models import OrganizationMembership, Role
from apps.organizations.services import create_organization, invite_member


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
def test_organization_gets_a_default_free_subscription_on_creation() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")

    subscription = current_subscription(organization=result.organization)

    assert subscription.plan.code == "FREE"
    assert subscription.status == OrganizationSubscription.Status.ACTIVE


@pytest.mark.django_db
def test_plans_endpoint_is_public_and_lists_the_seeded_catalog() -> None:
    api_client = APIClient()

    response = api_client.get(reverse("billing-plan-list"))

    assert response.status_code == 200
    codes = {plan["code"] for plan in response.data}
    assert {"FREE", "SOLO", "TEAM", "ENTERPRISE"} <= codes


@pytest.mark.django_db
def test_owner_can_view_and_upgrade_subscription() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    get_response = api_client.get(reverse("billing-subscription"))
    assert get_response.status_code == 200
    assert get_response.data["plan"]["code"] == "FREE"
    assert get_response.data["seats_used"] == 1

    upgrade_response = api_client.post(
        reverse("billing-subscription"), {"plan_code": "TEAM"}, format="json"
    )
    assert upgrade_response.status_code == 200
    assert upgrade_response.data["plan"]["code"] == "TEAM"
    assert upgrade_response.data["status"] == "ACTIVE"


@pytest.mark.django_db
def test_member_without_billing_permission_is_denied() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    role = Role.objects.create(organization=result.organization, key="staff", name="Staff")
    OrganizationMembership.objects.create(
        organization=result.organization, user=staff_user, role=role
    )
    api_client = _authenticated_client(staff_user)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("billing-subscription"), {"plan_code": "TEAM"}, format="json"
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_owner_cannot_view_another_organizations_subscription() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")
    subscribe_organization_to_team(firm_b.organization, owner_b)

    api_client = _authenticated_client(owner_a)
    _activate(api_client, firm_a.organization.id)

    response = api_client.get(reverse("billing-subscription"))

    assert response.status_code == 200
    assert response.data["plan"]["code"] == "FREE"


def subscribe_organization_to_team(organization, actor) -> None:
    from apps.billing.services import subscribe_organization

    subscribe_organization(organization=organization, plan_code="TEAM", actor=actor)


@pytest.mark.django_db
def test_seat_limit_blocks_invitations_past_the_free_plan_limit() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    # FREE plan allows 2 seats; the owner already occupies one.
    invite_member(
        organization=result.organization,
        invited_by=owner,
        email="second@example.com",
        role=result.membership.role,
    )

    with pytest.raises(Exception, match="Seat limit reached"):
        invite_member(
            organization=result.organization,
            invited_by=owner,
            email="third@example.com",
            role=result.membership.role,
        )


@pytest.mark.django_db
def test_owner_can_cancel_subscription_and_reverts_to_free() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    subscribe_organization_to_team(result.organization, owner)
    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    response = api_client.post(reverse("billing-subscription-cancel"))

    assert response.status_code == 200
    assert response.data["plan"]["code"] == "FREE"
    assert response.data["status"] == "CANCELED"
