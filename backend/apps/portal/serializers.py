"""Portal-specific serializers; deliberately narrower than the internal ones so no
internal-only field (lead lawyer identity, classification, notes, uploader) leaks
to a client by accident. See docs/permissions.md "Client Portal".
"""

from rest_framework import serializers

from apps.clients.models import Client
from apps.documents.models import Document, DocumentVersion
from apps.matters.models import Matter


class PortalClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = ("id", "display_name", "organization_name")
        read_only_fields = fields

    organization_name = serializers.CharField(source="organization.name", read_only=True)


class PortalMatterSerializer(serializers.ModelSerializer):
    practice_area = serializers.CharField(
        source="practice_area.display_name", default=None, read_only=True
    )

    class Meta:
        model = Matter
        fields = ("id", "matter_number", "title", "practice_area", "status", "stage", "created_at")
        read_only_fields = fields


class PortalDocumentVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersion
        fields = (
            "id",
            "version_number",
            "original_filename",
            "content_type",
            "size_bytes",
            "created_at",
        )
        read_only_fields = fields


class PortalDocumentSerializer(serializers.ModelSerializer):
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = ("id", "matter", "title", "category", "latest_version", "created_at")
        read_only_fields = fields

    def get_latest_version(self, document: Document):
        version = document.versions.first()
        return PortalDocumentVersionSerializer(version).data if version else None
