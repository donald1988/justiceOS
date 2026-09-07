from rest_framework import serializers

from .models import AIApproval, AIOutput, SourceCitation


class SourceCitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = SourceCitation
        fields = ("id", "search_chunk", "excerpt_reference", "created_at")
        read_only_fields = fields


class AIOutputSerializer(serializers.ModelSerializer):
    citations = SourceCitationSerializer(many=True, read_only=True)

    class Meta:
        model = AIOutput
        fields = (
            "id",
            "matter",
            "query",
            "content",
            "status",
            "citations",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AskQuestionSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=2000)


class ApprovalDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=AIApproval.Decision.choices)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
