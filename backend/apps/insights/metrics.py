"""Building blocks shared by every report: the reporting window, time series, KPI values and
the audit-area breakdown.

Days are counted in UTC. Bucketing in UTC keeps MySQL from needing its time-zone tables
(CONVERT_TZ returns NULL without them), and a report spanning weeks is not changed by it.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from django.db.models import Count, QuerySet, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

ALLOWED_DAYS = (7, 30, 90, 365)
DEFAULT_DAYS = 30


@dataclass(frozen=True)
class Window:
    """The reporting period and the period of the same length just before it, for comparison."""

    days: int
    start: datetime
    end: datetime
    previous_start: datetime

    @property
    def monthly(self) -> bool:
        return self.days > 90

    def as_dict(self) -> dict:
        return {"days": self.days, "start": self.start, "end": self.end}


def window(raw_days: str | int | None) -> Window:
    try:
        days = int(raw_days) if raw_days is not None and raw_days != "" else DEFAULT_DAYS
    except (TypeError, ValueError):
        days = DEFAULT_DAYS
    if days not in ALLOWED_DAYS:
        days = DEFAULT_DAYS
    end = timezone.now()
    start = end - timedelta(days=days)
    return Window(days=days, start=start, end=end, previous_start=start - timedelta(days=days))


def in_window(queryset: QuerySet, field: str, win: Window) -> QuerySet:
    return queryset.filter(**{f"{field}__gte": win.start, f"{field}__lt": win.end})


def in_previous(queryset: QuerySet, field: str, win: Window) -> QuerySet:
    return queryset.filter(**{f"{field}__gte": win.previous_start, f"{field}__lt": win.start})


def compare(queryset: QuerySet, field: str, win: Window) -> dict:
    """A count for the period and for the period before it."""
    return {
        "value": in_window(queryset, field, win).count(),
        "previous": in_previous(queryset, field, win).count(),
    }


def _bucket_keys(win: Window) -> list[date]:
    first = win.start.astimezone(UTC).date()
    last = win.end.astimezone(UTC).date()
    if win.monthly:
        keys, cursor = [], first.replace(day=1)
        while cursor <= last:
            keys.append(cursor)
            cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        return keys
    return [first + timedelta(days=offset) for offset in range((last - first).days + 1)]


def _as_date(value) -> date:
    return value.date() if isinstance(value, datetime) else value


def series(queryset: QuerySet, field: str, win: Window, *, total: str | None = None) -> dict:
    """Counts (or a summed column) per day, or per month for a year; empty buckets are zeros."""
    trunc = TruncMonth if win.monthly else TruncDate
    rows = (
        in_window(queryset, field, win)
        .annotate(bucket=trunc(field, tzinfo=UTC))
        .values("bucket")
        .annotate(amount=Sum(total) if total else Count("pk"))
        .order_by()
    )
    found = {_as_date(row["bucket"]): row["amount"] or 0 for row in rows if row["bucket"]}
    return {key.isoformat(): int(found.get(key, 0)) for key in _bucket_keys(win)}


def merge_series(**named: dict) -> list[dict]:
    """{"a": {day: n}, "b": {day: m}} -> [{"date": day, "a": n, "b": m}, ...] for one chart."""
    keys = next(iter(named.values())).keys() if named else []
    return [
        {"date": key, **{name: values.get(key, 0) for name, values in named.items()}}
        for key in keys
    ]


def audit_areas(events: QuerySet, limit: int = 10) -> list[dict]:
    """Activity grouped by area: the part of the action before the first dot (matter, billing…)."""
    totals: Counter[str] = Counter()
    for row in events.values("action").annotate(n=Count("pk")).order_by():
        totals[row["action"].split(".", 1)[0]] += row["n"]
    return [{"area": area, "count": count} for area, count in totals.most_common(limit)]


def by_value(queryset: QuerySet, field: str) -> list[dict]:
    rows = queryset.values(field).annotate(n=Count("pk")).order_by("-n")
    return [{"key": row[field] or "", "count": row["n"]} for row in rows]


def rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def person_name(user) -> str:
    if user is None:
        return ""
    return f"{user.first_name} {user.last_name}".strip() or user.email
