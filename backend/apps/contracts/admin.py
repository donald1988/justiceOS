from django.contrib import admin

from .models import Contract, ContractEvent, ContractSigner, ContractTemplate


@admin.register(ContractTemplate)
class ContractTemplateAdmin(admin.ModelAdmin):
    """Templates without an organization are the JusticeOS starters every firm can copy."""

    list_display = ("name", "organization", "language", "is_active", "updated_at")
    list_filter = ("language", "is_active")
    search_fields = ("name", "organization__name")


class SignerInline(admin.TabularInline):
    model = ContractSigner
    extra = 0
    can_delete = False
    fields = ("role", "name", "email", "status", "signed_at", "ip_address")
    readonly_fields = fields


class EventInline(admin.TabularInline):
    model = ContractEvent
    extra = 0
    can_delete = False
    fields = ("created_at", "kind", "actor_name", "ip_address")
    readonly_fields = fields


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    """Read-only for staff: contracts change only through the signing flow."""

    list_display = ("title", "organization", "client", "status", "sent_at", "completed_at")
    list_filter = ("status",)
    search_fields = ("title", "organization__name", "client__display_name")
    readonly_fields = [field.name for field in Contract._meta.fields]
    inlines = (SignerInline, EventInline)

    def has_add_permission(self, request) -> bool:
        return False
