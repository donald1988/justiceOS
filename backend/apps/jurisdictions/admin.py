"""Operator console for global expansion: opening a country is a launch_status change here."""

from django.contrib import admin

from .models import Country, CountryWaitlistEntry, Jurisdiction, Language, LegalSystem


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
        "waitlist_count",
    )
    list_filter = ("launch_status", "region", "legal_system", "data_region")
    list_editable = ("launch_status",)
    search_fields = ("code", "english_name", "native_name")
    filter_horizontal = ("official_languages",)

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
