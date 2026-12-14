"""The audit trail as a searchable, paginated feed and as CSV, for the three report scopes."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from datetime import datetime

from django.db.models import Q, QuerySet
from django.http import StreamingHttpResponse
from django.utils import timezone

from .metrics import Window, in_window, person_name

PAGE_SIZE = 50
EXPORT_LIMIT = 50_000


def filtered(events: QuerySet, params, win: Window) -> QuerySet:
    events = in_window(events, "timestamp", win)
    if area := params.get("area"):
        events = events.filter(action__startswith=f"{area}.")
    if search := (params.get("q") or "").strip():
        events = events.filter(
            Q(action__icontains=search)
            | Q(resource_type__icontains=search)
            | Q(actor__email__icontains=search)
            | Q(failure_reason__icontains=search)
        )
    if actor := params.get("actor"):
        events = events.filter(actor_id=actor)
    if organization := params.get("organization"):
        events = events.filter(organization_id=organization)
    outcome = params.get("outcome")
    if outcome == "failed":
        events = events.filter(success=False)
    elif outcome == "succeeded":
        events = events.filter(success=True)
    return events.select_related("actor", "organization").order_by("-timestamp")


def row(event, *, with_organization: bool) -> dict:
    data = {
        "id": str(event.id),
        "timestamp": event.timestamp,
        "actor_id": str(event.actor_id) if event.actor_id else None,
        "actor_name": person_name(event.actor),
        "actor_email": event.actor.email if event.actor else "",
        "action": event.action,
        "resource_type": event.resource_type,
        "resource_id": str(event.resource_id) if event.resource_id else None,
        "matter_id": str(event.matter_id) if event.matter_id else None,
        "success": event.success,
        "failure_reason": event.failure_reason,
        "sensitivity": event.sensitivity,
        "ip_address": event.ip_address,
    }
    if with_organization:
        data["organization"] = event.organization.name if event.organization else ""
        data["organization_id"] = str(event.organization_id) if event.organization_id else None
    return data


def page(events: QuerySet, params, *, with_organization: bool = False) -> dict:
    try:
        number = max(int(params.get("page", 1)), 1)
    except (TypeError, ValueError):
        number = 1
    total = events.count()
    start = (number - 1) * PAGE_SIZE
    return {
        "count": total,
        "page": number,
        "page_size": PAGE_SIZE,
        "results": [
            row(e, with_organization=with_organization) for e in events[start : start + PAGE_SIZE]
        ],
    }


# --- CSV ----------------------------------------------------------------------------------------


class _Echo:
    def write(self, value: str) -> str:
        return value


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value)
    # A cell starting with = + - @ would run as a formula in Excel or Sheets (CSV injection).
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def csv_response(
    filename: str, header: list[str], rows: Iterable[Iterable]
) -> StreamingHttpResponse:
    writer = csv.writer(_Echo())

    def lines() -> Iterator[str]:
        yield "\ufeff"  # lets Excel read accents (Lumière, Associés) correctly
        yield writer.writerow(header)
        for values in rows:
            yield writer.writerow([_cell(value) for value in values])

    stamp = timezone.now().strftime("%Y%m%d-%H%M")
    response = StreamingHttpResponse(lines(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}-{stamp}.csv"'
    response["Cache-Control"] = "no-store"
    return response


ACTIVITY_HEADER = [
    "timestamp",
    "organization",
    "actor",
    "actor_email",
    "action",
    "resource_type",
    "resource_id",
    "matter_id",
    "success",
    "failure_reason",
    "sensitivity",
    "ip_address",
]


def activity_rows(events: QuerySet) -> Iterator[list]:
    for event in events[:EXPORT_LIMIT].iterator(chunk_size=2000):
        yield [
            event.timestamp,
            event.organization.name if event.organization else "",
            person_name(event.actor),
            event.actor.email if event.actor else "",
            event.action,
            event.resource_type,
            event.resource_id,
            event.matter_id,
            event.success,
            event.failure_reason,
            event.sensitivity,
            event.ip_address,
        ]
