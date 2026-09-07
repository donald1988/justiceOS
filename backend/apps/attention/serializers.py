from rest_framework import serializers


class NextBestActionSerializer(serializers.Serializer):
    priority = serializers.CharField()
    title = serializers.CharField()
    matter_id = serializers.UUIDField()
    matter_title = serializers.CharField()
    reason = serializers.CharField()
    source = serializers.CharField()
    recommended_action = serializers.CharField()
    requires_review = serializers.BooleanField()
