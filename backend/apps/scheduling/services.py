from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.common.emails import format_when, language_for_user, send_email, term
from apps.matters.policies import has_matter_access
from apps.organizations.models import OrganizationMembership

from .availability import Interval, bookable_slots, find_free_block
from .meetings import create_meeting
from .models import (
    BOOKABLE_LOCATIONS,
    AvailabilityWindow,
    CalendarEvent,
    ConsultationBooking,
    LocationType,
    SchedulingProfile,
    Task,
)

PRIORITY_RANK = {
    Task.Priority.URGENT: 0,
    Task.Priority.HIGH: 1,
    Task.Priority.MEDIUM: 2,
    Task.Priority.LOW: 3,
}

# Monday-Friday, 09:00-12:00 and 13:00-17:00: a sane default nobody has to configure.
DEFAULT_WINDOWS = [
    (weekday, start, end)
    for weekday in range(5)
    for start, end in ((time(9), time(12)), (time(13), time(17)))
]


# --- profile ---------------------------------------------------------------------------------


def get_or_create_scheduling_profile(membership: OrganizationMembership) -> SchedulingProfile:
    profile = (
        SchedulingProfile.objects.filter(membership=membership).prefetch_related("windows").first()
    )
    if profile is not None:
        return profile
    from apps.professionals.models import LegalProfessional

    professional = LegalProfessional.objects.filter(
        organization_id=membership.organization_id, user_id=membership.user_id
    ).first()
    tz = professional.timezone if professional else membership.organization.timezone
    with transaction.atomic():
        profile, created = SchedulingProfile.objects.get_or_create(
            membership=membership, defaults={"timezone": tz}
        )
        if created:
            AvailabilityWindow.objects.bulk_create(
                AvailabilityWindow(profile=profile, weekday=day, start_time=start, end_time=end)
                for day, start, end in DEFAULT_WINDOWS
            )
    return SchedulingProfile.objects.prefetch_related("windows").get(id=profile.id)


@transaction.atomic
def update_scheduling_profile(
    *, profile: SchedulingProfile, fields: dict, windows: list[dict] | None
) -> SchedulingProfile:
    if "timezone" in fields:
        from apps.accounts.services import validate_timezone

        validate_timezone(fields["timezone"])
    if "offered_locations" in fields:
        locations = list(dict.fromkeys(fields["offered_locations"]))
        invalid = set(locations) - set(BOOKABLE_LOCATIONS)
        if invalid or not locations:
            raise ValidationError("Choose at least one valid meeting location.")
        fields["offered_locations"] = locations
    for name, value in fields.items():
        setattr(profile, name, value)
    profile.full_clean(exclude=["membership"])
    profile.save()
    if windows is not None:
        by_day: dict[int, list[tuple[time, time]]] = {}
        for window in windows:
            if window["end_time"] <= window["start_time"]:
                raise ValidationError("Each availability window must end after it starts.")
            by_day.setdefault(window["weekday"], []).append(
                (window["start_time"], window["end_time"])
            )
        for day_windows in by_day.values():
            day_windows.sort()
            for (_, previous_end), (next_start, _) in zip(
                day_windows, day_windows[1:], strict=False
            ):
                if next_start < previous_end:
                    raise ValidationError("Availability windows on the same day cannot overlap.")
        profile.windows.all().delete()
        AvailabilityWindow.objects.bulk_create(
            AvailabilityWindow(
                profile=profile,
                weekday=window["weekday"],
                start_time=window["start_time"],
                end_time=window["end_time"],
                allow_bookings=window.get("allow_bookings", True),
            )
            for window in windows
        )
    return SchedulingProfile.objects.prefetch_related("windows").get(id=profile.id)


# --- related-object validation ----------------------------------------------------------------


def _validated_links(*, membership: OrganizationMembership, matter=None, client=None):
    if matter is not None:
        if matter.organization_id != membership.organization_id or not has_matter_access(
            membership=membership, matter=matter
        ):
            raise ValidationError("Matter not found.")
    if client is not None and client.organization_id != membership.organization_id:
        raise ValidationError("Client not found.")
    return matter, client


# --- calendar events -------------------------------------------------------------------------


def create_event(*, membership: OrganizationMembership, user, **fields) -> CalendarEvent:
    if fields["end_at"] <= fields["start_at"]:
        raise ValidationError("The event must end after it starts.")
    _validated_links(
        membership=membership, matter=fields.get("matter"), client=fields.get("client")
    )
    return CalendarEvent.objects.create(
        organization_id=membership.organization_id, owner=membership, created_by=user, **fields
    )


def update_event(*, event: CalendarEvent, membership, **fields) -> CalendarEvent:
    if event.source == CalendarEvent.Source.BOOKING and (
        "start_at" in fields or "end_at" in fields
    ):
        raise ValidationError("Reschedule client consultations by cancelling and rebooking.")
    _validated_links(
        membership=membership, matter=fields.get("matter"), client=fields.get("client")
    )
    for name, value in fields.items():
        setattr(event, name, value)
    if event.end_at <= event.start_at:
        raise ValidationError("The event must end after it starts.")
    event.save()
    return event


# --- tasks -----------------------------------------------------------------------------------


def create_task(*, membership: OrganizationMembership, user, assignee=None, **fields) -> Task:
    assignee = assignee or membership
    if assignee.organization_id != membership.organization_id or not assignee.is_active:
        raise ValidationError("Assignee must be an active member of your organization.")
    _validated_links(
        membership=membership, matter=fields.get("matter"), client=fields.get("client")
    )
    task = Task.objects.create(
        organization_id=membership.organization_id, assignee=assignee, created_by=user, **fields
    )
    if assignee.id != membership.id:
        send_email(key="task.assigned", user=assignee.user, title=task.title, assigner=user.email)
    return task


@transaction.atomic
def update_task(*, task: Task, membership, **fields) -> Task:
    if "assignee" in fields and fields["assignee"].organization_id != task.organization_id:
        raise ValidationError("Assignee must be an active member of your organization.")
    _validated_links(
        membership=membership, matter=fields.get("matter"), client=fields.get("client")
    )
    previous_status = task.status
    for name, value in fields.items():
        setattr(task, name, value)
    if task.status == Task.Status.DONE and previous_status != Task.Status.DONE:
        task.completed_at = timezone.now()
        _release_future_block(task)
    elif task.status == Task.Status.CANCELLED:
        _release_future_block(task)
    elif task.status in Task.OPEN_STATUSES:
        task.completed_at = None
    task.save()
    return task


def _release_future_block(task: Task) -> None:
    """Finishing early frees the focus block it was planned into, so the time is bookable."""
    event = task.scheduled_event
    if event is not None and event.start_at > timezone.now():
        task.scheduled_event = None
        event.status = CalendarEvent.Status.CANCELLED
        event.save(update_fields=["status", "updated_at"])


@dataclass
class AutoPlanResult:
    scheduled: list[Task]
    at_risk: list[Task]


@transaction.atomic
def auto_plan_tasks(
    *, membership: OrganizationMembership, user, days: int = 5, now: datetime | None = None
) -> AutoPlanResult:
    """Time-blocks open, unscheduled tasks into free working hours.

    Order: earliest due date first, then priority, then age. A task that cannot fit before its
    due date is reported as at-risk instead of being silently scheduled late.
    """
    now = now or timezone.now()
    profile = get_or_create_scheduling_profile(membership)
    horizon = now + timedelta(days=days)
    tasks = list(
        Task.objects.filter(
            assignee=membership, status__in=Task.OPEN_STATUSES, scheduled_event__isnull=True
        ).select_for_update()
    )
    far_future = now + timedelta(days=3650)
    tasks.sort(
        key=lambda task: (task.due_at or far_future, PRIORITY_RANK[task.priority], task.created_at)
    )
    planned: list[Interval] = []
    result = AutoPlanResult(scheduled=[], at_risk=[])
    for task in tasks:
        deadline = min(task.due_at, horizon) if task.due_at else horizon
        if deadline <= now:
            result.at_risk.append(task)
            continue
        block = find_free_block(
            profile=profile,
            minutes=task.estimated_minutes,
            not_before=now,
            not_after=deadline,
            extra_busy=planned,
        )
        if block is None:
            if task.due_at and task.due_at <= horizon:
                result.at_risk.append(task)
            continue
        event = CalendarEvent.objects.create(
            organization_id=membership.organization_id,
            owner=membership,
            created_by=user,
            title=f"Focus: {task.title}",
            kind=CalendarEvent.Kind.TASK_BLOCK,
            source=CalendarEvent.Source.AUTO_PLAN,
            start_at=block.start,
            end_at=block.end,
            matter=task.matter,
            client=task.client,
        )
        task.scheduled_event = event
        task.save(update_fields=["scheduled_event", "updated_at"])
        planned.append(block)
        result.scheduled.append(task)
    return result


# --- calendar feed ---------------------------------------------------------------------------


def calendar_feed(*, membership: OrganizationMembership, start: datetime, end: datetime) -> list:
    """The member's events plus court events and confirmed deadlines on matters they lead."""
    from apps.court_prep.models import CourtEvent, Deadline

    from .availability import COURT_EVENT_DURATION

    items: list[dict] = []
    for event in (
        CalendarEvent.objects.filter(owner=membership, start_at__lt=end, end_at__gt=start)
        .exclude(status=CalendarEvent.Status.CANCELLED)
        .select_related("matter", "client")
    ):
        items.append({"type": "event", "event": event})
    for court in CourtEvent.objects.filter(
        matter__lead_lawyer=membership,
        status=CourtEvent.Status.SCHEDULED,
        scheduled_at__gte=start - COURT_EVENT_DURATION,
        scheduled_at__lt=end,
    ).select_related("matter"):
        items.append(
            {"type": "court", "court": court, "end_at": court.scheduled_at + COURT_EVENT_DURATION}
        )
    for deadline in Deadline.objects.filter(
        matter__lead_lawyer=membership, is_confirmed=True, due_at__gte=start, due_at__lt=end
    ).select_related("matter"):
        items.append({"type": "deadline", "deadline": deadline})

    def starts(item: dict) -> datetime:
        if item["type"] == "event":
            return item["event"].start_at
        if item["type"] == "court":
            return item["court"].scheduled_at
        return item["deadline"].due_at

    return sorted(items, key=starts)


# --- public booking --------------------------------------------------------------------------


def host_membership_for(professional) -> OrganizationMembership | None:
    return OrganizationMembership.objects.filter(
        organization_id=professional.organization_id,
        user_id=professional.user_id,
        is_active=True,
    ).first()


@transaction.atomic
def book_consultation(
    *,
    professional,
    requested_by,
    start_at: datetime,
    location_type: str,
    name: str,
    phone: str = "",
    message: str = "",
    client_timezone: str = "",
    matter_jurisdiction: str = "",
    now: datetime | None = None,
) -> ConsultationBooking:
    from apps.professionals.services import create_directory_inquiry
    from apps.verification.services import require_verified

    require_verified(professional, "accept bookings")
    host = host_membership_for(professional)
    if host is None:
        raise ValidationError("This professional is not accepting bookings.")
    get_or_create_scheduling_profile(host)
    # Row lock serializes concurrent bookings for the same host: no double booking.
    profile = SchedulingProfile.objects.select_for_update().get(membership=host)
    if not profile.accepts_online_booking:
        raise ValidationError("This professional is not accepting online bookings.")
    if location_type not in profile.offered_locations:
        raise ValidationError("That meeting location is not offered.")
    if location_type == LocationType.PHONE and not phone.strip():
        raise ValidationError("A phone number is required for a phone consultation.")
    if requested_by.id == host.user_id:
        raise ValidationError("You cannot book a consultation with yourself.")
    start_at = start_at.astimezone(ZoneInfo("UTC")).replace(second=0, microsecond=0)
    local_day = start_at.astimezone(ZoneInfo(profile.timezone)).date()
    if start_at not in bookable_slots(profile, local_day, 1, now=now):
        raise ValidationError("That time is no longer available. Please pick another slot.")

    end_at = start_at + timedelta(minutes=profile.consultation_minutes)
    host_name = f"{host.user.first_name} {host.user.last_name}".strip() or host.user.email
    meeting = create_meeting(
        profile=profile, location_type=location_type, client_phone=phone, host_name=host_name
    )
    from apps.jurisdictions.models import Jurisdiction

    governing = (
        Jurisdiction.objects.filter(code=matter_jurisdiction.upper(), is_active=True).first()
        if matter_jurisdiction
        else None
    )
    inquiry = create_directory_inquiry(
        legal_professional=professional,
        requested_by=requested_by,
        name=name,
        phone=phone,
        message=message or "Consultation booked online.",
        notify=False,
        matter_jurisdiction=governing,
    )
    event = CalendarEvent.objects.create(
        organization_id=host.organization_id,
        owner=host,
        created_by=requested_by,
        title=f"Consultation: {name}",
        description=message,
        kind=CalendarEvent.Kind.CONSULTATION,
        source=CalendarEvent.Source.BOOKING,
        start_at=start_at,
        end_at=end_at,
        location_type=location_type,
        location_detail=meeting.location_detail,
    )
    booking = ConsultationBooking.objects.create(
        organization_id=host.organization_id,
        professional=professional,
        host=host,
        requested_by=requested_by,
        name=name,
        email=requested_by.email,
        phone=phone,
        message=message,
        start_at=start_at,
        end_at=end_at,
        client_timezone=client_timezone,
        location_type=location_type,
        location_detail=meeting.location_detail,
        meeting_url=meeting.join_url,
        event=event,
        inquiry=inquiry,
        matter_jurisdiction=governing,
    )
    _create_booking_tasks(booking=booking, needs_manual_link=meeting.needs_manual_link, now=now)

    client_language = language_for_user(requested_by)
    host_language = language_for_user(host.user)
    when_host = format_when(start_at, profile.timezone, host_language)
    location_label = LocationType(location_type).label  # in-app params; the UI translates
    transaction.on_commit(
        lambda: (
            send_email(
                key="booking.confirmed",
                user=requested_by,
                language=client_language,
                when=format_when(start_at, client_timezone or profile.timezone, client_language),
                minutes=profile.consultation_minutes,
                host=host_name,
                location=term(f"location.{location_type}", client_language),
                detail=meeting.location_detail,
            ),
            send_email(
                key="booking.new",
                user=host.user,
                language=host_language,
                when=when_host,
                name=name,
                contact=f"{requested_by.email}{', ' + phone if phone else ''}",
                location=term(f"location.{location_type}", host_language),
                message=message,
            ),
        )
    )
    from apps.notifications.services import notify_users

    booked = {"name": name, "when": when_host, "location": location_label}
    notify_users(
        user_ids=[host.user_id],
        organization_id=host.organization_id,
        kind="BOOKING_CREATED",
        params=booked,
        title=f"New consultation booked: {name}, {when_host}",
        link="/schedule",
        resource_type="consultation_booking",
        resource_id=booking.id,
    )
    record_audit_event(
        action="scheduling.consultation_booked",
        resource_type="consultation_booking",
        resource_id=booking.id,
        organization_id=host.organization_id,
        actor_id=requested_by.id,
        metadata={"location_type": location_type},
    )
    return booking


def _create_booking_tasks(*, booking: ConsultationBooking, needs_manual_link: bool, now=None):
    """The TODO list runs itself: every booking creates the work it implies."""
    now = now or timezone.now()

    def due(moment: datetime) -> datetime:
        return max(moment, now)

    specs = [
        (
            f"Run conflict check: {booking.name}",
            "Check the prospective client and any opposing parties against existing matters "
            "before the consultation.",
            Task.Priority.HIGH,
            due(booking.start_at - timedelta(days=1)),
            15,
        ),
        (
            f"Prepare for consultation: {booking.name}",
            f"Review the request and prepare questions.\n\nClient message: {booking.message}",
            Task.Priority.MEDIUM,
            due(booking.start_at - timedelta(hours=1)),
            20,
        ),
        (
            f"Follow up after consultation: {booking.name}",
            "Send a summary, engagement letter or fee proposal, and record the outcome.",
            Task.Priority.MEDIUM,
            booking.end_at + timedelta(days=1),
            20,
        ),
    ]
    if needs_manual_link:
        label = LocationType(booking.location_type).label
        specs.insert(
            0,
            (
                f"Send {label} link to {booking.name}",
                f"No standing {label} link is configured in your scheduling settings. Send "
                f"the joining link to {booking.email}, or add your link in Schedule settings so "
                "future bookings include it automatically.",
                Task.Priority.URGENT,
                due(booking.start_at - timedelta(hours=2)),
                5,
            ),
        )
    Task.objects.bulk_create(
        Task(
            organization_id=booking.organization_id,
            assignee=booking.host,
            created_by=booking.requested_by,
            title=title[:255],
            description=description,
            priority=priority,
            source=Task.Source.BOOKING,
            due_at=due_at,
            estimated_minutes=minutes,
            booking=booking,
        )
        for title, description, priority, due_at, minutes in specs
    )


@transaction.atomic
def cancel_booking(
    *, booking: ConsultationBooking, cancelled_by, reason: str = ""
) -> ConsultationBooking:
    if booking.status != ConsultationBooking.Status.CONFIRMED:
        raise ValidationError("Only a confirmed consultation can be cancelled.")
    booking.status = ConsultationBooking.Status.CANCELLED
    booking.cancelled_at = timezone.now()
    booking.cancellation_reason = reason[:500]
    booking.save(update_fields=["status", "cancelled_at", "cancellation_reason"])
    booking.event.status = CalendarEvent.Status.CANCELLED
    booking.event.save(update_fields=["status", "updated_at"])
    booking.tasks.filter(status__in=Task.OPEN_STATUSES).update(
        status=Task.Status.CANCELLED, updated_at=timezone.now()
    )
    by_client = cancelled_by.id == booking.requested_by_id
    other_user = booking.host.user if by_client else booking.requested_by
    other_address = booking.host.user.email if by_client else booking.email
    language = language_for_user(other_user)
    when = format_when(booking.start_at, booking.client_timezone or "UTC", language)
    transaction.on_commit(
        lambda: send_email(
            key="booking.cancelled",
            recipient=other_address,
            language=language,
            when=when,
            reason=reason,
        )
    )
    from apps.notifications.services import notify_users

    notify_users(
        user_ids=[booking.host.user_id if by_client else booking.requested_by_id],
        organization_id=booking.organization_id,
        kind="BOOKING_CANCELLED",
        params={"when": when},
        title=f"Consultation cancelled: {when}",
        body=reason[:500],
        link="/schedule" if by_client else "/portal",
        resource_type="consultation_booking",
        resource_id=booking.id,
    )
    record_audit_event(
        action="scheduling.consultation_cancelled",
        resource_type="consultation_booking",
        resource_id=booking.id,
        organization_id=booking.organization_id,
        actor_id=cancelled_by.id,
        metadata={"by_client": by_client},
    )
    return booking


def _ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def build_ics(booking: ConsultationBooking) -> str:
    """RFC 5545 invite so clients and lawyers can add the consultation to any calendar."""
    stamp = "%Y%m%dT%H%M%SZ"
    utc = ZoneInfo("UTC")
    host = booking.host.user
    status = "CANCELLED" if booking.status == ConsultationBooking.Status.CANCELLED else "CONFIRMED"
    summary = f"Consultation: {host.first_name} {host.last_name} / {booking.name}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//JusticeOS//Scheduling//EN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{booking.id}@justiceos",
        f"DTSTAMP:{booking.created_at.astimezone(utc).strftime(stamp)}",
        f"DTSTART:{booking.start_at.astimezone(utc).strftime(stamp)}",
        f"DTEND:{booking.end_at.astimezone(utc).strftime(stamp)}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape(booking.location_detail)}",
        f"LOCATION:{_ics_escape(booking.meeting_url or LocationType(booking.location_type).label)}",
        f"STATUS:{status}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"
