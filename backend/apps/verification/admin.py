"""Django admin for verification. Day-to-day review happens in the app's staff dashboard
(/staff/verification); admin is for rules and for looking things up."""

from django.contrib import admin

from .models import (
    CredentialCheck,
    FirmVerification,
    IdentityVerification,
    VerificationFlag,
    VerificationRule,
)


@admin.register(VerificationRule)
class VerificationRuleAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "registry_name",
        "requires_selfie",
        "requires_good_standing",
        "recheck_every_days",
    )
    search_fields = ("jurisdiction__code", "jurisdiction__display_name", "registry_name")
    autocomplete_fields = ("jurisdiction",)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Decisions go through the services (checklists, audit, re-evaluation), never raw edits."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(IdentityVerification)
class IdentityVerificationAdmin(ReadOnlyAdmin):
    list_display = ("user", "document_type", "issuing_country", "status", "submitted_at")
    list_filter = ("status", "document_type")
    search_fields = ("user__email", "legal_last_name")
    exclude = ("document_number_hash",)


@admin.register(CredentialCheck)
class CredentialCheckAdmin(ReadOnlyAdmin):
    list_display = ("credential", "outcome", "practicing_status", "authority", "checked_at")
    list_filter = ("outcome", "practicing_status", "method")


@admin.register(FirmVerification)
class FirmVerificationAdmin(ReadOnlyAdmin):
    list_display = ("legal_name", "organization", "registration_number", "status", "submitted_at")
    list_filter = ("status",)
    search_fields = ("legal_name", "registration_number", "organization__name")


@admin.register(VerificationFlag)
class VerificationFlagAdmin(ReadOnlyAdmin):
    list_display = ("kind", "severity", "user", "created_at", "resolved_at")
    list_filter = ("kind", "severity")
    search_fields = ("user__email",)
