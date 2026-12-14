"""The platform report for JusticeOS staff: growth, usage, trust and security across every
firm, plus the inventory a platform audit asks for (organizations and user accounts)."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.accounts.models import LoginAttempt
from apps.ai.models import AIExecution
from apps.audit.models import AuditEvent
from apps.billing.models import Invoice, Payment
from apps.clients.models import ClientPortalAccess
from apps.contracts.models import Contract
from apps.documents.models import Document
from apps.matters.models import Matter
from apps.organizations.models import Organization, OrganizationMembership
from apps.professionals.models import LegalProfessional
from apps.scheduling.models import ConsultationBooking
from apps.verification.models import VerificationFlag

from . import money
from .firm import OPEN_MATTER
from .metrics import (
    Window,
    audit_areas,
    by_value,
    compare,
    in_previous,
    in_window,
    merge_series,
    series,
)

TOP_ORGANIZATIONS = 10


def _distinct_actors(events, win: Window, *, previous: bool = False) -> int:
    scoped = (
        in_previous(events, "timestamp", win) if previous else in_window(events, "timestamp", win)
    )
    return scoped.exclude(actor=None).values("actor").distinct().count()


def top_organizations(win: Window) -> list[dict]:
    rows = (
        in_window(AuditEvent.objects.exclude(organization=None), "timestamp", win)
        .values("organization")
        .annotate(actions=Count("pk"), failed=Count("pk", filter=Q(success=False)))
        .order_by("-actions")[:TOP_ORGANIZATIONS]
    )
    ids = [row["organization"] for row in rows]
    orgs = {
        org.id: org
        for org in Organization.objects.filter(id__in=ids).annotate(
            members=Count("memberships", filter=Q(memberships__is_active=True), distinct=True),
            open_matters=Count("matters", filter=Q(matters__status__in=OPEN_MATTER), distinct=True),
        )
    }
    return [
        {
            "id": str(row["organization"]),
            "name": orgs[row["organization"]].name,
            "country": orgs[row["organization"]].country_id,
            "members": orgs[row["organization"]].members,
            "open_matters": orgs[row["organization"]].open_matters,
            "actions": row["actions"],
            "failed": row["failed"],
            "created_at": orgs[row["organization"]].created_at,
        }
        for row in rows
        if row["organization"] in orgs
    ]


def platform_report(win: Window) -> dict:
    users = get_user_model().objects.all()
    events = AuditEvent.objects.all()
    lawyers = LegalProfessional.objects.all()
    organizations = Organization.objects.all()
    failed_logins = LoginAttempt.objects.filter(succeeded=False)
    ai = AIExecution.objects.all()
    invoices = Invoice.objects.all()
    payments = Payment.objects.all()
    money_rows = money.summary(invoices, payments, win)
    lawyer_users = set(lawyers.values_list("user_id", flat=True))
    member_users = set(
        OrganizationMembership.objects.filter(is_active=True).values_list("user_id", flat=True)
    )
    client_users = set(
        ClientPortalAccess.objects.filter(is_active=True).values_list("user_id", flat=True)
    )

    kpis = {
        "users": {"value": users.filter(is_active=True).count()},
        "users_new": compare(users, "created_at", win),
        "users_active": {
            "value": _distinct_actors(events, win),
            "previous": _distinct_actors(events, win, previous=True),
        },
        "organizations": {"value": organizations.filter(is_active=True).count()},
        "organizations_new": compare(organizations, "created_at", win),
        "lawyers": {
            "value": lawyers.count(),
            "verified": lawyers.filter(verification_status="VERIFIED").count(),
        },
        "verification_queue": {"value": lawyers.filter(verification_status="UNDER_REVIEW").count()},
        "blocking_flags": {
            "value": VerificationFlag.objects.filter(resolved_at=None, severity="BLOCKING").count()
        },
        "matters_new": compare(Matter.objects.all(), "created_at", win),
        "bookings": compare(
            ConsultationBooking.objects.exclude(status=ConsultationBooking.Status.CANCELLED),
            "start_at",
            win,
        ),
        "documents_new": compare(Document.objects.all(), "created_at", win),
        "contracts_signed": compare(Contract.objects.all(), "completed_at", win),
        "ai_runs": compare(ai, "started_at", win),
        "ai_cost": {
            "value": float(
                in_window(ai, "started_at", win).aggregate(total=Sum("estimated_cost"))["total"]
                or 0
            )
        },
        "activity": compare(events, "timestamp", win),
        "failed_actions": compare(events.filter(success=False), "timestamp", win),
        "failed_logins": compare(failed_logins, "created_at", win),
        "suspicious_logins": compare(
            LoginAttempt.objects.filter(is_suspicious=True), "created_at", win
        ),
    }
    return {
        "period": win.as_dict(),
        "kpis": kpis,
        "money": money_rows,
        "charts": {
            "growth": merge_series(
                users=series(users, "created_at", win),
                organizations=series(organizations, "created_at", win),
                lawyers=series(lawyers, "created_at", win),
            ),
            "activity": merge_series(
                actions=series(events, "timestamp", win),
                logins=series(LoginAttempt.objects.filter(succeeded=True), "created_at", win),
                failed_logins=series(failed_logins, "created_at", win),
            ),
            "activity_by_area": audit_areas(in_window(events, "timestamp", win)),
            "verification": by_value(lawyers, "verification_status"),
            "user_kinds": [
                {"key": "lawyers", "count": len(lawyer_users)},
                {"key": "firm_staff", "count": len(member_users - lawyer_users)},
                {"key": "clients", "count": len(client_users - member_users - lawyer_users)},
                {"key": "platform_staff", "count": users.filter(is_staff=True).count()},
            ],
        },
        "top_organizations": top_organizations(win),
        "organizations": [
            {"id": str(org.id), "name": org.name}
            for org in organizations.order_by("name").only("id", "name")[:500]
        ],
        "now": timezone.now(),
    }
