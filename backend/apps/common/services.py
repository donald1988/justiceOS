from typing import Any
from uuid import UUID

from .models import OutboxEvent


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
