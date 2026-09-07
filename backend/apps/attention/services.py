"""Next Best Action Engine: a read-only aggregation over existing matter-scoped data.

Not a new source of truth — every recommendation is recomputed live from CourtEvent/
CourtPreparation/Deadline/AIOutput rows the caller is already authorized to see (via
`apps.matters.selectors.visible_matters`, which batches `bulk_matter_access` the same way
every other matter/document list view does). No recommendation is ever generated for a
matter the caller cannot access.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone

from apps.ai.models import AIOutput
from apps.court_prep.models import CourtEvent, CourtPreparation, Deadline
from apps.matters.selectors import visible_matters
from apps.organizations.models import OrganizationMembership

UPCOMING_WINDOW = timedelta(days=14)

_PRIORITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "NORMAL": 2}


@dataclass(frozen=True)
class NextBestAction:
    priority: str  # CRITICAL | HIGH | NORMAL
    title: str
    matter_id: uuid.UUID
    matter_title: str
    reason: str
    source: str
    recommended_action: str
    requires_review: bool


def _court_readiness_actions(*, matter_ids, matter_by_id, now) -> list[NextBestAction]:
    actions = []
    events = (
        CourtEvent.objects.filter(
            matter_id__in=matter_ids,
            status=CourtEvent.Status.SCHEDULED,
            scheduled_at__gte=now,
            scheduled_at__lte=now + UPCOMING_WINDOW,
        )
        .select_related("matter")
        .prefetch_related("preparation__items")
    )
    for event in events:
        try:
            readiness = event.preparation.readiness_percentage
        except CourtPreparation.DoesNotExist:
            readiness = 0
        if readiness >= 100:
            continue
        matter = matter_by_id.get(event.matter_id)
        if matter is None:
            continue
        days_until = (event.scheduled_at - now).days
        priority = "CRITICAL" if days_until <= 1 else "HIGH" if days_until <= 7 else "NORMAL"
        actions.append(
            NextBestAction(
                priority=priority,
                title="Court preparation incomplete",
                matter_id=matter.id,
                matter_title=matter.title,
                reason=(
                    f"{event.get_event_type_display()} scheduled "
                    f"{event.scheduled_at.strftime('%b %d')}; readiness is {readiness}%."
                ),
                source=f"court_event:{event.id}",
                recommended_action="Review the court preparation checklist",
                requires_review=True,
            )
        )
    return actions


def _unconfirmed_deadline_actions(*, matter_ids, matter_by_id) -> list[NextBestAction]:
    actions = []
    deadlines = Deadline.objects.filter(
        matter_id__in=matter_ids, source=Deadline.Source.AI_SUGGESTED, is_confirmed=False
    ).select_related("matter")
    for deadline in deadlines:
        matter = matter_by_id.get(deadline.matter_id)
        if matter is None:
            continue
        actions.append(
            NextBestAction(
                priority="HIGH",
                title="Confirm AI-suggested deadline",
                matter_id=matter.id,
                matter_title=matter.title,
                reason=(
                    f"AI suggested '{deadline.title}' due "
                    f"{deadline.due_at.strftime('%b %d')}; not yet confirmed."
                ),
                source=f"deadline:{deadline.id}",
                recommended_action="Confirm or reject the suggested deadline",
                requires_review=True,
            )
        )
    return actions


def _upcoming_deadline_actions(*, matter_ids, matter_by_id, now) -> list[NextBestAction]:
    actions = []
    deadlines = Deadline.objects.filter(
        matter_id__in=matter_ids,
        is_confirmed=True,
        due_at__gte=now,
        due_at__lte=now + UPCOMING_WINDOW,
    ).select_related("matter")
    for deadline in deadlines:
        matter = matter_by_id.get(deadline.matter_id)
        if matter is None:
            continue
        days_until = (deadline.due_at - now).days
        priority = "CRITICAL" if days_until <= 1 else "HIGH" if days_until <= 3 else "NORMAL"
        actions.append(
            NextBestAction(
                priority=priority,
                title="Deadline approaching",
                matter_id=matter.id,
                matter_title=matter.title,
                reason=f"'{deadline.title}' is due {deadline.due_at.strftime('%b %d')}.",
                source=f"deadline:{deadline.id}",
                recommended_action="Prepare for this deadline",
                requires_review=False,
            )
        )
    return actions


def _pending_ai_output_actions(*, matter_ids, matter_by_id) -> list[NextBestAction]:
    actions = []
    outputs = AIOutput.objects.filter(
        matter_id__in=matter_ids,
        status__in=[AIOutput.Status.GENERATED, AIOutput.Status.NEEDS_REVIEW],
    )
    for output in outputs:
        matter = matter_by_id.get(output.matter_id)
        if matter is None:
            continue
        actions.append(
            NextBestAction(
                priority="NORMAL",
                title="Review AI-generated answer",
                matter_id=matter.id,
                matter_title=matter.title,
                reason="An AI answer is awaiting attorney approval before it is authoritative.",
                source=f"ai_output:{output.id}",
                recommended_action="Approve or reject the AI output",
                requires_review=True,
            )
        )
    return actions


def next_best_actions(*, membership: OrganizationMembership) -> list[NextBestAction]:
    matters = list(
        visible_matters(organization_id=membership.organization_id, membership=membership)
    )
    matter_ids = [matter.id for matter in matters]
    matter_by_id = {matter.id: matter for matter in matters}
    now = timezone.now()

    actions = [
        *_court_readiness_actions(matter_ids=matter_ids, matter_by_id=matter_by_id, now=now),
        *_unconfirmed_deadline_actions(matter_ids=matter_ids, matter_by_id=matter_by_id),
        *_pending_ai_output_actions(matter_ids=matter_ids, matter_by_id=matter_by_id),
        *_upcoming_deadline_actions(matter_ids=matter_ids, matter_by_id=matter_by_id, now=now),
    ]
    actions.sort(key=lambda action: (_PRIORITY_ORDER[action.priority], action.matter_title))
    return actions
