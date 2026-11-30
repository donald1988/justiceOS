from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Document, DocumentTemplate, DocumentVersion
from .validation import validate_upload


class DocumentVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersion
        fields = (
            "id",
            "version_number",
            "original_filename",
            "content_type",
            "size_bytes",
            "checksum_sha256",
            "processing_status",
            "created_at",
        )


class DocumentSerializer(serializers.ModelSerializer):
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = (
            "id",
            "matter",
            "title",
            "category",
            "classification",
            "status",
            "latest_version",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "created_at", "updated_at")

    def get_latest_version(self, document: Document):
        version = document.versions.first()
        return DocumentVersionSerializer(version).data if version else None


class DocumentUploadSerializer(serializers.Serializer):
    matter_id = serializers.UUIDField()
    title = serializers.CharField(max_length=255)
    category = serializers.ChoiceField(
        choices=Document.Category.choices, default=Document.Category.OTHER
    )
    classification = serializers.ChoiceField(
        choices=Document.Classification.choices, default=Document.Classification.CONFIDENTIAL
    )
    file = serializers.FileField()

    def validate_file(self, uploaded_file):
        head = uploaded_file.read(16)
        uploaded_file.seek(0)
        try:
            validate_upload(filename=uploaded_file.name, size=uploaded_file.size, head=head)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return uploaded_file


class DocumentShareSerializer(serializers.Serializer):
    client_id = serializers.UUIDField()


class DocumentTemplateSerializer(serializers.ModelSerializer):
    practice_area_name = serializers.CharField(
        source="practice_area.display_name", default=None, read_only=True
    )

    class Meta:
        model = DocumentTemplate
        fields = (
            "id",
            "title",
            "category",
            "description",
            "practice_area_name",
            "body_text",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class DocumentTemplateCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    category = serializers.ChoiceField(
        choices=Document.Category.choices, default=Document.Category.OTHER
    )
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    practice_area_id = serializers.UUIDField(required=False, allow_null=True)
    body_text = serializers.CharField()


class ApplyDocumentTemplateSerializer(serializers.Serializer):
    matter_id = serializers.UUIDField()
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
