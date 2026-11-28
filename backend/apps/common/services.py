import logging
from typing import Any
from uuid import UUID

from .models import OutboxEvent

logger = logging.getLogger(__name__)


def dispatch_task(task, *args, **kwargs) -> None:
    """Fires a Celery task without letting a broker outage fail the caller.

    Every task in this codebase is enqueued fire-and-forget — nothing ever reads an
    AsyncResult back — so losing the broker connection should degrade that background
    work (an email, a document's AI text extraction, ...), not turn an otherwise-
    successful, already-committed request into a 500.
    """
    try:
        task.delay(*args, **kwargs)
    except Exception:
        logger.exception("Failed to enqueue task %s", getattr(task, "name", task))


def dispatch_email(*, recipient: str, subject: str, body: str) -> None:
    from apps.accounts.tasks import send_email_task

    dispatch_task(send_email_task, recipient=recipient, subject=subject, body=body)


def record_outbox_event(
    *,
    event_type: str,
    resource_type: str,
    resource_id: UUID,
    organization_id: UUID | None = None,
    actor_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
    classification: str = "INTERNAL",
) -> OutboxEvent:
    return OutboxEvent.objects.create(
        organization_id=organization_id,
        event_type=event_type,
        actor_id=actor_id,
        resource_type=resource_type,
        resource_id=resource_id,
        payload=payload or {},
        classification=classification,
    )
