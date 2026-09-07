from rest_framework import serializers

from .models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "timestamp",
            "actor_id",
            "action",
            "resource_type",
            "resource_id",
            "success",
            "failure_reason",
            "sensitivity",
            "metadata",
        )
