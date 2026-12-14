"""One lawyer's own report: their caseload, work done, clients seen, billing on their matters
and every action they took — the record a lawyer keeps for their own audit and time review."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.ai.models import AIExecution
from apps.audit.models import AuditEvent
from apps.billing.models import Invoice, Payment
from apps.contracts.models import Contract
from apps.court_prep.models import Deadline
from apps.documents.models import Document
from apps.matters.models import Matter
from apps.organizations.models import OrganizationMembership
from apps.professionals.models import LegalProfessional
from apps.scheduling.models import ConsultationBooking, Task

from . import money
from .firm import OPEN_MATTER, OPEN_TASK, booking_kpis, task_kpis
from .metrics import Window, audit_areas, by_value, compare, in_window, merge_series, series


def my_matters(membership: OrganizationMembership):
    return (
        Matter.objects.filter(organization_id=membership.organization_id)
        .filter(
            Q(lead_lawyer=membership)
            | Q(assignments__membership=membership, assignments__is_active=True)
        )
        .distinct()
    )


def my_events(membership: OrganizationMembership):
    """My actions in this workspace, plus my own account events (sign-ins, password, 2FA)."""
    return AuditEvent.objects.filter(actor_id=membership.user_id).filter(
        Q(organization_id=membership.organization_id) | Q(organization=None)
    )


def personal_report(membership: OrganizationMembership, win: Window) -> dict:
    now = timezone.now()
    user = membership.user
    org_id = membership.organization_id
    # Ids first: counting on the OR-joined queryset would count a matter once per assignment.
    matter_ids = list(my_matters(membership).values_list("id", flat=True))
    matters = Matter.objects.filter(id__in=matter_ids)
    events = my_events(membership)
    tasks = Task.objects.filter(organization_id=org_id, assignee=membership)
    documents = Document.objects.filter(organization_id=org_id, uploaded_by=user)
    contracts = Contract.objects.filter(organization_id=org_id, created_by=user)
    led = Matter.objects.filter(organization_id=org_id, lead_lawyer=membership)
    invoices = Invoice.objects.filter(organization_id=org_id, matter__in=led)
    payments = Payment.objects.filter(organization_id=org_id, invoice__matter__in=led)
    money_rows = money.summary(invoices, payments, win)
    currency = money_rows[0]["currency"] if money_rows else None
    professional = LegalProfessional.objects.filter(user=user, organization_id=org_id).first()
    bookings = ConsultationBooking.objects.filter(organization_id=org_id, host=membership)

    kpis = {
        "matters_open": {"value": matters.filter(status__in=OPEN_MATTER).count()},
        "matters_new": compare(led, "created_at", win),
        **task_kpis(tasks, win),
        **booking_kpis(bookings, win),
        "bookings_upcoming": {
            "value": bookings.filter(
                status=ConsultationBooking.Status.CONFIRMED,
                start_at__gte=now,
                start_at__lt=now + timedelta(days=7),
            ).count()
        },
        "deadlines_soon": {
            "value": Deadline.objects.filter(
                matter_id__in=matter_ids, due_at__gte=now, due_at__lt=now + timedelta(days=14)
            ).count()
        },
        "documents_new": compare(documents, "created_at", win),
        "contracts_sent": compare(contracts, "sent_at", win),
        "contracts_signed": compare(contracts, "completed_at", win),
        "ai_runs": compare(
            AIExecution.objects.filter(organization_id=org_id, user=user), "started_at", win
        ),
        "activity": compare(events, "timestamp", win),
    }

    open_matters = (
        matters.filter(status__in=OPEN_MATTER)
        .select_related("client", "lead_lawyer__user")
        .order_by("updated_at")
    )
    return {
        "period": win.as_dict(),
        "person": {
            "name": f"{user.first_name} {user.last_name}".strip() or user.email,
            "email": user.email,
            "role": membership.role.name,
            "organization": membership.organization.name,
            "verification_status": professional.verification_status if professional else None,
        },
        "currency": currency,
        "kpis": kpis,
        "money": money_rows,
        "charts": {
            "activity": merge_series(
                actions=series(events, "timestamp", win),
                tasks_done=series(tasks.filter(status=Task.Status.DONE), "completed_at", win),
                documents=series(documents, "created_at", win),
            ),
            "revenue": money.revenue_series(invoices, payments, win, currency),
            "activity_by_area": audit_areas(in_window(events, "timestamp", win)),
            "matters_by_status": by_value(matters, "status"),
        },
        "matters": [
            {
                "id": str(matter.id),
                "number": matter.matter_number,
                "title": matter.title,
                "client": matter.client.display_name,
                "status": matter.status,
                "priority": matter.priority,
                "is_lead": matter.lead_lawyer_id == membership.id,
                "updated_at": matter.updated_at,
            }
            for matter in open_matters[:200]
        ],
        "tasks": [
            {
                "id": str(task.id),
                "title": task.title,
                "priority": task.priority,
                "status": task.status,
                "due_at": task.due_at,
                "overdue": bool(task.due_at and task.due_at < now),
                "matter": task.matter.matter_number if task.matter else "",
            }
            for task in tasks.filter(status__in=OPEN_TASK)
            .select_related("matter")
            .order_by("due_at")[:100]
        ],
        "deadlines": [
            {
                "id": str(deadline.id),
                "title": deadline.title,
                "due_at": deadline.due_at,
                "matter": deadline.matter.matter_number,
            }
            for deadline in Deadline.objects.filter(matter_id__in=matter_ids, due_at__gte=now)
            .select_related("matter")
            .order_by("due_at")[:50]
        ],
    }
