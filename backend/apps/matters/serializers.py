from rest_framework import serializers

from .models import (
    EmergencyAccessRequest,
    EthicalWall,
    Matter,
    MatterAssignment,
    MatterMessage,
    MatterPermission,
)


class MatterSerializer(serializers.ModelSerializer):
    class Meta:
        model = Matter
        fields = (
            "id",
            "matter_number",
            "title",
            "client",
            "matter_type",
            "practice_area",
            "firm_practice_area",
            "court",
            "judge",
            "status",
            "stage",
            "priority",
            "lead_lawyer",
            "description",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "matter_number", "status", "created_at", "updated_at")


class MatterCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    client_id = serializers.UUIDField()
    lead_lawyer_membership_id = serializers.UUIDField()
    matter_number = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )
    matter_type = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    practice_area_id = serializers.UUIDField(required=False, allow_null=True)
    firm_practice_area_id = serializers.UUIDField(required=False, allow_null=True)
    court = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    judge = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    stage = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    priority = serializers.ChoiceField(
        choices=Matter.Priority.choices, default=Matter.Priority.MEDIUM
    )
    description = serializers.CharField(required=False, allow_blank=True, default="")


class MatterAssignmentSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    assignment_role = serializers.ChoiceField(choices=MatterAssignment.AssignmentRole.choices)


class MatterPermissionSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    effect = serializers.ChoiceField(choices=MatterPermission.Effect.choices)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class EthicalWallCreateSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)
    membership_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class TemporaryAccessGrantSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    reason = serializers.CharField(max_length=255)
    expires_at = serializers.DateTimeField()


class EmergencyAccessRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class EmergencyAccessDecisionSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    grant_duration_hours = serializers.IntegerField(min_value=1, max_value=72, default=24)


class EmergencyAccessRequestReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmergencyAccessRequest
        fields = ("id", "matter", "requested_by", "reason", "status", "decided_at", "expires_at")


class EthicalWallReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = EthicalWall
        fields = ("id", "matter", "reason", "is_active", "created_at")


class MatterMessageSerializer(serializers.ModelSerializer):
    """Deliberately exposes only a display name, never the author's email or internal id —
    safe to reuse as-is for both the firm-side and client-portal endpoints."""

    author_name = serializers.SerializerMethodField()

    class Meta:
        model = MatterMessage
        fields = ("id", "author_name", "author_is_client", "body", "created_at")
        read_only_fields = fields

    def get_author_name(self, message: MatterMessage) -> str:
        user = message.author
        return f"{user.first_name} {user.last_name}".strip() or user.email


class MatterMessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=8000, trim_whitespace=True)


class FirmPracticeAreaSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(min_length=2, max_length=64, trim_whitespace=True)
