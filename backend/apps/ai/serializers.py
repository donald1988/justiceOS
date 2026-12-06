from rest_framework import serializers

from apps.jurisdictions.models import Jurisdiction

from .models import AIApproval, AIOutput, LegalSource, SourceCitation


class LegalSourceSummarySerializer(serializers.ModelSerializer):
    jurisdiction_code = serializers.CharField(source="jurisdiction.code", read_only=True)
    jurisdiction_name = serializers.CharField(source="jurisdiction.display_name", read_only=True)

    class Meta:
        model = LegalSource
        fields = (
            "id",
            "title",
            "citation",
            "source_type",
            "jurisdiction_code",
            "jurisdiction_name",
            "url",
            "publisher",
            "licence",
            "effective_date",
            "retrieved_at",
        )
        read_only_fields = fields


class SourceCitationSerializer(serializers.ModelSerializer):
    kind = serializers.SerializerMethodField()
    legal_source = serializers.SerializerMethodField()

    class Meta:
        model = SourceCitation
        fields = ("id", "kind", "search_chunk", "legal_source", "excerpt_reference", "created_at")
        read_only_fields = fields

    def get_kind(self, citation: SourceCitation) -> str:
        return "legal_source" if citation.legal_source_chunk_id else "document"

    def get_legal_source(self, citation: SourceCitation) -> dict | None:
        if not citation.legal_source_chunk_id:
            return None
        return LegalSourceSummarySerializer(citation.legal_source_chunk.source).data


class AIOutputSerializer(serializers.ModelSerializer):
    citations = SourceCitationSerializer(many=True, read_only=True)
    jurisdiction_code = serializers.CharField(
        source="execution.jurisdiction.code", read_only=True, default=None
    )
    jurisdiction_name = serializers.CharField(
        source="execution.jurisdiction.display_name", read_only=True, default=None
    )

    class Meta:
        model = AIOutput
        fields = (
            "id",
            "matter",
            "query",
            "content",
            "status",
            "citations",
            "jurisdiction_code",
            "jurisdiction_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AskQuestionSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=2000)
    # Governing jurisdiction code; blank uses the matter's governing-law (or single primary) link.
    jurisdiction = serializers.CharField(
        max_length=16, required=False, allow_blank=True, default=""
    )


class JurisdictionOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Jurisdiction
        fields = ("code", "display_name", "level", "country")
        read_only_fields = fields


class ApprovalDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=AIApproval.Decision.choices)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
