from rest_framework import serializers

from .models import (
    LegalProfessional,
    PracticeArea,
    ProfessionalCredential,
    ProfessionalPracticeArea,
    ProfessionalPreference,
    ProfessionalType,
)


class ProfessionalTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfessionalType
        fields = ("id", "code", "display_name", "category", "description")


class PracticeAreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = PracticeArea
        fields = ("id", "code", "display_name")


class ProfessionalPracticeAreaSerializer(serializers.ModelSerializer):
    practice_area = PracticeAreaSerializer(read_only=True)

    class Meta:
        model = ProfessionalPracticeArea
        fields = ("practice_area", "is_primary")


class ProfessionalCredentialSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfessionalCredential
        fields = (
            "id",
            "credential_type",
            "jurisdiction_label",
            "identifier",
            "issued_at",
            "expires_at",
            "is_verified",
        )


class ProfessionalPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfessionalPreference
        fields = (
            "default_view",
            "dashboard_layout",
            "ai_response_style",
            "default_matter_sort",
            "notification_preferences",
            "calendar_preferences",
            "court_reminder_preferences",
        )


class LegalProfessionalSerializer(serializers.ModelSerializer):
    professional_type = ProfessionalTypeSerializer(read_only=True)
    practice_areas = ProfessionalPracticeAreaSerializer(many=True, read_only=True)
    credentials = ProfessionalCredentialSerializer(many=True, read_only=True)
    preference = ProfessionalPreferenceSerializer(read_only=True)

    class Meta:
        model = LegalProfessional
        fields = (
            "id",
            "professional_type",
            "display_title",
            "bio",
            "years_of_experience",
            "preferred_language",
            "timezone",
            "default_jurisdiction",
            "onboarding_completed",
            "practice_areas",
            "credentials",
            "preference",
        )
        read_only_fields = ("id",)


class LegalProfessionalCreateSerializer(serializers.Serializer):
    professional_type_id = serializers.UUIDField()
    display_title = serializers.CharField(max_length=128, required=False, allow_blank=True)


class ProfessionalTypeChangeSerializer(serializers.Serializer):
    professional_type_id = serializers.UUIDField()


class PracticeAreaSelectionSerializer(serializers.Serializer):
    practice_area_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)
    primary_id = serializers.UUIDField(required=False, allow_null=True)
