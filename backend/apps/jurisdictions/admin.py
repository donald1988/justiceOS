"""Operator console for global expansion: opening a country is a launch_status change here."""

from django.contrib import admin
from django.db.models import Count

from .models import (
    AdministrativeDivision,
    City,
    Country,
    CountryWaitlistEntry,
    Jurisdiction,
    Language,
    LegalSystem,
)


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "english_name",
        "region",
        "legal_system",
        "default_language",
        "currency_code",
        "launch_status",
        "data_region",
        "licensing_scope",
        "waitlist_count",
    )
    list_filter = ("launch_status", "region", "legal_system", "data_region", "licensing_scope")
    list_editable = ("launch_status",)
    search_fields = ("code", "english_name", "native_name")
    filter_horizontal = ("official_languages",)
    readonly_fields = ("geography_summary",)

    @admin.display(description="Geography loaded")
    def geography_summary(self, country: Country) -> str:
        """What the hierarchy settings point at: divisions per level and cities. Load more with
        `manage.py import_geonames --country XX ...`."""
        if not country.pk:
            return "-"
        per_level = dict(
            AdministrativeDivision.objects.filter(country=country)
            .values_list("level")
            .annotate(total=Count("id"))
            .values_list("level", "total")
        )
        levels = ", ".join(
            f"{level}: {per_level.get(level, 0)}" for level in country.division_levels
        )
        unexpected = sorted(set(per_level) - set(country.division_levels))
        extra = f" (also loaded, not configured: {unexpected})" if unexpected else ""
        cities = City.objects.filter(country=country).count()
        return f"{levels or 'no division levels'}; cities: {cities}{extra}"

    @admin.display(description="Waitlist")
    def waitlist_count(self, country: Country) -> int:
        return country.waitlist.count()


@admin.register(Language)
class LanguageAdmin(admin.ModelAdmin):
    list_display = ("code", "english_name", "native_name", "direction", "is_ui_available")
    list_filter = ("is_ui_available", "direction")
    search_fields = ("code", "english_name", "native_name")


@admin.register(LegalSystem)
class LegalSystemAdmin(admin.ModelAdmin):
    list_display = ("code", "display_name")


@admin.register(Jurisdiction)
class JurisdictionAdmin(admin.ModelAdmin):
    list_display = ("code", "display_name", "country", "level", "parent", "is_active")
    list_filter = ("level", "country", "is_active")
    search_fields = ("code", "display_name")


@admin.register(CountryWaitlistEntry)
class CountryWaitlistEntryAdmin(admin.ModelAdmin):
    list_display = ("country", "email", "organization_name", "organization_type", "created_at")
    list_filter = ("country",)
    search_fields = ("email", "organization_name")


@admin.register(AdministrativeDivision)
class AdministrativeDivisionAdmin(admin.ModelAdmin):
    """States, provinces, regions, departments... `legal_jurisdiction` links a place to the law
    that applies there (e.g. the TX division to the US-TX jurisdiction)."""

    list_display = ("name", "code", "country", "level", "parent", "legal_jurisdiction", "is_active")
    list_filter = ("level", "is_active", "country")
    search_fields = ("name", "code", "country__code")
    raw_id_fields = ("parent", "legal_jurisdiction")


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "division", "population", "geonames_id", "is_active")
    list_filter = ("is_active", "country")
    search_fields = ("name", "ascii_name", "geonames_id")
    raw_id_fields = ("division",)
