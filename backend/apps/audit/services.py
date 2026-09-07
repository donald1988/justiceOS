from typing import Any
from uuid import UUID

from .models import AuditEvent


def record_audit_event(
    *,
    action: str,
    resource_type: str,
    organization_id: UUID | None = None,
    actor_id: UUID | None = None,
    resource_id: UUID | None = None,
    request_id: UUID | None = None,
    correlation_id: UUID | None = None,
    success: bool = True,
    failure_reason: str = "",
    sensitivity: str = "INTERNAL",
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    return AuditEvent.objects.create(
        organization_id=organization_id,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id,
        correlation_id=correlation_id,
        success=success,
        failure_reason=failure_reason,
        sensitivity=sensitivity,
        metadata=metadata or {},
    )
