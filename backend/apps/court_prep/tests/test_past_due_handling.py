"""Tests for two Phase-9 additions: rejecting past-dated court events/deadlines, and archiving
court events whose scheduled_at has already passed."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.clients.services import create_client
from apps.court_prep.models import CourtEvent
from apps.court_prep.services import archive_past_due_court_events, create_court_event
from apps.court_prep.tasks import archive_stale_court_events
from apps.matters.services import create_matter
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
def test_api_rejects_a_court_event_scheduled_in_the_past() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("court-event-list-create", args=[matter.id]),
        {
            "event_type": "HEARING",
            "scheduled_at": (timezone.now() - timedelta(days=1)).isoformat(),
        },
        format="json",
    )

    assert response.status_code == 400
    assert "scheduled_at" in response.data


@pytest.mark.django_db
def test_api_rejects_a_deadline_due_in_the_past() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    response = api_client.post(
        reverse("deadline-list-create", args=[matter.id]),
        {"title": "Late filing", "due_at": (timezone.now() - timedelta(days=1)).isoformat()},
        format="json",
    )

    assert response.status_code == 400
    assert "due_at" in response.data


@pytest.mark.django_db
def test_archive_past_due_court_events_only_touches_scheduled_events_in_the_past() -> None:
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    future_event = create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=5),
    )
    past_event = create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=5),
    )
    # Backdate directly (create_court_event itself rejects past dates, matching the API).
    CourtEvent.objects.filter(id=past_event.id).update(
        scheduled_at=timezone.now() - timedelta(days=1)
    )
    completed_past_event = create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=5),
    )
    CourtEvent.objects.filter(id=completed_past_event.id).update(
        scheduled_at=timezone.now() - timedelta(days=1), status=CourtEvent.Status.COMPLETED
    )

    archived_count = archive_stale_court_events()

    assert archived_count == 1
    future_event.refresh_from_db()
    past_event.refresh_from_db()
    completed_past_event.refresh_from_db()
    assert future_event.status == CourtEvent.Status.SCHEDULED
    assert past_event.status == CourtEvent.Status.ARCHIVED
    assert completed_past_event.status == CourtEvent.Status.COMPLETED
    # Idempotent: running again archives nothing further.
    assert archive_past_due_court_events() == 0


@pytest.mark.django_db
def test_listing_court_events_self_heals_a_stale_event_with_no_celery_running() -> None:
    """No Celery worker/beat needs to be running for the UI to stop showing a past-due event
    as SCHEDULED — the list/detail endpoints archive it inline on read."""
    owner = get_user_model().objects.create_user("owner@example.com", "Strong-password-2026")
    result = create_organization(owner=owner, name="Firm", timezone="America/New_York")
    matter = _matter(result.organization, owner, result.membership)
    stale_event = create_court_event(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        scheduled_at=timezone.now() + timedelta(days=5),
    )
    CourtEvent.objects.filter(id=stale_event.id).update(
        scheduled_at=timezone.now() - timedelta(days=1)
    )
    api_client = _authenticated_client(owner)
    _activate(api_client, result.organization.id)

    list_response = api_client.get(reverse("court-event-list-create", args=[matter.id]))
    detail_response = api_client.get(reverse("court-event-detail", args=[stale_event.id]))

    assert list_response.data[0]["status"] == CourtEvent.Status.ARCHIVED
    assert detail_response.data["status"] == CourtEvent.Status.ARCHIVED
    stale_event.refresh_from_db()
    assert stale_event.status == CourtEvent.Status.ARCHIVED
