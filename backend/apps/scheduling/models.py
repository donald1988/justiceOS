"""Time management for legal professionals: tasks, calendar, availability, consultation booking.

Everything is owned by an `OrganizationMembership` (not a LegalProfessional) so paralegals and
assistants without a public profile get tasks and calendars too. Public booking resolves a
directory listing to its membership.
"""

import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.common.tenancy import TenantQuerySet
from apps.organizations.models import Organization, OrganizationMembership


class LocationType(models.TextChoices):
    TEAMS = "TEAMS", "Microsoft Teams"
    ZOOM = "ZOOM", "Zoom"
    GOOGLE_MEET = "GOOGLE_MEET", "Google Meet"
    PHONE = "PHONE", "Phone call"
    IN_PERSON = "IN_PERSON", "In person"
    OTHER = "OTHER", "Other"


BOOKABLE_LOCATIONS = [
    LocationType.TEAMS,
    LocationType.ZOOM,
    LocationType.GOOGLE_MEET,
    LocationType.PHONE,
    LocationType.IN_PERSON,
]


def default_offered_locations() -> list[str]:
    return [
        LocationType.ZOOM,
        LocationType.TEAMS,
        LocationType.GOOGLE_MEET,
        LocationType.PHONE,
    ]


class SchedulingProfile(models.Model):
    """Per-member booking rules and meeting-room links."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.OneToOneField(
        OrganizationMembership, on_delete=models.CASCADE, related_name="scheduling_profile"
    )
    timezone = models.CharField(max_length=64)
    accepts_online_booking = models.BooleanField(
        default=False, help_text="Opt-in: let directory visitors book free slots directly."
    )
    consultation_minutes = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(15), MaxValueValidator(240)]
    )
    buffer_minutes = models.PositiveSmallIntegerField(
        default=10, validators=[MaxValueValidator(120)], help_text="Kept free around meetings."
    )
    minimum_notice_hours = models.PositiveSmallIntegerField(
        default=24, validators=[MaxValueValidator(24 * 14)]
    )
    booking_window_days = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1), MaxValueValidator(180)]
    )
    daily_booking_limit = models.PositiveSmallIntegerField(
        default=6, validators=[MinValueValidator(1), MaxValueValidator(24)]
    )
    slot_step_minutes = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(5), MaxValueValidator(120)]
    )
    offered_locations = models.JSONField(default=default_offered_locations)
    teams_link = models.URLField(max_length=500, blank=True)
    zoom_link = models.URLField(max_length=500, blank=True)
    google_meet_link = models.URLField(max_length=500, blank=True)
    office_address = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Scheduling for {self.membership_id}"


class AvailabilityWindow(models.Model):
    """Weekly working hours in the profile's timezone. Weekday: Monday = 0."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    profile = models.ForeignKey(SchedulingProfile, on_delete=models.CASCADE, related_name="windows")
    weekday = models.PositiveSmallIntegerField(validators=[MaxValueValidator(6)])
    start_time = models.TimeField()
    end_time = models.TimeField()
    allow_bookings = models.BooleanField(
        default=True, help_text="False = working time for tasks only, never offered to clients."
    )

    class Meta:
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="availability_window_ends_after_start",
            )
        ]


class CalendarEvent(models.Model):
    class Kind(models.TextChoices):
        CONSULTATION = "CONSULTATION", "Client consultation"
        MEETING = "MEETING", "Meeting"
        COURT = "COURT", "Court appearance"
        TASK_BLOCK = "TASK_BLOCK", "Focus time for a task"
        PERSONAL = "PERSONAL", "Personal / out of office"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmed"
        TENTATIVE = "TENTATIVE", "Tentative"
        CANCELLED = "CANCELLED", "Cancelled"

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        BOOKING = "BOOKING", "Online booking"
        AUTO_PLAN = "AUTO_PLAN", "Auto-planned"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="calendar_events"
    )
    owner = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="calendar_events"
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.MEETING)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.CONFIRMED)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    blocks_time = models.BooleanField(
        default=True, help_text="False = shown on the calendar but still bookable (e.g. FYI)."
    )
    location_type = models.CharField(max_length=16, choices=LocationType.choices, blank=True)
    location_detail = models.CharField(max_length=500, blank=True)
    matter = models.ForeignKey(
        "matters.Matter",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
    )
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        ordering = ["start_at"]
        indexes = [models.Index(fields=["owner", "start_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_at__gt=models.F("start_at")),
                name="calendar_event_ends_after_start",
            )
        ]

    def __str__(self) -> str:
        return self.title


class Task(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    class Status(models.TextChoices):
        TODO = "TODO", "To do"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        WAITING = "WAITING", "Waiting on someone"
        DONE = "DONE", "Done"
        CANCELLED = "CANCELLED", "Cancelled"

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        BOOKING = "BOOKING", "Consultation booking"
        DEADLINE = "DEADLINE", "Matter deadline"

    OPEN_STATUSES = (Status.TODO, Status.IN_PROGRESS, Status.WAITING)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="tasks")
    assignee = models.ForeignKey(
        OrganizationMembership, on_delete=models.CASCADE, related_name="assigned_tasks"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_tasks"
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.TODO)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    due_at = models.DateTimeField(null=True, blank=True)
    estimated_minutes = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(5), MaxValueValidator(8 * 60)]
    )
    matter = models.ForeignKey(
        "matters.Matter", on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks"
    )
    client = models.ForeignKey(
        "clients.Client", on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks"
    )
    booking = models.ForeignKey(
        "scheduling.ConsultationBooking",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    scheduled_event = models.OneToOneField(
        CalendarEvent, on_delete=models.SET_NULL, null=True, blank=True, related_name="task"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        ordering = ["status", "due_at", "-created_at"]
        indexes = [models.Index(fields=["assignee", "status", "due_at"])]

    def __str__(self) -> str:
        return self.title


class ConsultationBooking(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmed"
        CANCELLED = "CANCELLED", "Cancelled"
        COMPLETED = "COMPLETED", "Completed"
        NO_SHOW = "NO_SHOW", "No-show"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="consultation_bookings"
    )
    professional = models.ForeignKey(
        "professionals.LegalProfessional", on_delete=models.PROTECT, related_name="bookings"
    )
    host = models.ForeignKey(
        OrganizationMembership, on_delete=models.PROTECT, related_name="hosted_bookings"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="consultation_bookings"
    )
    name = models.CharField(max_length=255)
    email = models.EmailField()
    phone = models.CharField(max_length=32, blank=True)
    message = models.TextField(blank=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    client_timezone = models.CharField(max_length=64, blank=True)
    matter_jurisdiction = models.ForeignKey(
        "jurisdictions.Jurisdiction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    location_type = models.CharField(max_length=16, choices=LocationType.choices)
    location_detail = models.CharField(max_length=500, blank=True)
    meeting_url = models.URLField(max_length=500, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.CONFIRMED)
    event = models.OneToOneField(CalendarEvent, on_delete=models.PROTECT, related_name="booking")
    inquiry = models.OneToOneField(
        "professionals.DirectoryInquiry",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="booking",
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantQuerySet.as_manager()

    class Meta:
        ordering = ["start_at"]
        indexes = [models.Index(fields=["host", "start_at"])]
