"""Outbox event publisher abstraction.

No external broker (Kafka/Event Hubs) is wired yet per docs/event-architecture.md's
"Release 1 dispatches from Django to Celery" scope — the default adapter simply logs that an
event was dispatched, giving the dispatcher task (see tasks.py) something real to call today
and a clean seam to swap in a real broker publisher later, without touching the task itself.
"""

import logging
from typing import Protocol

from .models import OutboxEvent

logger = logging.getLogger(__name__)


class EventPublisher(Protocol):
    def publish(self, event: OutboxEvent) -> None: ...


class LoggingEventPublisher:
    """Deterministic, no-network adapter: publishing means logging the event was dispatched."""

    def publish(self, event: OutboxEvent) -> None:
        logger.info(
            "outbox_event_dispatched",
            extra={
                "event_id": str(event.id),
                "event_type": event.event_type,
                "organization_id": str(event.organization_id) if event.organization_id else None,
            },
        )


def get_event_publisher() -> EventPublisher:
    return LoggingEventPublisher()
