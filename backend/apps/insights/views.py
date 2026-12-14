"""Reports and audit trail API (/api/v1/insights/...).

firm/      the workspace report for members holding `audit.view` (firm owners and admins)
me/        every member's own report and activity
platform/  platform auditors and administrators only: the whole platform

Each scope has a report, a paginated activity feed and CSV exports. Downloading an export is
itself recorded in the audit trail, so the audit shows who took a copy of what.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event
from apps.matters.models import Matter
from apps.organizations.firm_admin import user_has_mfa
from apps.organizations.firm_admin_views import _actor
from apps.organizations.models import Organization
from apps.organizations.policies import has_permission
from apps.professionals.models import LegalProfessional
from apps.staff.roles import can_view_platform_insights

from . import feed
from .firm import OPEN_MATTER, _inventory, firm_events, firm_report
from .metrics import person_name, window
from .personal import my_events, my_matters, personal_report
from .platform import platform_report
from .subscriptions import subscriptions_report


class ExportThrottle(UserRateThrottle):
    rate = "60/hour"
    scope = "insights_export"


class IsPlatformStaff(permissions.BasePermission):
    """Platform auditors and administrators (see apps.staff.roles)."""

    def has_permission(self, request, view) -> bool:
        return can_view_platform_insights(request.user)


def _denied(message: str) -> Response:
    return Response({"detail": message}, status=status.HTTP_403_FORBIDDEN)


def _firm_auditor(request):
    actor = _actor(request)
    if actor is None or not has_permission(membership=actor, permission_code="audit.view"):
        return None
    return actor


def _log_export(request, *, scope: str, kind: str, days: int, organization_id=None) -> None:
    record_audit_event(
        action="insights.export_downloaded",
        resource_type="report",
        organization_id=organization_id,
        actor_id=request.user.id,
        sensitivity="CONFIDENTIAL",
        metadata={"scope": scope, "kind": kind, "days": days},
    )


def _unknown_export() -> Response:
    return Response({"detail": "Unknown export."}, status=status.HTTP_404_NOT_FOUND)


def _matter_rows(matters):
    for matter in matters.select_related(
        "client", "lead_lawyer__user", "practice_area", "firm_practice_area"
    ).order_by("matter_number"):
        area = matter.firm_practice_area or matter.practice_area
        yield [
            matter.matter_number,
            matter.title,
            matter.client.display_name,
            matter.status,
            matter.priority,
            person_name(matter.lead_lawyer.user),
            getattr(area, "name", None) or getattr(area, "display_name", ""),
            matter.created_at,
            matter.updated_at,
        ]


MATTER_HEADER = [
    "number",
    "title",
    "client",
    "status",
    "priority",
    "lead_lawyer",
    "practice_area",
    "opened_at",
    "last_updated",
]


# --- firm ---------------------------------------------------------------------------------------


class FirmReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _firm_auditor(request)
        if actor is None:
            return _denied("Workspace reports are for firm administrators.")
        return Response(firm_report(actor.organization, window(request.query_params.get("days"))))


class FirmActivityView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _firm_auditor(request)
        if actor is None:
            return _denied("Workspace reports are for firm administrators.")
        params = request.query_params.copy()
        params.pop("organization", None)
        events = feed.filtered(
            firm_events(actor.organization),
            params,
            window(params.get("days")),
        )
        return Response(feed.page(events, params))


class FirmExportView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ExportThrottle]

    def get(self, request, kind: str):
        actor = _firm_auditor(request)
        if actor is None:
            return _denied("Workspace reports are for firm administrators.")
        org = actor.organization
        win = window(request.query_params.get("days"))
        if kind == "activity":
            params = request.query_params.copy()
            params.pop("organization", None)
            events = feed.filtered(firm_events(org), params, win)
            response = feed.csv_response(
                "workspace-activity", feed.ACTIVITY_HEADER, feed.activity_rows(events)
            )
        elif kind == "people":
            people = firm_report(org, win)["people"]
            header = [
                "name", "email", "role", "is_lawyer", "verification_status", "has_mfa",
                "joined_at", "last_login", "last_activity", "open_matters", "new_matters",
                "open_tasks", "overdue_tasks", "tasks_done", "bookings", "documents",
                "invoiced_minor", "actions",
            ]  # fmt: skip
            response = feed.csv_response(
                "workspace-people",
                header,
                (
                    [p[key if key != "invoiced_minor" else "invoiced"] for key in header]
                    for p in people
                ),
            )
        elif kind == "matters":
            response = feed.csv_response(
                "workspace-matters",
                MATTER_HEADER,
                _matter_rows(Matter.objects.filter(organization=org)),
            )
        elif kind == "inventory":
            response = feed.csv_response(
                "workspace-inventory",
                ["item", "total", "active"],
                ([item["key"], item["total"], item["active"]] for item in _inventory(org)),
            )
        else:
            return _unknown_export()
        _log_export(request, scope="firm", kind=kind, days=win.days, organization_id=org.id)
        return response


# --- me -----------------------------------------------------------------------------------------


class MyReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None:
            return _denied("Open a workspace first.")
        return Response(personal_report(actor, window(request.query_params.get("days"))))


class MyActivityView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        actor = _actor(request)
        if actor is None:
            return _denied("Open a workspace first.")
        params = request.query_params.copy()
        for key in ("organization", "actor"):
            params.pop(key, None)
        events = feed.filtered(my_events(actor), params, window(params.get("days")))
        return Response(feed.page(events, params))


class MyExportView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ExportThrottle]

    def get(self, request, kind: str):
        actor = _actor(request)
        if actor is None:
            return _denied("Open a workspace first.")
        win = window(request.query_params.get("days"))
        if kind == "activity":
            params = request.query_params.copy()
            for key in ("organization", "actor"):
                params.pop(key, None)
            events = feed.filtered(my_events(actor), params, win)
            response = feed.csv_response(
                "my-activity", feed.ACTIVITY_HEADER, feed.activity_rows(events)
            )
        elif kind == "matters":
            ids = my_matters(actor).values_list("id", flat=True)
            response = feed.csv_response(
                "my-matters", MATTER_HEADER, _matter_rows(Matter.objects.filter(id__in=list(ids)))
            )
        else:
            return _unknown_export()
        _log_export(
            request, scope="me", kind=kind, days=win.days, organization_id=actor.organization_id
        )
        return response


# --- platform -----------------------------------------------------------------------------------


class PlatformReportView(APIView):
    permission_classes = [IsPlatformStaff]

    def get(self, request):
        return Response(platform_report(window(request.query_params.get("days"))))


class PlatformSubscriptionsView(APIView):
    """Who pays, who owes, MRR. Read-only; recording payments is in apps.staff (admins only)."""

    permission_classes = [IsPlatformStaff]

    def get(self, request):
        return Response(subscriptions_report(window(request.query_params.get("days"))))


class PlatformActivityView(APIView):
    permission_classes = [IsPlatformStaff]

    def get(self, request):
        params = request.query_params
        events = feed.filtered(AuditEvent.objects.all(), params, window(params.get("days")))
        return Response(feed.page(events, params, with_organization=True))


def _organization_rows():
    organizations = Organization.objects.select_related("country").annotate(
        members=Count("memberships", filter=Q(memberships__is_active=True), distinct=True),
        matters_total=Count("matters", distinct=True),
        matters_open=Count("matters", filter=Q(matters__status__in=OPEN_MATTER), distinct=True),
    )
    lawyers = dict(
        LegalProfessional.objects.values_list("organization")
        .annotate(n=Count("pk"))
        .values_list("organization", "n")
        .order_by()
    )
    verified = dict(
        LegalProfessional.objects.filter(verification_status="VERIFIED")
        .values_list("organization")
        .annotate(n=Count("pk"))
        .values_list("organization", "n")
        .order_by()
    )
    for org in organizations.order_by("name").iterator(chunk_size=500):
        yield [
            org.name,
            org.country_id or "",
            org.is_active,
            org.require_mfa,
            org.members,
            lawyers.get(org.id, 0),
            verified.get(org.id, 0),
            org.matters_total,
            org.matters_open,
            org.created_at,
        ]


def _user_rows():
    lawyers = dict(LegalProfessional.objects.values_list("user_id", "verification_status"))
    users = (
        get_user_model()
        .objects.select_related("mfa_configuration")
        .annotate(workspaces=Count("memberships", filter=Q(memberships__is_active=True)))
        .order_by("created_at")
    )
    for user in users.iterator(chunk_size=500):
        yield [
            user.email,
            person_name(user),
            user.is_active,
            user.is_staff,
            user.is_email_verified,
            user_has_mfa(user),
            user.workspaces,
            user.id in lawyers,
            lawyers.get(user.id, ""),
            user.created_at,
            user.last_login,
        ]


class PlatformExportView(APIView):
    permission_classes = [IsPlatformStaff]
    throttle_classes = [ExportThrottle]

    def get(self, request, kind: str):
        win = window(request.query_params.get("days"))
        if kind == "activity":
            events = feed.filtered(AuditEvent.objects.all(), request.query_params, win)
            response = feed.csv_response(
                "platform-activity", feed.ACTIVITY_HEADER, feed.activity_rows(events)
            )
        elif kind == "organizations":
            response = feed.csv_response(
                "platform-organizations",
                [
                    "name",
                    "country",
                    "is_active",
                    "requires_mfa",
                    "active_members",
                    "lawyers",
                    "verified_lawyers",
                    "matters",
                    "open_matters",
                    "created_at",
                ],  # fmt: skip
                _organization_rows(),
            )
        elif kind == "users":
            response = feed.csv_response(
                "platform-users",
                [
                    "email",
                    "name",
                    "is_active",
                    "is_staff",
                    "email_verified",
                    "has_mfa",
                    "workspaces",
                    "is_lawyer",
                    "verification_status",
                    "joined_at",
                    "last_login",
                ],  # fmt: skip
                _user_rows(),
            )
        elif kind == "subscriptions":
            header = [
                "name", "country", "plan_code", "price_cents", "interval", "status", "seats_used",
                "seat_limit", "current_period_end", "owed_cents", "overdue_cents", "days_overdue",
                "last_paid_at", "paid_total_cents", "owners", "since",
            ]  # fmt: skip
            firms = subscriptions_report(win)["firms"]
            response = feed.csv_response(
                "platform-subscriptions",
                header,
                ([";".join(f[k]) if k == "owners" else f[k] for k in header] for f in firms),
            )
        else:
            return _unknown_export()
        _log_export(request, scope="platform", kind=kind, days=win.days)
        return response
