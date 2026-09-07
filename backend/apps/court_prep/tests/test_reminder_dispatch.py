"""Tests for the Celery task that actually dispatches due deadline reminders."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.utils import timezone

from apps.clients.services import create_client
from apps.court_prep.models import DeadlineReminder
from apps.court_prep.services import create_deadline
from apps.court_prep.tasks import dispatch_due_reminders
from apps.matters.services import create_matter
from apps.organizations.services import create_organization


@pytest.mark.django_db
def test_dispatch_due_reminders_emails_the_lead_lawyer_and_marks_sent() -> None:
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
        title="Matter",
    )
    deadline = create_deadline(
        organization=result.organization,
        matter=matter,
        created_by=owner,
        title="File response",
        due_at=timezone.now() + timedelta(days=2),
    )
    # DAYS_7 is far enough out that _schedule_reminders skipped it at creation time; create it
    # manually with a past `scheduled_for` so dispatch_due_reminders finds it as due.
    reminder = DeadlineReminder.objects.create(
        deadline=deadline,
        offset=DeadlineReminder.Offset.DAYS_7,
        scheduled_for=timezone.now() - timedelta(hours=1),
    )

    dispatched = dispatch_due_reminders()

    reminder.refresh_from_db()
    assert dispatched == 1
    assert reminder.sent_at is not None
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["owner@example.com"]
    assert "File response" in mail.outbox[0].subject


@pytest.mark.django_db
def test_dispatch_due_reminders_is_a_noop_when_nothing_is_due() -> None:
    dispatched = dispatch_due_reminders()

    assert dispatched == 0
    assert mail.outbox == []
