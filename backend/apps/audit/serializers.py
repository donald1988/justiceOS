from rest_framework import serializers

from .models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "timestamp",
            "actor_id",
            "actor_name",
            "ip_address",
            "action",
            "resource_type",
            "resource_id",
            "success",
            "failure_reason",
            "sensitivity",
            "metadata",
        )

    def get_actor_name(self, event: AuditEvent) -> str:
        actor = event.actor
        if actor is None:
            return ""
        return f"{actor.first_name} {actor.last_name}".strip() or actor.email
