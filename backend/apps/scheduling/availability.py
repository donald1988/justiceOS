"""Free-time computation shared by public booking and task auto-planning.

All arithmetic is on aware datetimes; weekly windows are interpreted in the member's own
timezone (so 09:00-17:00 stays 09:00-17:00 across DST changes). Busy time comes from:
- the member's own blocking calendar events (incl. consultations and task blocks),
- court events on matters the member leads (assumed COURT_EVENT_DURATION long),
each padded by the profile's buffer.

Nothing here ever exposes *what* the busy time is — callers get free slots only.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone as dj_timezone

from .models import CalendarEvent, ConsultationBooking, SchedulingProfile

COURT_EVENT_DURATION = timedelta(hours=2)


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime

    def overlaps(self, other: "Interval") -> bool:
        return self.start < other.end and other.start < self.end


def busy_intervals(
    profile: SchedulingProfile, range_start: datetime, range_end: datetime
) -> list[Interval]:
    from apps.court_prep.models import CourtEvent

    buffer = timedelta(minutes=profile.buffer_minutes)
    membership = profile.membership
    intervals = [
        Interval(event.start_at - buffer, event.end_at + buffer)
        for event in CalendarEvent.objects.filter(
            owner=membership,
            blocks_time=True,
            start_at__lt=range_end + buffer,
            end_at__gt=range_start - buffer,
        ).exclude(status=CalendarEvent.Status.CANCELLED)
    ]
    court_events = CourtEvent.objects.filter(
        matter__lead_lawyer=membership,
        status=CourtEvent.Status.SCHEDULED,
        scheduled_at__lt=range_end + buffer,
        scheduled_at__gt=range_start - COURT_EVENT_DURATION - buffer,
    )
    intervals.extend(
        Interval(court.scheduled_at - buffer, court.scheduled_at + COURT_EVENT_DURATION + buffer)
        for court in court_events
    )
    return sorted(intervals, key=lambda interval: interval.start)


def working_intervals(
    profile: SchedulingProfile, start_day: date, end_day: date, *, bookable_only: bool
) -> list[Interval]:
    """Weekly windows expanded into concrete aware intervals for [start_day, end_day]."""
    zone = ZoneInfo(profile.timezone)
    windows = list(profile.windows.all())
    if bookable_only:
        windows = [window for window in windows if window.allow_bookings]
    intervals: list[Interval] = []
    day = start_day
    while day <= end_day:
        for window in windows:
            if window.weekday == day.weekday():
                intervals.append(
                    Interval(
                        datetime.combine(day, window.start_time, tzinfo=zone),
                        datetime.combine(day, window.end_time, tzinfo=zone),
                    )
                )
        day += timedelta(days=1)
    return sorted(intervals, key=lambda interval: interval.start)


def _ceil_to_step(moment: datetime, step_minutes: int) -> datetime:
    moment = moment.replace(second=0, microsecond=0)
    remainder = moment.minute % step_minutes
    return moment if remainder == 0 else moment + timedelta(minutes=step_minutes - remainder)


def bookable_slots(
    profile: SchedulingProfile,
    start_day: date,
    days: int,
    *,
    now: datetime | None = None,
) -> list[datetime]:
    """Start times a client may book, honouring notice, window, buffers and daily limits."""
    now = now or dj_timezone.now()
    zone = ZoneInfo(profile.timezone)
    today = now.astimezone(zone).date()
    last_day = today + timedelta(days=profile.booking_window_days)
    start_day = max(start_day, today)
    end_day = min(start_day + timedelta(days=max(days, 1) - 1), last_day)
    if end_day < start_day:
        return []

    duration = timedelta(minutes=profile.consultation_minutes)
    step = timedelta(minutes=profile.slot_step_minutes)
    earliest = now + timedelta(hours=profile.minimum_notice_hours)
    windows = working_intervals(profile, start_day, end_day, bookable_only=True)
    if not windows:
        return []
    busy = busy_intervals(profile, windows[0].start, windows[-1].end)

    bookings_per_day: dict[date, int] = {}
    for booking_start in ConsultationBooking.objects.filter(
        host=profile.membership,
        status=ConsultationBooking.Status.CONFIRMED,
        start_at__gte=windows[0].start - timedelta(days=1),
        start_at__lt=windows[-1].end + timedelta(days=1),
    ).values_list("start_at", flat=True):
        local_day = booking_start.astimezone(zone).date()
        bookings_per_day[local_day] = bookings_per_day.get(local_day, 0) + 1

    slots: list[datetime] = []
    for window in windows:
        if bookings_per_day.get(window.start.date(), 0) >= profile.daily_booking_limit:
            continue
        cursor = window.start
        while cursor + duration <= window.end:
            candidate = Interval(cursor, cursor + duration)
            if cursor >= earliest and not any(candidate.overlaps(b) for b in busy):
                slots.append(cursor)
            cursor += step
    return slots


def find_free_block(
    *,
    profile: SchedulingProfile,
    minutes: int,
    not_before: datetime,
    not_after: datetime,
    extra_busy: list[Interval],
) -> Interval | None:
    """Earliest gap of `minutes` within working hours (all windows), for task auto-planning."""
    zone = ZoneInfo(profile.timezone)
    windows = working_intervals(
        profile,
        not_before.astimezone(zone).date(),
        not_after.astimezone(zone).date(),
        bookable_only=False,
    )
    if not windows:
        return None
    busy = busy_intervals(profile, windows[0].start, windows[-1].end) + extra_busy
    duration = timedelta(minutes=minutes)
    for window in windows:
        cursor = _ceil_to_step(max(window.start, not_before), 15)
        while cursor + duration <= min(window.end, not_after):
            candidate = Interval(cursor, cursor + duration)
            clash = next((b for b in busy if candidate.overlaps(b)), None)
            if clash is None:
                return candidate
            cursor = _ceil_to_step(max(cursor + timedelta(minutes=15), clash.end), 15)
    return None
