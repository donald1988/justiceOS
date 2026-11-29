from rest_framework import serializers

from apps.jurisdictions.serializers import JurisdictionSerializer
from apps.jurisdictions.services import localized_name

from .models import (
    DirectoryInquiry,
    LegalProfessional,
    PracticeArea,
    ProfessionalCredential,
    ProfessionalPracticeArea,
    ProfessionalPreference,
    ProfessionalType,
)


class _LocalizedNameMixin:
    """`display_name` in the request's language (context["language"]), English fallback."""

    def get_display_name(self, obj) -> str:
        return localized_name(obj, self.context.get("language", "en"))


class ProfessionalTypeSerializer(_LocalizedNameMixin, serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    is_country_specific = serializers.SerializerMethodField()

    class Meta:
        model = ProfessionalType
        fields = ("id", "code", "display_name", "category", "description", "is_country_specific")

    def get_is_country_specific(self, professional_type: ProfessionalType) -> bool:
        # Uses prefetched relations when the view provides them.
        return bool(professional_type.legal_systems.all() or professional_type.countries.all())


class PracticeAreaSerializer(_LocalizedNameMixin, serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()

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
    default_jurisdiction = JurisdictionSerializer(read_only=True)
    spoken_languages = serializers.SlugRelatedField(many=True, read_only=True, slug_field="code")

    class Meta:
        model = LegalProfessional
        fields = (
            "id",
            "professional_type",
            "display_title",
            "bio",
            "years_of_experience",
            "preferred_language",
            "spoken_languages",
            "timezone",
            "default_jurisdiction",
            "onboarding_completed",
            "is_public_listed",
            "public_location",
            "practice_areas",
            "credentials",
            "preference",
        )
        read_only_fields = ("id",)


class LegalProfessionalCreateSerializer(serializers.Serializer):
    professional_type_id = serializers.UUIDField()
    display_title = serializers.CharField(max_length=128, required=False, allow_blank=True)
    preferred_language = serializers.CharField(max_length=8, required=False, allow_blank=True)
    spoken_languages = serializers.ListField(
        child=serializers.CharField(max_length=8), required=False, max_length=20
    )


class ProfessionalTypeChangeSerializer(serializers.Serializer):
    professional_type_id = serializers.UUIDField()


class PracticeAreaSelectionSerializer(serializers.Serializer):
    practice_area_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)
    primary_id = serializers.UUIDField(required=False, allow_null=True)


class ProfessionalProfileUpdateSerializer(serializers.Serializer):
    display_title = serializers.CharField(max_length=128, required=False, allow_blank=True)
    bio = serializers.CharField(required=False, allow_blank=True)
    years_of_experience = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    public_location = serializers.CharField(max_length=128, required=False, allow_blank=True)
    is_public_listed = serializers.BooleanField(required=False)
    default_jurisdiction_id = serializers.UUIDField(required=False, allow_null=True)
    preferred_language = serializers.CharField(max_length=8, required=False)
    spoken_languages = serializers.ListField(
        child=serializers.CharField(max_length=8), required=False, max_length=20
    )


class PublicProfessionalSerializer(serializers.ModelSerializer):
    organization_id = serializers.UUIDField(source="organization.id", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    professional_type_name = serializers.CharField(
        source="professional_type.display_name", read_only=True
    )
    professional_type_code = serializers.CharField(source="professional_type.code", read_only=True)
    jurisdiction_name = serializers.CharField(
        source="default_jurisdiction.display_name", default=None, read_only=True
    )
    jurisdiction_code = serializers.CharField(
        source="default_jurisdiction.code", default=None, read_only=True
    )
    practice_areas = serializers.SerializerMethodField()
    country = serializers.CharField(source="organization.country_id", default=None, read_only=True)
    spoken_languages = serializers.SlugRelatedField(many=True, read_only=True, slug_field="code")

    class Meta:
        model = LegalProfessional
        fields = (
            "id",
            "organization_id",
            "organization_name",
            "country",
            "spoken_languages",
            "professional_type_name",
            "professional_type_code",
            "jurisdiction_name",
            "jurisdiction_code",
            "display_title",
            "bio",
            "years_of_experience",
            "public_location",
            "practice_areas",
        )

    def get_practice_areas(self, profile: LegalProfessional) -> list[str]:
        return [link.practice_area.display_name for link in profile.practice_areas.all()]


class DirectoryInquiryCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    message = serializers.CharField(max_length=4000)


class DirectoryInquirySerializer(serializers.ModelSerializer):
    professional_name = serializers.SerializerMethodField()
    is_accepted = serializers.SerializerMethodField()
    can_accept = serializers.SerializerMethodField()

    class Meta:
        model = DirectoryInquiry
        fields = (
            "id",
            "professional_name",
            "name",
            "email",
            "phone",
            "message",
            "created_at",
            "is_accepted",
            "can_accept",
        )

    def get_professional_name(self, inquiry: DirectoryInquiry) -> str:
        user = inquiry.legal_professional.user
        return f"{user.first_name} {user.last_name}".strip() or user.email

    def get_is_accepted(self, inquiry: DirectoryInquiry) -> bool:
        return inquiry.client_id is not None

    def get_can_accept(self, inquiry: DirectoryInquiry) -> bool:
        return inquiry.client_id is None and inquiry.requested_by_id is not None
