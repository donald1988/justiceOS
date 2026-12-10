from django.contrib import admin, messages

from .models import (
    DirectoryInquiry,
    IntakeTemplate,
    LegalProfessional,
    MatchingWeights,
    PracticeArea,
    PracticeAreaCountry,
    ProfessionalCredential,
)
from .services import review_credential


@admin.register(ProfessionalCredential)
class ProfessionalCredentialAdmin(admin.ModelAdmin):
    """Platform-staff review queue: verify a claimed licence against the issuing authority's
    public register before approving. Approval is what lets the directory show "Verified"."""

    list_display = (
        "legal_professional",
        "credential_type",
        "jurisdiction_label",
        "identifier",
        "expires_at",
        "status",
        "created_at",
    )
    list_filter = ("status", "credential_type")
    search_fields = (
        "identifier",
        "jurisdiction_label",
        "legal_professional__user__email",
        "legal_professional__user__last_name",
        "legal_professional__organization__name",
    )
    readonly_fields = (
        "legal_professional",
        "credential_type",
        "jurisdiction",
        "jurisdiction_label",
        "issuing_authority",
        "identifier",
        "issued_at",
        "expires_at",
        "status",
        "is_verified",
        "verified_at",
        "verified_by",
        "created_at",
    )
    fields = (*readonly_fields, "review_note")
    actions = ("approve_selected", "reject_selected")
    list_select_related = ("legal_professional__user", "legal_professional__organization")

    def has_add_permission(self, request):  # claims come from professionals, not staff
        return False

    def _review(self, request, queryset, approve: bool):
        for credential in queryset:
            review_credential(
                credential=credential,
                reviewer=request.user,
                approve=approve,
                note=credential.review_note,
            )
        verb = "verified" if approve else "rejected"
        self.message_user(request, f"{queryset.count()} credential(s) {verb}.", messages.SUCCESS)

    @admin.action(description="Verify selected credentials")
    def approve_selected(self, request, queryset):
        self._review(request, queryset, approve=True)

    @admin.action(description="Reject selected credentials")
    def reject_selected(self, request, queryset):
        self._review(request, queryset, approve=False)


@admin.register(LegalProfessional)
class LegalProfessionalAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "organization",
        "professional_type",
        "verification_status",
        "is_public_listed",
        "created_at",
    )
    list_filter = ("verification_status", "is_public_listed", "professional_type")
    search_fields = ("user__email", "user__last_name", "organization__name")
    list_select_related = ("user", "organization", "professional_type")
    readonly_fields = (
        "organization",
        "user",
        "verification_status",
        "verified_since",
        "verification_checked_at",
        "created_at",
        "updated_at",
    )


@admin.register(DirectoryInquiry)
class DirectoryInquiryAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "legal_professional", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "email", "organization__name")
    readonly_fields = [field.name for field in DirectoryInquiry._meta.fields]

    def has_add_permission(self, request):
        return False


class PracticeAreaCountryInline(admin.TabularInline):
    model = PracticeAreaCountry
    extra = 0
    fields = ("country", "is_available", "local_names", "note")
    autocomplete_fields = ("country",)


@admin.register(PracticeArea)
class PracticeAreaAdmin(admin.ModelAdmin):
    """One global taxonomy; per-country availability and local names are inlines."""

    list_display = ("code", "display_name", "is_active", "sort_order")
    list_editable = ("is_active", "sort_order")
    search_fields = ("code", "display_name")
    readonly_fields = ("code",)
    inlines = (PracticeAreaCountryInline,)


@admin.register(IntakeTemplate)
class IntakeTemplateAdmin(admin.ModelAdmin):
    """Country/area intake questions. Bump `version` when changing questions so stored answers
    keep pointing at what the client actually saw; set `reviewed` only after legal review."""

    list_display = (
        "name",
        "country",
        "practice_area",
        "version",
        "is_active",
        "reviewed",
        "reviewed_by",
        "reviewed_at",
    )
    list_filter = ("reviewed", "is_active", "country")
    search_fields = ("name",)
    # Review is only given through the action below, which records who and when; editing the
    # questions withdraws it automatically (IntakeTemplate.save).
    readonly_fields = ("reviewed", "reviewed_by", "reviewed_at", "updated_at")
    actions = ("mark_reviewed", "withdraw_review")

    @admin.action(description="Mark as reviewed by me (legal review done)")
    def mark_reviewed(self, request, queryset):
        from django.utils import timezone

        from apps.audit.services import record_audit_event

        count = 0
        for template in queryset:
            template.reviewed, template.reviewed_by = True, request.user
            template.reviewed_at = timezone.now()
            template.save(update_fields=["reviewed", "reviewed_by", "reviewed_at", "updated_at"])
            record_audit_event(
                action="professional.intake_template_reviewed",
                resource_type="intake_template",
                resource_id=template.id,
                actor_id=request.user.id,
                metadata={"version": template.version},
            )
            count += 1
        self.message_user(request, f"{count} template(s) marked as reviewed.", messages.SUCCESS)

    @admin.action(description="Withdraw review")
    def withdraw_review(self, request, queryset):
        from apps.audit.services import record_audit_event

        for template in queryset.filter(reviewed=True):
            record_audit_event(
                action="professional.intake_template_review_withdrawn",
                resource_type="intake_template",
                resource_id=template.id,
                actor_id=request.user.id,
            )
        count = queryset.update(reviewed=False, reviewed_by=None, reviewed_at=None)
        self.message_user(request, f"Review withdrawn from {count} template(s).", messages.SUCCESS)


@admin.register(MatchingWeights)
class MatchingWeightsAdmin(admin.ModelAdmin):
    """Ranking weights only. Eligibility (verified licence for the matter's jurisdiction, area,
    conflicts) is fixed in code. Each match request records the weights it used."""

    list_display = (
        "__str__",
        "practice_area_primary",
        "speaks_language",
        "same_city",
        "online_booking",
        "ai_shortlist",
        "updated_at",
    )
