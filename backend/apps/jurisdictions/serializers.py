from rest_framework import serializers

from .models import Country, Jurisdiction, Language, LegalSystem
from .services import localized_name


def default_first(languages, default_code: str | None) -> list[str]:
    """Language codes in catalog order, with the default language moved to the front."""
    codes = [language.code for language in languages]
    return sorted(codes, key=lambda code: code != default_code)


class JurisdictionSerializer(serializers.ModelSerializer):
    country = serializers.CharField(source="country_id", read_only=True, default=None)

    class Meta:
        model = Jurisdiction
        fields = ("id", "code", "display_name", "parent", "country", "level")


class LanguageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = ("code", "english_name", "native_name", "direction", "is_ui_available")


class LegalSystemSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = LegalSystem
        fields = ("code", "display_name")

    def get_display_name(self, system: LegalSystem) -> str:
        return localized_name(system, self.context.get("language", "en"))


class CountrySerializer(serializers.ModelSerializer):
    legal_system = LegalSystemSerializer(read_only=True)
    default_language = serializers.CharField(source="default_language_id", read_only=True)
    official_languages = serializers.SerializerMethodField()
    allows_workspaces = serializers.BooleanField(read_only=True)

    class Meta:
        model = Country
        fields = (
            "code",
            "english_name",
            "native_name",
            "region",
            "legal_system",
            "default_language",
            "official_languages",
            "currency_code",
            "calling_code",
            "default_timezone",
            "data_region",
            "launch_status",
            "allows_workspaces",
            "supranational_bodies",
            "professional_title",
            "bar_authority",
            "search_levels",
            "division_levels",
        )

    def get_official_languages(self, country: Country) -> list[str]:
        return default_first(country.official_languages.all(), country.default_language_id)


class WaitlistJoinSerializer(serializers.Serializer):
    country = serializers.CharField(max_length=2)
    email = serializers.EmailField()
    organization_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    organization_type = serializers.CharField(max_length=32, required=False, allow_blank=True)
    language = serializers.CharField(max_length=8, required=False, allow_blank=True)


class DivisionSerializer(serializers.Serializer):
    """Localized place below country level (`context["language"]`)."""

    id = serializers.UUIDField()
    code = serializers.CharField()
    level = serializers.CharField()
    name = serializers.SerializerMethodField()
    parent_id = serializers.UUIDField(allow_null=True)

    def get_name(self, division) -> str:
        from .geography import localized

        return localized(division, self.context.get("language", "en"))


class CitySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    country = serializers.CharField(source="country_id")
    name = serializers.SerializerMethodField()
    division_id = serializers.UUIDField(allow_null=True)
    path = serializers.SerializerMethodField()
    population = serializers.IntegerField(allow_null=True)

    def get_name(self, city) -> str:
        from .geography import localized

        return localized(city, self.context.get("language", "en"))

    def get_path(self, city) -> list[dict]:
        """Containing divisions, outermost first — lets the UI label "Lyon, Rhône" and restore
        a picker from a saved city without extra requests."""
        from .geography import city_path, localized

        language = self.context.get("language", "en")
        return [
            {"id": str(d.id), "code": d.code, "level": d.level, "name": localized(d, language)}
            for d in city_path(city)
        ]
