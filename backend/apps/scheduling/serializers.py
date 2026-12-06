from rest_framework import serializers

from .models import (
    BOOKABLE_LOCATIONS,
    AvailabilityWindow,
    CalendarEvent,
    ConsultationBooking,
    LocationType,
    SchedulingProfile,
    Task,
)


class AvailabilityWindowSerializer(serializers.ModelSerializer):
    class Meta:
        model = AvailabilityWindow
        fields = ("weekday", "start_time", "end_time", "allow_bookings")


class SchedulingProfileSerializer(serializers.ModelSerializer):
    windows = AvailabilityWindowSerializer(many=True, required=False)
    offered_locations = serializers.ListField(
        child=serializers.ChoiceField(choices=BOOKABLE_LOCATIONS), required=False
    )

    class Meta:
        model = SchedulingProfile
        fields = (
            "timezone",
            "accepts_online_booking",
            "consultation_minutes",
            "buffer_minutes",
            "minimum_notice_hours",
            "booking_window_days",
            "daily_booking_limit",
            "slot_step_minutes",
            "offered_locations",
            "teams_link",
            "zoom_link",
            "google_meet_link",
            "office_address",
            "windows",
        )


class CalendarEventSerializer(serializers.ModelSerializer):
    matter_title = serializers.CharField(source="matter.title", default=None, read_only=True)
    client_name = serializers.CharField(source="client.display_name", default=None, read_only=True)
    task_id = serializers.SerializerMethodField()
    booking_id = serializers.SerializerMethodField()

    class Meta:
        model = CalendarEvent
        fields = (
            "id",
            "title",
            "description",
            "kind",
            "status",
            "source",
            "start_at",
            "end_at",
            "blocks_time",
            "location_type",
            "location_detail",
            "matter",
            "matter_title",
            "client",
            "client_name",
            "task_id",
            "booking_id",
        )
        read_only_fields = ("id", "source")

    def get_task_id(self, event: CalendarEvent):
        task = getattr(event, "task", None)
        return task.id if task else None

    def get_booking_id(self, event: CalendarEvent):
        booking = getattr(event, "booking", None)
        return booking.id if booking else None


class CalendarEventWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True)
    kind = serializers.ChoiceField(choices=CalendarEvent.Kind.choices, required=False)
    status = serializers.ChoiceField(choices=CalendarEvent.Status.choices, required=False)
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    blocks_time = serializers.BooleanField(required=False)
    location_type = serializers.ChoiceField(
        choices=LocationType.choices, required=False, allow_blank=True
    )
    location_detail = serializers.CharField(max_length=500, required=False, allow_blank=True)
    matter_id = serializers.UUIDField(required=False, allow_null=True)
    client_id = serializers.UUIDField(required=False, allow_null=True)


class TaskSerializer(serializers.ModelSerializer):
    assignee_name = serializers.SerializerMethodField()
    matter_title = serializers.CharField(source="matter.title", default=None, read_only=True)
    client_name = serializers.CharField(source="client.display_name", default=None, read_only=True)
    scheduled_start = serializers.DateTimeField(
        source="scheduled_event.start_at", default=None, read_only=True
    )
    scheduled_end = serializers.DateTimeField(
        source="scheduled_event.end_at", default=None, read_only=True
    )

    class Meta:
        model = Task
        fields = (
            "id",
            "title",
            "description",
            "priority",
            "status",
            "source",
            "due_at",
            "estimated_minutes",
            "assignee",
            "assignee_name",
            "matter",
            "matter_title",
            "client",
            "client_name",
            "booking",
            "scheduled_start",
            "scheduled_end",
            "completed_at",
            "created_at",
        )

    def get_assignee_name(self, task: Task) -> str:
        user = task.assignee.user
        return f"{user.first_name} {user.last_name}".strip() or user.email


class TaskWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    status = serializers.ChoiceField(choices=Task.Status.choices, required=False)
    due_at = serializers.DateTimeField(required=False, allow_null=True)
    estimated_minutes = serializers.IntegerField(required=False, min_value=5, max_value=480)
    assignee_id = serializers.UUIDField(required=False)
    matter_id = serializers.UUIDField(required=False, allow_null=True)
    client_id = serializers.UUIDField(required=False, allow_null=True)


class AutoPlanSerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=14, default=5)


class BookingCreateSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()
    location_type = serializers.ChoiceField(choices=BOOKABLE_LOCATIONS)
    name = serializers.CharField(max_length=255)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    message = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")
    client_timezone = serializers.CharField(
        max_length=64, required=False, allow_blank=True, default=""
    )
    matter_jurisdiction = serializers.CharField(
        max_length=16, required=False, allow_blank=True, default=""
    )


class BookingSerializer(serializers.ModelSerializer):
    professional_name = serializers.SerializerMethodField()
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = ConsultationBooking
        fields = (
            "id",
            "professional",
            "professional_name",
            "organization_name",
            "name",
            "email",
            "phone",
            "message",
            "start_at",
            "end_at",
            "client_timezone",
            "location_type",
            "location_detail",
            "meeting_url",
            "status",
            "cancelled_at",
            "created_at",
        )

    def get_professional_name(self, booking: ConsultationBooking) -> str:
        user = booking.host.user
        return f"{user.first_name} {user.last_name}".strip() or booking.organization.name


class BookingCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
