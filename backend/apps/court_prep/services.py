"""Court preparation & deadline services.

Deadline reminders are computed here as rows a Celery Beat task would later dispatch
(no real notification delivery in this foundation — same "seam" pattern as
apps.accounts.delivery). An `AI_SUGGESTED` deadline is never silently promoted to a
confirmed obligation: it starts `is_confirmed=False` and schedules no reminders until
an explicit `DeadlineApproval` is recorded, per docs/court-preparation.md.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event

from .models import (
    CourtEvent,
    CourtPreparation,
    CourtPreparationItem,
    Deadline,
    DeadlineApproval,
    DeadlineReminder,
)

REMINDER_OFFSETS: dict[str, timedelta] = {
    DeadlineReminder.Offset.DAYS_30: timedelta(days=30),
    DeadlineReminder.Offset.DAYS_14: timedelta(days=14),
    DeadlineReminder.Offset.DAYS_7: timedelta(days=7),
    DeadlineReminder.Offset.DAYS_3: timedelta(days=3),
    DeadlineReminder.Offset.DAYS_1: timedelta(days=1),
    DeadlineReminder.Offset.HOURS_2: timedelta(hours=2),
}


@transaction.atomic
def create_court_event(
    *,
    organization,
    matter,
    created_by,
    event_type: str = CourtEvent.EventType.HEARING,
    scheduled_at,
    location: str = "",
    notes: str = "",
) -> CourtEvent:
    if matter.organization_id != organization.id:
        raise ValidationError("Matter does not belong to this organization.")
    if scheduled_at < timezone.now():
        raise ValidationError("Scheduled date cannot be in the past.")
    event = CourtEvent.objects.create(
        organization=organization,
        matter=matter,
        event_type=event_type,
        scheduled_at=scheduled_at,
        location=location,
        notes=notes,
        created_by=created_by,
    )
    CourtPreparation.objects.create(court_event=event)
    record_audit_event(
        action="court_event.created",
        resource_type="court_event",
        resource_id=event.id,
        organization_id=organization.id,
        actor_id=created_by.id,
    )
    return event


def add_preparation_item(
    *, preparation: CourtPreparation, item_type: str, description: str, document=None
) -> CourtPreparationItem:
    return CourtPreparationItem.objects.create(
        preparation=preparation, item_type=item_type, description=description, document=document
    )


def set_preparation_item_complete(
    *, item: CourtPreparationItem, is_complete: bool
) -> CourtPreparationItem:
    item.is_complete = is_complete
    item.save(update_fields=["is_complete", "updated_at"])
    return item


def _schedule_reminders(deadline: Deadline) -> None:
    now = timezone.now()
    for offset, delta in REMINDER_OFFSETS.items():
        scheduled_for = deadline.due_at - delta
        if scheduled_for <= now:
            continue
        DeadlineReminder.objects.get_or_create(
            deadline=deadline, offset=offset, defaults={"scheduled_for": scheduled_for}
        )


@transaction.atomic
def create_deadline(
    *,
    organization,
    matter,
    created_by,
    title: str,
    due_at,
    source: str = Deadline.Source.MANUAL,
    court_event: CourtEvent | None = None,
) -> Deadline:
    if matter.organization_id != organization.id:
        raise ValidationError("Matter does not belong to this organization.")
    if due_at < timezone.now():
        raise ValidationError("Due date cannot be in the past.")
    is_confirmed = source != Deadline.Source.AI_SUGGESTED
    deadline = Deadline.objects.create(
        organization=organization,
        matter=matter,
        court_event=court_event,
        title=title,
        due_at=due_at,
        source=source,
        is_confirmed=is_confirmed,
        created_by=created_by,
    )
    if is_confirmed:
        _schedule_reminders(deadline)
    record_audit_event(
        action="deadline.created",
        resource_type="deadline",
        resource_id=deadline.id,
        organization_id=organization.id,
        actor_id=created_by.id,
        metadata={"source": source, "is_confirmed": is_confirmed},
    )
    return deadline


@transaction.atomic
def approve_deadline(*, deadline: Deadline, approved_by, notes: str = "") -> Deadline:
    if deadline.source != Deadline.Source.AI_SUGGESTED:
        raise ValidationError("Only an AI-suggested deadline requires explicit approval.")
    if deadline.is_confirmed:
        raise ValidationError("Deadline is already confirmed.")
    DeadlineApproval.objects.create(deadline=deadline, approved_by=approved_by, notes=notes)
    deadline.is_confirmed = True
    deadline.save(update_fields=["is_confirmed", "updated_at"])
    _schedule_reminders(deadline)
    record_audit_event(
        action="deadline.approved",
        resource_type="deadline",
        resource_id=deadline.id,
        organization_id=deadline.organization_id,
        actor_id=approved_by.id,
    )
    return deadline


def due_reminders(*, as_of=None) -> list[DeadlineReminder]:
    """Unsent, past-due reminders; apps.court_prep.tasks.dispatch_due_reminders dispatches them."""
    as_of = as_of or timezone.now()
    return list(
        DeadlineReminder.objects.filter(
            scheduled_for__lte=as_of, sent_at__isnull=True
        ).select_related("deadline__matter__lead_lawyer__user")
    )


def archive_past_due_court_events(*, as_of=None, organization_id=None) -> int:
    """Marks SCHEDULED events whose time has passed as ARCHIVED; never touches resolved events
    (COMPLETED/CANCELLED/POSTPONED stay whatever staff already set them to).

    Called both from the Celery Beat task (system-wide) and synchronously, scoped to the
    caller's organization, whenever a court event list/detail is read — so the UI is never
    stuck showing a stale SCHEDULED event just because no Celery worker/beat is running.
    """
    as_of = as_of or timezone.now()
    queryset = CourtEvent.objects.filter(status=CourtEvent.Status.SCHEDULED, scheduled_at__lt=as_of)
    if organization_id is not None:
        queryset = queryset.filter(organization_id=organization_id)
    return queryset.update(status=CourtEvent.Status.ARCHIVED)
