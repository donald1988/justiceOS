"""Adversarial security tests for the Phase 6 court-preparation foundation.

Mirrors the per-app adversarial pattern used by matters/documents/ai: court events,
preparation items, and deadlines are matter-scoped resources, so they must respect
the exact same organization/matter/ethical-wall authorization as everything else.
"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.services import create_client
from apps.court_prep.models import Deadline, DeadlineReminder
from apps.court_prep.services import (
    approve_deadline,
    create_court_event,
    create_deadline,
    due_reminders,
)
from apps.matters.models import MatterAssignment
from apps.matters.services import create_ethical_wall, create_matter
from apps.organizations.models import OrganizationMembership, Role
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
def test_owner_can_create_court_event_add_item_and_toggle_readiness() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)

    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    create_response = api_client.post(
        reverse("court-event-list-create", args=[matter.id]),
        {
            "event_type": "HEARING",
            "scheduled_at": (timezone.now() + timedelta(days=10)).isoformat(),
        },
        format="json",
    )
    assert create_response.status_code == 201
    assert create_response.data["readiness_percentage"] == 0
    event_id = create_response.data["id"]

    item_response = api_client.post(
        reverse("court-prep-item-list-create", args=[event_id]),
        {"item_type": "TASK", "description": "File witness list"},
        format="json",
    )
    assert item_response.status_code == 201
    item_id = item_response.data["id"]

    toggle_response = api_client.post(
        reverse("court-prep-item-toggle", args=[item_id]), {"is_complete": True}, format="json"
    )
    assert toggle_response.status_code == 200

    detail_response = api_client.get(reverse("court-event-detail", args=[event_id]))
    assert detail_response.data["readiness_percentage"] == 100


@pytest.mark.django_db
def test_member_without_permission_cannot_create_court_event() -> None:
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

    api_client = _authenticated_client(staff_user)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("court-event-list-create", args=[matter.id]),
        {"scheduled_at": timezone.now().isoformat()},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_firm_a_cannot_access_firm_b_court_event() -> None:
    owner_a = get_user_model().objects.create_user("owner-a@example.com", "Strong-password-2026")
    owner_b = get_user_model().objects.create_user("owner-b@example.com", "Strong-password-2026")
    firm_a = create_organization(owner=owner_a, name="Firm A", timezone="America/New_York")
    firm_b = create_organization(owner=owner_b, name="Firm B", timezone="America/New_York")
    matter_b = _matter(firm_b.organization, owner_b, firm_b.membership)
    event_b = create_court_event(
        organization=firm_b.organization,
        matter=matter_b,
        created_by=owner_b,
        scheduled_at=timezone.now() + timedelta(days=5),
    )

    api_client = _authenticated_client(owner_a)
    _activate(api_client, firm_a.organization.id)

    response = api_client.get(reverse("court-event-detail", args=[event_b.id]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_ethical_walled_member_cannot_view_court_event() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    staff_user = get_user_model().objects.create_user("staff@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    event = create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=5),
    )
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

    api_client = _authenticated_client(staff_user)
    _activate(api_client, result.organization.id)

    response = api_client.get(reverse("court-event-detail", args=[event.id]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_manual_deadline_is_confirmed_immediately_and_schedules_reminders() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)

    deadline = create_deadline(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        title="Answer due",
        due_at=timezone.now() + timedelta(days=40),
        source=Deadline.Source.MANUAL,
    )

    assert deadline.is_confirmed is True
    assert DeadlineReminder.objects.filter(deadline=deadline).exists()


@pytest.mark.django_db
def test_ai_suggested_deadline_confirmed_only_after_explicit_approval() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)

    deadline = create_deadline(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        title="AI-suggested filing deadline",
        due_at=timezone.now() + timedelta(days=40),
        source=Deadline.Source.AI_SUGGESTED,
    )
    assert deadline.is_confirmed is False

    approved = approve_deadline(
        deadline=deadline, approved_by=owner, notes="Confirmed with court clerk."
    )

    assert approved.is_confirmed is True
    assert approved.approval.approved_by_id == owner.id
    assert DeadlineReminder.objects.filter(deadline=deadline).exists()

    with pytest.raises(ValidationError):
        approve_deadline(deadline=approved, approved_by=owner)


@pytest.mark.django_db
def test_due_reminders_only_returns_unsent_past_due_reminders() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    # A near-term due date so create_deadline's own auto-scheduling only claims the
    # DAYS_1/HOURS_2 offsets, leaving DAYS_30/DAYS_14/DAYS_7 free for this test to use.
    deadline = create_deadline(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        title="Deadline",
        due_at=timezone.now() + timedelta(days=2),
        source=Deadline.Source.MANUAL,
    )

    past_due = DeadlineReminder.objects.create(
        deadline=deadline,
        offset=DeadlineReminder.Offset.DAYS_30,
        scheduled_for=timezone.now() - timedelta(hours=1),
    )
    DeadlineReminder.objects.create(
        deadline=deadline,
        offset=DeadlineReminder.Offset.DAYS_14,
        scheduled_for=timezone.now() + timedelta(days=1),
    )
    already_sent = DeadlineReminder.objects.create(
        deadline=deadline,
        offset=DeadlineReminder.Offset.DAYS_7,
        scheduled_for=timezone.now() - timedelta(hours=1),
        sent_at=timezone.now(),
    )

    results = due_reminders()

    result_ids = {reminder.id for reminder in results}
    assert past_due.id in result_ids
    assert already_sent.id not in result_ids
    assert result_ids == {past_due.id}
