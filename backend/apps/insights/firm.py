"""The firm workspace report: what a managing partner needs to run the firm and to answer an
audit — activity, workload and results per lawyer, money, compliance gaps and a full inventory."""

from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, F, Max, Q, QuerySet, Sum
from django.utils import timezone

from apps.accounts.models import LoginAttempt
from apps.audit.models import AuditEvent
from apps.billing.models import Invoice, Payment
from apps.clients.models import Client, ClientPortalAccess
from apps.contracts.models import Contract, ContractTemplate
from apps.court_prep.models import Deadline
from apps.documents.models import Document, DocumentTemplate
from apps.matters.models import Matter
from apps.organizations.firm_admin import user_has_mfa
from apps.organizations.models import Organization, OrganizationMembership
from apps.professionals.models import LegalProfessional, ProfessionalCredential
from apps.scheduling.models import CalendarEvent, ConsultationBooking, Task

from . import money
from .metrics import (
    Window,
    audit_areas,
    by_value,
    compare,
    in_window,
    merge_series,
    person_name,
    rate,
    series,
)

OPEN_MATTER = (Matter.Status.OPEN, Matter.Status.ON_HOLD)
OPEN_TASK = (Task.Status.TODO, Task.Status.IN_PROGRESS, Task.Status.WAITING)
STALE_AFTER_DAYS = 60
LICENCE_WARNING_DAYS = 60


def _counts(queryset: QuerySet, field: str) -> dict:
    return dict(
        queryset.values_list(field).annotate(n=Count("pk")).values_list(field, "n").order_by()
    )


def firm_events(org) -> QuerySet:
    """The firm's audit trail: everything recorded in the workspace, plus its current members'
    own sign-in and security events, which are recorded on the account rather than the firm."""
    members = OrganizationMembership.objects.filter(organization=org, is_active=True).values(
        "user_id"
    )
    return AuditEvent.objects.filter(
        Q(organization=org) | Q(organization=None, actor_id__in=members, action__startswith="auth.")
    )


def task_kpis(tasks: QuerySet, win: Window) -> dict:
    now = timezone.now()
    open_tasks = tasks.filter(status__in=OPEN_TASK)
    done = in_window(tasks.filter(status=Task.Status.DONE), "completed_at", win)
    with_due = done.filter(due_at__isnull=False)
    return {
        "tasks_open": {"value": open_tasks.count()},
        "tasks_overdue": {"value": open_tasks.filter(due_at__lt=now).count()},
        "tasks_done": compare(tasks.filter(status=Task.Status.DONE), "completed_at", win),
        "on_time_rate": {
            "value": rate(with_due.filter(completed_at__lte=F("due_at")).count(), with_due.count())
        },
    }


def booking_kpis(bookings: QuerySet, win: Window) -> dict:
    held = in_window(bookings, "start_at", win).exclude(status=ConsultationBooking.Status.CANCELLED)
    return {
        "bookings": compare(
            bookings.exclude(status=ConsultationBooking.Status.CANCELLED), "start_at", win
        ),
        "no_show_rate": {
            "value": rate(
                held.filter(status=ConsultationBooking.Status.NO_SHOW).count(), held.count()
            )
        },
    }


def _people(org, members, professionals, win: Window, currency: str | None) -> list[dict]:
    now = timezone.now()
    matters = Matter.objects.filter(organization=org)
    tasks = Task.objects.filter(organization=org)
    open_tasks = tasks.filter(status__in=OPEN_TASK)
    events = firm_events(org)  # sign-ins count as activity for "last active"
    led_open = _counts(matters.filter(status__in=OPEN_MATTER), "lead_lawyer")
    led_new = _counts(in_window(matters, "created_at", win), "lead_lawyer")
    tasks_open = _counts(open_tasks, "assignee")
    tasks_overdue = _counts(open_tasks.filter(due_at__lt=now), "assignee")
    tasks_done = _counts(
        in_window(tasks.filter(status=Task.Status.DONE), "completed_at", win), "assignee"
    )
    bookings = _counts(
        in_window(ConsultationBooking.objects.filter(organization=org), "start_at", win).exclude(
            status=ConsultationBooking.Status.CANCELLED
        ),
        "host",
    )
    documents = _counts(
        in_window(Document.objects.filter(organization=org), "created_at", win), "uploaded_by"
    )
    actions = _counts(in_window(events, "timestamp", win), "actor")
    last_seen = dict(
        events.values_list("actor")
        .annotate(last=Max("timestamp"))
        .values_list("actor", "last")
        .order_by()
    )
    invoiced = {}
    if currency:
        invoiced = dict(
            in_window(
                Invoice.objects.filter(
                    organization=org, status__in=money.BILLED_STATUSES, currency_code=currency
                ),
                "issued_at",
                win,
            )
            .values_list("matter__lead_lawyer")
            .annotate(total=Sum("total_minor"))
            .values_list("matter__lead_lawyer", "total")
            .order_by()
        )
    rows = []
    for member in members:
        user = member.user
        professional = professionals.get(user.id)
        rows.append(
            {
                "membership_id": str(member.id),
                "user_id": str(user.id),
                "name": person_name(user),
                "email": user.email,
                "role": member.role.name,
                "is_lawyer": professional is not None,
                "verification_status": professional.verification_status if professional else None,
                "has_mfa": user_has_mfa(user),
                "joined_at": member.joined_at,
                "last_login": user.last_login,
                "last_activity": last_seen.get(user.id),
                "open_matters": led_open.get(member.id, 0),
                "new_matters": led_new.get(member.id, 0),
                "open_tasks": tasks_open.get(member.id, 0),
                "overdue_tasks": tasks_overdue.get(member.id, 0),
                "tasks_done": tasks_done.get(member.id, 0),
                "bookings": bookings.get(member.id, 0),
                "documents": documents.get(user.id, 0),
                "invoiced": int(invoiced.get(member.id) or 0),
                "actions": actions.get(user.id, 0),
            }
        )
    rows.sort(key=lambda row: (-row["actions"], row["name"].lower()))
    return rows


def _inventory(org) -> list[dict]:
    now = timezone.now()
    matters = Matter.objects.filter(organization=org)
    documents = Document.objects.filter(organization=org)
    invoices = Invoice.objects.filter(organization=org).exclude(status=Invoice.Status.DRAFT)
    lawyers = LegalProfessional.objects.filter(organization=org)

    def item(key, queryset, active):
        return {"key": key, "total": queryset.count(), "active": active.count()}

    templates = (
        DocumentTemplate.objects.filter(organization=org).count()
        + ContractTemplate.objects.filter(organization=org).count()
    )
    return [
        item(
            "members",
            OrganizationMembership.objects.filter(organization=org),
            OrganizationMembership.objects.filter(organization=org, is_active=True),
        ),
        item("lawyers", lawyers, lawyers.filter(verification_status="VERIFIED")),
        item(
            "clients",
            Client.objects.filter(organization=org),
            Client.objects.filter(organization=org, status=Client.Status.ACTIVE),
        ),
        item(
            "portal_users",
            ClientPortalAccess.objects.filter(organization=org),
            ClientPortalAccess.objects.filter(organization=org, is_active=True),
        ),
        item("matters", matters, matters.filter(status__in=OPEN_MATTER)),
        item("documents", documents, documents.filter(status=Document.Status.ACTIVE)),
        item(
            "contracts",
            Contract.objects.filter(organization=org),
            Contract.objects.filter(organization=org, status=Contract.Status.SENT),
        ),
        item("invoices", invoices, invoices.filter(status__in=money.OPEN_STATUSES)),
        item(
            "tasks",
            Task.objects.filter(organization=org),
            Task.objects.filter(organization=org, status__in=OPEN_TASK),
        ),
        item(
            "deadlines",
            Deadline.objects.filter(organization=org),
            Deadline.objects.filter(organization=org, due_at__gte=now),
        ),
        item(
            "calendar_events",
            CalendarEvent.objects.filter(organization=org),
            CalendarEvent.objects.filter(organization=org, start_at__gte=now),
        ),
        {"key": "templates", "total": templates, "active": templates},
    ]


def _attention(org, people, money_rows, win: Window) -> list[dict]:
    """Findings an auditor would raise, most serious first. Only non-zero ones are returned."""
    now = timezone.now()
    today = timezone.localdate()
    open_tasks = Task.objects.filter(organization=org, status__in=OPEN_TASK)
    licences = ProfessionalCredential.objects.filter(
        legal_professional__organization=org, expires_at__isnull=False
    )
    from apps.billing.subscriptions import overdue_charges

    found = [
        ("subscription_overdue", "high", overdue_charges(org.id).count()),
        ("licences_expired", "high", licences.filter(expires_at__lt=today).count()),
        (
            "lawyers_not_verified",
            "high",
            sum(1 for p in people if p["is_lawyer"] and p["verification_status"] != "VERIFIED"),
        ),
        ("members_without_mfa", "high", sum(1 for p in people if not p["has_mfa"])),
        (
            "suspicious_logins",
            "high",
            LoginAttempt.objects.filter(
                email__in=[p["email"].lower() for p in people], is_suspicious=True
            )
            .filter(created_at__gte=win.start)
            .count(),
        ),
        ("overdue_invoices", "medium", sum(row["overdue_invoices"] for row in money_rows)),
        ("overdue_tasks", "medium", open_tasks.filter(due_at__lt=now).count()),
        (
            "licences_expiring",
            "medium",
            licences.filter(
                expires_at__gte=today, expires_at__lte=today + timedelta(days=LICENCE_WARNING_DAYS)
            ).count(),
        ),
        (
            "stale_matters",
            "info",
            Matter.objects.filter(
                organization=org,
                status__in=OPEN_MATTER,
                updated_at__lt=now - timedelta(days=STALE_AFTER_DAYS),
            ).count(),
        ),
        # Work still sitting with people who have left the firm.
        ("orphaned_tasks", "medium", open_tasks.filter(assignee__is_active=False).count()),
    ]
    return [
        {"key": key, "severity": severity, "count": count}
        for key, severity, count in found
        if count
    ]


def firm_report(org: Organization, win: Window) -> dict:
    now = timezone.now()
    members = list(
        OrganizationMembership.objects.filter(organization=org, is_active=True).select_related(
            "user", "role", "user__mfa_configuration"
        )
    )
    professionals = {
        p.user_id: p
        for p in LegalProfessional.objects.filter(
            organization=org, user_id__in=[m.user_id for m in members]
        )
    }
    matters = Matter.objects.filter(organization=org)
    clients = Client.objects.filter(organization=org)
    events = AuditEvent.objects.filter(organization=org)
    contracts = Contract.objects.filter(organization=org)
    invoices = Invoice.objects.filter(organization=org)
    payments = Payment.objects.filter(organization=org)
    money_rows = money.summary(invoices, payments, win)
    currency = money_rows[0]["currency"] if money_rows else None
    people = _people(org, members, professionals, win, currency)

    kpis = {
        "members": {"value": len(members)},
        "lawyers": {
            "value": len(professionals),
            "verified": sum(
                1 for p in professionals.values() if p.verification_status == "VERIFIED"
            ),
        },
        "matters_open": {"value": matters.filter(status__in=OPEN_MATTER).count()},
        "matters_new": compare(matters, "created_at", win),
        "clients_active": {"value": clients.filter(status=Client.Status.ACTIVE).count()},
        "clients_new": compare(clients, "created_at", win),
        **booking_kpis(ConsultationBooking.objects.filter(organization=org), win),
        **task_kpis(Task.objects.filter(organization=org), win),
        "deadlines_soon": {
            "value": Deadline.objects.filter(
                organization=org,
                due_at__gte=now,
                due_at__lt=now + timedelta(days=14),
                matter__status__in=OPEN_MATTER,
            ).count()
        },
        "documents_new": compare(Document.objects.filter(organization=org), "created_at", win),
        "contracts_sent": compare(contracts, "sent_at", win),
        "contracts_signed": compare(contracts, "completed_at", win),
        "contracts_waiting": {"value": contracts.filter(status=Contract.Status.SENT).count()},
        "activity": compare(events, "timestamp", win),
        "failed_actions": compare(events.filter(success=False), "timestamp", win),
        "failed_logins": compare(
            LoginAttempt.objects.filter(
                email__in=[p["email"].lower() for p in people], succeeded=False
            ),
            "created_at",
            win,
        ),
    }
    area_names = {
        **dict(
            matters.exclude(practice_area=None)
            .values_list("practice_area_id", "practice_area__display_name")
            .distinct()
        ),
        **dict(
            matters.exclude(firm_practice_area=None)
            .values_list("firm_practice_area_id", "firm_practice_area__name")
            .distinct()
        ),
    }
    by_area: dict[str, int] = {}
    for row in (
        matters.filter(status__in=OPEN_MATTER)
        .values("practice_area_id", "firm_practice_area_id")
        .annotate(n=Count("pk"))
        .order_by()
    ):
        key = row["firm_practice_area_id"] or row["practice_area_id"]
        label = area_names.get(key, "") if key else ""
        by_area[label] = by_area.get(label, 0) + row["n"]
    return {
        "period": win.as_dict(),
        "organization": {"id": str(org.id), "name": org.name},
        "currency": currency,
        "kpis": kpis,
        "money": money_rows,
        "charts": {
            "activity": merge_series(
                actions=series(events, "timestamp", win),
                matters=series(matters, "created_at", win),
                documents=series(Document.objects.filter(organization=org), "created_at", win),
            ),
            "revenue": money.revenue_series(invoices, payments, win, currency),
            "matters_by_status": by_value(matters, "status"),
            "matters_by_area": [
                {"key": key, "count": count}
                for key, count in sorted(by_area.items(), key=lambda item: -item[1])[:8]
            ],
            "activity_by_area": audit_areas(in_window(events, "timestamp", win)),
            "tasks_by_status": by_value(Task.objects.filter(organization=org), "status"),
        },
        "people": people,
        "attention": _attention(org, people, money_rows, win),
        "inventory": _inventory(org),
    }
