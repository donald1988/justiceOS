import hashlib

from django.contrib import admin, messages
from django.db import models

from .legal_sources import index_legal_source
from .models import LegalSource


@admin.register(LegalSource)
class LegalSourceAdmin(admin.ModelAdmin):
    """Public legal-source corpus. Bulk loading goes through `manage.py import_legal_sources`;
    editing here re-indexes the source on save (old chunks stay for past citations)."""

    list_display = (
        "title",
        "citation",
        "jurisdiction",
        "source_type",
        "language",
        "licence",
        "retrieved_at",
        "is_active",
    )
    list_filter = ("is_active", "source_type", "licence", "language", "jurisdiction__level")
    search_fields = ("title", "citation", "url", "jurisdiction__code")
    filter_horizontal = ("practice_areas",)
    readonly_fields = ("content_hash", "created_at", "updated_at")
    actions = ("reindex",)
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}

    def save_model(self, request, obj, form, change):
        obj.content_hash = hashlib.sha256(obj.text.encode("utf-8")).hexdigest()
        super().save_model(request, obj, form, change)
        index_legal_source(obj)

    @admin.action(description="Re-index selected sources")
    def reindex(self, request, queryset):
        created = sum(index_legal_source(source) for source in queryset)
        self.message_user(request, f"{created} chunk(s) created.", messages.SUCCESS)
