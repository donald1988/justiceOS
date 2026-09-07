"""Celery tasks: dispatching due deadline reminders and archiving past-due court events."""

from celery import shared_task
from django.utils import timezone

from apps.accounts.tasks import send_email_task

from .services import archive_past_due_court_events, due_reminders


@shared_task
def dispatch_due_reminders() -> int:
    sent = 0
    for reminder in due_reminders():
        deadline = reminder.deadline
        recipient = deadline.matter.lead_lawyer.user.email
        send_email_task.delay(
            recipient=recipient,
            subject=f"Deadline reminder: {deadline.title}",
            body=(
                f"'{deadline.title}' for matter {deadline.matter.matter_number} "
                f"is due at {deadline.due_at.isoformat()}."
            ),
        )
        reminder.sent_at = timezone.now()
        reminder.save(update_fields=["sent_at"])
        sent += 1
    return sent


@shared_task
def archive_stale_court_events() -> int:
    return archive_past_due_court_events()
