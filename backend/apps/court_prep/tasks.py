"""Celery tasks: dispatching due deadline reminders and archiving past-due court events."""

from celery import shared_task
from django.utils import timezone

from apps.common.emails import format_when, language_for_user, send_email
from apps.notifications.models import Notification

from .services import archive_past_due_court_events, due_reminders


@shared_task
def dispatch_due_reminders() -> int:
    sent = 0
    for reminder in due_reminders():
        deadline = reminder.deadline
        lawyer = deadline.matter.lead_lawyer.user
        language = language_for_user(lawyer)
        timezone_name = getattr(getattr(lawyer, "profile", None), "timezone", "") or "UTC"
        send_email(
            key="deadline.reminder",
            user=lawyer,
            language=language,
            title=deadline.title,
            matter=deadline.matter.matter_number,
            due=format_when(deadline.due_at, timezone_name, language),
        )
        Notification.objects.create(
            recipient_id=deadline.matter.lead_lawyer.user_id,
            organization_id=deadline.matter.organization_id,
            kind=Notification.Kind.DEADLINE_REMINDER,
            params={"title": deadline.title, "due": deadline.due_at.isoformat()},
            title=f"Deadline reminder: {deadline.title}",
            body=deadline.matter.matter_number,
            link=f"/matters/{deadline.matter_id}",
            resource_type="deadline",
            resource_id=deadline.id,
        )
        reminder.sent_at = timezone.now()
        reminder.save(update_fields=["sent_at"])
        sent += 1
    return sent


@shared_task
def archive_stale_court_events() -> int:
    return archive_past_due_court_events()
