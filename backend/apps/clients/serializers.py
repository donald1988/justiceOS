from rest_framework import serializers

from .models import Client


class ClientSerializer(serializers.ModelSerializer):
    country = serializers.CharField(source="country_id", read_only=True, default=None)
    preferred_language = serializers.CharField(
        source="preferred_language_id", read_only=True, default=None
    )

    class Meta:
        model = Client
        fields = (
            "id",
            "display_name",
            "primary_email",
            "primary_phone",
            "country",
            "preferred_language",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "created_at", "updated_at")


class ClientCreateSerializer(serializers.Serializer):
    display_name = serializers.CharField(max_length=255)
    primary_email = serializers.EmailField(required=False, allow_blank=True, default="")
    primary_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )
    country = serializers.CharField(max_length=2, required=False, allow_blank=True, default="")
    preferred_language = serializers.CharField(
        max_length=8, required=False, allow_blank=True, default=""
    )


class ClientPortalInviteSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ClientPortalInvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=True)
