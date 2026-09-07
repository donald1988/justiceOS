from django.utils import timezone
from rest_framework import serializers

from .models import CourtEvent, CourtPreparationItem, Deadline


class CourtPreparationItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CourtPreparationItem
        fields = (
            "id",
            "item_type",
            "description",
            "document",
            "is_complete",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class CourtPreparationItemCreateSerializer(serializers.Serializer):
    item_type = serializers.ChoiceField(choices=CourtPreparationItem.ItemType.choices)
    description = serializers.CharField(max_length=500)
    document_id = serializers.UUIDField(required=False, allow_null=True)


class CourtEventSerializer(serializers.ModelSerializer):
    readiness_percentage = serializers.SerializerMethodField()

    class Meta:
        model = CourtEvent
        fields = (
            "id",
            "matter",
            "event_type",
            "status",
            "scheduled_at",
            "location",
            "notes",
            "readiness_percentage",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "created_at", "updated_at")

    def get_readiness_percentage(self, event: CourtEvent) -> int:
        return event.preparation.readiness_percentage


class CourtEventCreateSerializer(serializers.Serializer):
    event_type = serializers.ChoiceField(
        choices=CourtEvent.EventType.choices, default=CourtEvent.EventType.HEARING
    )
    scheduled_at = serializers.DateTimeField()
    location = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_scheduled_at(self, value):
        if value < timezone.now():
            raise serializers.ValidationError("Scheduled date cannot be in the past.")
        return value


class DeadlineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Deadline
        fields = (
            "id",
            "matter",
            "court_event",
            "title",
            "due_at",
            "source",
            "is_confirmed",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "source", "is_confirmed", "created_at", "updated_at")


class DeadlineCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    due_at = serializers.DateTimeField()
    source = serializers.ChoiceField(
        choices=Deadline.Source.choices, default=Deadline.Source.MANUAL
    )
    court_event_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_due_at(self, value):
        if value < timezone.now():
            raise serializers.ValidationError("Due date cannot be in the past.")
        return value


class DeadlineApprovalSerializer(serializers.Serializer):
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
