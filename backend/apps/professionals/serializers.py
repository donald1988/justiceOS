from rest_framework import serializers

from apps.jurisdictions.models import Jurisdiction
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
    """`display_name` in the request's language (context["language"]), English fallback.
    For practice areas, a country's local term wins when context has "country" and
    "terminology" (see services.area_terminology)."""

    def get_display_name(self, obj) -> str:
        language = self.context.get("language", "en")
        if isinstance(obj, PracticeArea) and "terminology" in self.context:
            from .services import area_name

            return area_name(
                obj,
                language=language,
                country_code=self.context.get("country"),
                terminology=self.context["terminology"],
            )
        return localized_name(obj, language)

    def get_generic_name(self, obj) -> str:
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
    generic_name = serializers.SerializerMethodField()

    class Meta:
        model = PracticeArea
        fields = ("id", "code", "display_name", "generic_name")


class ServiceGuideSerializer(_LocalizedNameMixin, serializers.ModelSerializer):
    """Public Legal Services page: general guide content, localized when a translation exists.
    `listed_professionals` comes from the view's annotation."""

    display_name = serializers.SerializerMethodField()
    generic_name = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()
    typical_matters = serializers.SerializerMethodField()
    preparation_checklist = serializers.SerializerMethodField()
    listed_professionals = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = PracticeArea
        fields = (
            "id",
            "code",
            "display_name",
            "generic_name",
            "summary",
            "typical_matters",
            "preparation_checklist",
            "listed_professionals",
        )

    def _guide(self, area: PracticeArea, key: str):
        language = self.context.get("language", "en")
        translated = (area.guide_translations or {}).get(language, {}).get(key)
        return translated or getattr(area, key)

    def get_summary(self, area: PracticeArea) -> str:
        return self._guide(area, "summary")

    def get_typical_matters(self, area: PracticeArea) -> list[str]:
        return list(self._guide(area, "typical_matters") or [])

    def get_preparation_checklist(self, area: PracticeArea) -> list[str]:
        return list(self._guide(area, "preparation_checklist") or [])


class ProfessionalPracticeAreaSerializer(serializers.ModelSerializer):
    practice_area = PracticeAreaSerializer(read_only=True)

    class Meta:
        model = ProfessionalPracticeArea
        fields = ("practice_area", "is_primary")


class ProfessionalCredentialSerializer(serializers.ModelSerializer):
    """Owner view: review fields are visible but never writable through the API."""

    jurisdiction_code = serializers.CharField(
        source="jurisdiction.code", default=None, read_only=True
    )

    class Meta:
        model = ProfessionalCredential
        fields = (
            "id",
            "credential_type",
            "jurisdiction_code",
            "jurisdiction_label",
            "issuing_authority",
            "identifier",
            "issued_at",
            "expires_at",
            "status",
            "is_verified",
            "verified_at",
            "review_note",
            "created_at",
        )
        read_only_fields = fields


class ProfessionalCredentialCreateSerializer(serializers.Serializer):
    credential_type = serializers.ChoiceField(choices=ProfessionalCredential.CredentialType.choices)
    jurisdiction_code = serializers.CharField(max_length=32, required=False, allow_blank=True)
    jurisdiction_label = serializers.CharField(max_length=128, required=False, allow_blank=True)
    issuing_authority = serializers.CharField(max_length=255, required=False, allow_blank=True)
    identifier = serializers.CharField(max_length=128)
    issued_at = serializers.DateField(required=False, allow_null=True)
    expires_at = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        issued, expires = attrs.get("issued_at"), attrs.get("expires_at")
        if issued and expires and expires < issued:
            raise serializers.ValidationError("The expiry date is before the issue date.")
        code = attrs.pop("jurisdiction_code", "")
        if code:
            jurisdiction = Jurisdiction.objects.filter(code=code, is_active=True).first()
            if jurisdiction is None:
                raise serializers.ValidationError({"jurisdiction_code": "Unknown jurisdiction."})
            attrs["jurisdiction"] = jurisdiction
            attrs.setdefault("jurisdiction_label", jurisdiction.display_name)
        if not attrs.get("jurisdiction_label"):
            raise serializers.ValidationError(
                {"jurisdiction_label": "Say where this credential lets you practise."}
            )
        return attrs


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
    city = serializers.SerializerMethodField()
    offices = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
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
            "city",
            "offices",
            "practice_areas",
            "credentials",
            "preference",
        )
        read_only_fields = ("id",)

    def get_city(self, profile) -> dict | None:
        return _city_payload(profile.city, self.context.get("language", "en"))


def _city_payload(city, language: str) -> dict | None:
    if city is None:
        return None
    from apps.jurisdictions.geography import city_path, localized

    path = city_path(city)
    return {
        "id": str(city.id),
        "name": localized(city, language),
        "country": city.country_id,
        "path": [
            {"id": str(d.id), "code": d.code, "level": d.level, "name": localized(d, language)}
            for d in path
        ],
    }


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
    city_id = serializers.UUIDField(required=False, allow_null=True)
    office_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=50)
    preferred_language = serializers.CharField(max_length=8, required=False)
    spoken_languages = serializers.ListField(
        child=serializers.CharField(max_length=8), required=False, max_length=20
    )


class PublicProfessionalSerializer(serializers.ModelSerializer):
    organization_id = serializers.UUIDField(source="organization.id", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    organization_is_firm = serializers.SerializerMethodField()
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
    professional_name = serializers.SerializerMethodField()
    is_verified = serializers.SerializerMethodField()
    verified_credentials = serializers.SerializerMethodField()
    accepts_online_booking = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    offices = serializers.SerializerMethodField()
    service_areas = serializers.SerializerMethodField()
    is_local = serializers.SerializerMethodField()
    offers_virtual = serializers.SerializerMethodField()

    class Meta:
        model = LegalProfessional
        fields = (
            "id",
            "professional_name",
            "organization_id",
            "organization_name",
            "organization_is_firm",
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
            "city",
            "offices",
            "service_areas",
            "is_local",
            "offers_virtual",
            "is_verified",
            "verified_credentials",
            "accepts_online_booking",
        )

    def get_city(self, profile: LegalProfessional) -> dict | None:
        return _city_payload(profile.city, self.context.get("language", "en"))

    def get_professional_name(self, profile: LegalProfessional) -> str:
        # Name only — the account email is never part of the public listing.
        return f"{profile.user.first_name} {profile.user.last_name}".strip()

    def _verified(self, profile: LegalProfessional) -> list:
        # Populated by the directory view's Prefetch(to_attr=...); [] if absent.
        return getattr(profile, "verified_credential_list", [])

    def get_is_verified(self, profile: LegalProfessional) -> bool:
        return bool(self._verified(profile))

    def get_verified_credentials(self, profile: LegalProfessional) -> list[dict]:
        return [
            {
                "credential_type": credential.credential_type,
                "credential_type_label": credential.get_credential_type_display(),
                "jurisdiction_label": credential.jurisdiction_label,
            }
            for credential in self._verified(profile)
        ]

    def get_offices(self, profile: LegalProfessional) -> list[dict]:
        offices = getattr(profile, "public_offices", None)
        if offices is None:
            offices = [office for office in profile.offices.all() if office.is_public]
        return PublicOfficeSerializer(offices, many=True, context=self.context).data

    def get_service_areas(self, profile: LegalProfessional) -> list[dict]:
        return ServiceAreaSerializer(
            profile.service_areas.all(), many=True, context=self.context
        ).data

    def get_is_local(self, profile: LegalProfessional) -> bool:
        return bool(getattr(profile, "is_local", True))

    def get_offers_virtual(self, profile: LegalProfessional) -> bool:
        return bool(getattr(profile, "offers_virtual_booking", False)) or bool(
            getattr(profile, "has_remote_area", False)
        )

    def get_accepts_online_booking(self, profile: LegalProfessional) -> bool:
        return bool(getattr(profile, "accepts_online_booking", False))

    def get_practice_areas(self, profile: LegalProfessional) -> list[str]:
        """Names as used in the professional's country and the reader's language."""
        from .services import area_name

        language = self.context.get("language", "en")
        terminology = self.context.get("terminology", {})
        return [
            area_name(
                link.practice_area,
                language=language,
                country_code=profile.organization.country_id,
                terminology=terminology,
            )
            for link in profile.practice_areas.all()
        ]

    def get_organization_is_firm(self, professional) -> bool:
        """A firm page exists only for firms, not for individual practices."""
        return professional.organization.organization_type != "INDIVIDUAL"


class DirectoryInquiryCreateSerializer(serializers.Serializer):
    """Guided intake. The notice acknowledgement is required: the prospect confirms they read
    that sending a request does not create a lawyer–client relationship and that they should
    not send confidential details until the professional confirms they can act."""

    name = serializers.CharField(max_length=255)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    message = serializers.CharField(max_length=4000)
    practice_area = serializers.SlugRelatedField(
        slug_field="code",
        queryset=PracticeArea.objects.filter(is_active=True),
        required=False,
        allow_null=True,
        default=None,
    )
    urgency = serializers.ChoiceField(
        choices=DirectoryInquiry.Urgency.choices, required=False, allow_blank=True, default=""
    )
    known_deadline = serializers.DateField(required=False, allow_null=True, default=None)
    other_parties = serializers.ListField(
        child=serializers.CharField(max_length=255, allow_blank=True),
        required=False,
        max_length=10,
        default=list,
    )
    notice_acknowledged = serializers.BooleanField()
    matter_jurisdiction = serializers.SlugRelatedField(
        slug_field="code",
        queryset=Jurisdiction.objects.filter(is_active=True),
        required=False,
        allow_null=True,
        default=None,
    )
    answers = serializers.DictField(required=False, default=dict)

    def validate_notice_acknowledged(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Please confirm you have read the notice.")
        return value


class DirectoryInquiryAcceptSerializer(serializers.Serializer):
    conflicts_reviewed = serializers.BooleanField(required=False, default=False)


class DirectoryInquirySerializer(serializers.ModelSerializer):
    professional_name = serializers.SerializerMethodField()
    is_accepted = serializers.SerializerMethodField()
    can_accept = serializers.SerializerMethodField()
    can_decline = serializers.SerializerMethodField()
    practice_area_name = serializers.CharField(
        source="practice_area.display_name", default=None, read_only=True
    )
    matter_jurisdiction_name = serializers.CharField(
        source="matter_jurisdiction.display_name", default=None, read_only=True
    )
    intake_answers = serializers.SerializerMethodField()

    def get_intake_answers(self, inquiry) -> list[dict]:
        from .intake import answers_for_display

        return answers_for_display(
            inquiry.intake_template, inquiry.intake_answers, self.context.get("language", "en")
        )

    class Meta:
        model = DirectoryInquiry
        fields = (
            "id",
            "professional_name",
            "name",
            "email",
            "phone",
            "message",
            "practice_area_name",
            "urgency",
            "known_deadline",
            "other_parties",
            "notice_acknowledged_at",
            "matter_jurisdiction_name",
            "intake_answers",
            "ai_triage",
            "status",
            "decided_at",
            "created_at",
            "is_accepted",
            "can_accept",
            "can_decline",
        )

    def get_professional_name(self, inquiry: DirectoryInquiry) -> str:
        user = inquiry.legal_professional.user
        return f"{user.first_name} {user.last_name}".strip() or user.email

    def get_is_accepted(self, inquiry: DirectoryInquiry) -> bool:
        return inquiry.status == DirectoryInquiry.Status.ACCEPTED or inquiry.client_id is not None

    def get_can_accept(self, inquiry: DirectoryInquiry) -> bool:
        return inquiry.status == DirectoryInquiry.Status.NEW and inquiry.requested_by_id is not None

    def get_can_decline(self, inquiry: DirectoryInquiry) -> bool:
        return inquiry.status == DirectoryInquiry.Status.NEW


class DirectoryInquiryDeclineSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


# --- offices, service areas, firms ------------------------------------------------------------


class PublicOfficeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    city = serializers.SerializerMethodField()
    address = serializers.CharField()
    postal_code = serializers.CharField()
    phone = serializers.CharField()
    is_primary = serializers.BooleanField()
    offers_in_person = serializers.BooleanField()

    def get_city(self, office) -> dict | None:
        return _city_payload(office.city, self.context.get("language", "en"))


class OfficeSerializer(PublicOfficeSerializer):
    is_public = serializers.BooleanField()


class OfficeWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=128, required=False, allow_blank=True)
    city_id = serializers.UUIDField(required=False)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    postal_code = serializers.CharField(max_length=16, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    is_primary = serializers.BooleanField(required=False)
    offers_in_person = serializers.BooleanField(required=False)
    is_public = serializers.BooleanField(required=False)


class ServiceAreaSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    country = serializers.CharField(source="country_id")
    division = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    remote = serializers.BooleanField()

    def get_division(self, area) -> dict | None:
        if area.division is None:
            return None
        from apps.jurisdictions.geography import localized

        return {
            "id": str(area.division_id),
            "code": area.division.code,
            "level": area.division.level,
            "name": localized(area.division, self.context.get("language", "en")),
        }

    def get_city(self, area) -> dict | None:
        return _city_payload(area.city, self.context.get("language", "en"))


class ServiceAreaWriteSerializer(serializers.Serializer):
    country = serializers.CharField(max_length=2)
    division_id = serializers.UUIDField(required=False, allow_null=True)
    city_id = serializers.UUIDField(required=False, allow_null=True)
    remote = serializers.BooleanField(required=False, default=False)


class FirmProfileSerializer(serializers.Serializer):
    public_description = serializers.CharField(max_length=4000, required=False, allow_blank=True)
    website = serializers.URLField(max_length=200, required=False, allow_blank=True)


class FirmSerializer(serializers.Serializer):
    """Public firm card. `extras` (per-firm aggregates from listed professionals only) is
    computed by the view for the current page."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    organization_type = serializers.CharField()
    country = serializers.CharField(source="country_id", allow_null=True)
    public_description = serializers.CharField()
    website = serializers.CharField()
    offices = serializers.SerializerMethodField()
    team_count = serializers.SerializerMethodField()
    practice_areas = serializers.SerializerMethodField()
    languages = serializers.SerializerMethodField()
    verified_professionals = serializers.SerializerMethodField()
    accepts_online_booking = serializers.SerializerMethodField()

    def _extras(self, firm) -> dict:
        return self.context.get("extras", {}).get(firm.id, {})

    def get_offices(self, firm) -> list[dict]:
        return PublicOfficeSerializer(
            getattr(firm, "public_offices", []), many=True, context=self.context
        ).data

    def get_team_count(self, firm) -> int:
        return getattr(firm, "team_count", None) or self._extras(firm).get("team_count", 0)

    def get_practice_areas(self, firm) -> list[str]:
        return self._extras(firm).get("practice_areas", [])

    def get_languages(self, firm) -> list[str]:
        working = [language.code for language in firm.working_languages.all()]
        return list(dict.fromkeys(working + self._extras(firm).get("languages", [])))

    def get_verified_professionals(self, firm) -> int:
        return self._extras(firm).get("verified", 0)

    def get_accepts_online_booking(self, firm) -> bool:
        return self._extras(firm).get("bookable", False)


class MatchRequestSerializer(serializers.Serializer):
    country = serializers.CharField(max_length=2)
    matter_jurisdiction = serializers.CharField(max_length=16)
    city_id = serializers.UUIDField(required=False, allow_null=True)
    practice_area = serializers.CharField(max_length=64, required=False, allow_blank=True)
    description = serializers.CharField(
        max_length=2000, required=False, allow_blank=True, default=""
    )
    language = serializers.CharField(max_length=8, required=False, allow_blank=True, default="")
    consultation = serializers.ChoiceField(
        choices=["", "in_person", "virtual"], required=False, default=""
    )
    other_parties = serializers.ListField(
        child=serializers.CharField(max_length=255), required=False, max_length=10, default=list
    )
