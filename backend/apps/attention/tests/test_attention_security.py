"""Adversarial + behavioral tests for the Next Best Action Engine (read-only aggregation).

Mirrors the per-app adversarial pattern: every recommendation must respect the same
organization/matter/ethical-wall authorization as every other matter-scoped resource, since
it is built entirely on top of `apps.matters.selectors.visible_matters`.
"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.ai.models import AIExecution, AIOutput
from apps.attention.services import next_best_actions
from apps.clients.services import create_client
from apps.court_prep.services import create_court_event, create_deadline
from apps.matters.models import MatterAssignment
from apps.matters.services import create_ethical_wall, create_matter
from apps.organizations.models import OrganizationMembership, Role
from apps.organizations.services import create_organization


def _authenticated_client(user) -> APIClient:
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


def _activate(api_client: APIClient, organization_id) -> None:
    response = api_client.put(
        reverse("organization-active"), {"organization_id": str(organization_id)}, format="json"
    )
    assert response.status_code == 200


def _matter(organization, owner, membership):
    client_record = create_client(
        organization=organization, created_by=owner, display_name="Client"
    )
    return create_matter(
        organization=organization,
        created_by=owner,
        client=client_record,
        lead_lawyer=membership,
        title="Matter",
    )


@pytest.mark.django_db
def test_incomplete_court_prep_surfaces_as_an_action() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=3),
    )

    actions = next_best_actions(membership=result.membership)

    assert any(action.title == "Court preparation incomplete" for action in actions)


@pytest.mark.django_db
def test_unconfirmed_ai_suggested_deadline_surfaces_as_an_action() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    create_deadline(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        title="Suggested filing deadline",
        due_at=timezone.now() + timedelta(days=5),
        source="AI_SUGGESTED",
    )

    actions = next_best_actions(membership=result.membership)

    assert any(action.title == "Confirm AI-suggested deadline" for action in actions)


@pytest.mark.django_db
def test_pending_ai_output_surfaces_as_an_action() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    execution = AIExecution.objects.create(
        organization=result.organization,
        user=owner,
        matter=matter,
        task_type=AIExecution.TaskType.MATTER_QA,
        status=AIExecution.Status.SUCCEEDED,
    )
    AIOutput.objects.create(
        execution=execution,
        organization=result.organization,
        matter=matter,
        content="draft answer",
        status=AIOutput.Status.NEEDS_REVIEW,
    )

    actions = next_best_actions(membership=result.membership)

    assert any(action.title == "Review AI-generated answer" for action in actions)


@pytest.mark.django_db
def test_ethical_walled_member_never_sees_actions_for_the_walled_matter() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    role = Role.objects.create(organization=result.organization, key="staff", name="Staff")
    staff_membership = OrganizationMembership.objects.create(
        organization=result.organization, user=staff_user, role=role
    )
    MatterAssignment.objects.create(
        matter=matter,
        membership=staff_membership,
        assignment_role=MatterAssignment.AssignmentRole.ASSIGNED_LAWYER,
    )
    create_ethical_wall(
        matter=matter, reason="Conflict", created_by=owner, membership_ids=[staff_membership.id]
    )
    create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=3),
    )

    actions = next_best_actions(membership=staff_membership)

    assert actions == []


@pytest.mark.django_db
def test_firm_a_never_sees_firm_bs_actions() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")
    matter_b = _matter(firm_b.organization, owner_b, firm_b.membership)
    create_court_event(
        organization=firm_b.organization,
        matter=matter_b,
        created_by=owner_b,
        scheduled_at=timezone.now() + timedelta(days=3),
    )

    actions = next_best_actions(membership=firm_a.membership)

    assert actions == []


@pytest.mark.django_db
def test_api_returns_actions_sorted_by_priority() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(hours=12),
    )
    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    response = api_client.get(reverse("attention-action-list"))

    assert response.status_code == 200
    assert response.data[0]["priority"] == "CRITICAL"


@pytest.mark.django_db
def test_api_requires_an_active_organization() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    api_client = _authenticated_client(owner)

    response = api_client.get(reverse("attention-action-list"))

    assert response.status_code == 400
