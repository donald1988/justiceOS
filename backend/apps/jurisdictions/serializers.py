from rest_framework import serializers

from .models import Jurisdiction


class JurisdictionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Jurisdiction
        fields = ("id", "code", "display_name", "parent")
