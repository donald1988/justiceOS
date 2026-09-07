"""Celery tasks that turn the transactional outbox from write-only into actually dispatched."""

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from .events import get_event_publisher
from .models import OutboxEvent

MAX_RETRY_COUNT = 5


def _dispatch_one(event: OutboxEvent) -> bool:
    try:
        get_event_publisher().publish(event)
    except Exception as exc:  # noqa: BLE001 - any publish failure is retried, never raised
        event.retry_count += 1
        event.last_error = str(exc)[:2000]
        if event.retry_count >= MAX_RETRY_COUNT:
            event.status = OutboxEvent.Status.FAILED
        event.save(update_fields=["retry_count", "last_error", "status"])
        return False
    event.status = OutboxEvent.Status.PUBLISHED
    event.published_at = timezone.now()
    event.save(update_fields=["status", "published_at"])
    return True


@shared_task
def dispatch_pending_outbox_events(batch_size: int = 100) -> int:
    """Claims and publishes a batch of PENDING events; safe to run from multiple workers."""
    event_ids = list(
        OutboxEvent.objects.filter(status=OutboxEvent.Status.PENDING)
        .order_by("occurred_at")
        .values_list("id", flat=True)[:batch_size]
    )
    dispatched = 0
    for event_id in event_ids:
        with transaction.atomic():
            event = (
                OutboxEvent.objects.select_for_update(skip_locked=True)
                .filter(id=event_id, status=OutboxEvent.Status.PENDING)
                .first()
            )
            if event is None:
                continue  # already claimed/published by another worker
            if _dispatch_one(event):
                dispatched += 1
    return dispatched
