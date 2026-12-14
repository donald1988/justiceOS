from django.contrib.auth import authenticate
from rest_framework import serializers

from .models import User


class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=12, trim_whitespace=False)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    country = serializers.CharField(required=False, allow_blank=True, max_length=2)
    language = serializers.CharField(required=False, allow_blank=True, max_length=8)
    timezone = serializers.CharField(required=False, allow_blank=True, max_length=64)


class UserProfileSerializer(serializers.Serializer):
    display_name = serializers.CharField(read_only=True)
    country = serializers.CharField(source="country_id", read_only=True, default=None)
    language = serializers.SerializerMethodField()
    direction = serializers.SerializerMethodField()
    locale = serializers.CharField(read_only=True)
    timezone = serializers.CharField(read_only=True)
    search_preferences = serializers.JSONField(read_only=True)

    def get_language(self, profile) -> str:
        return profile.language_id or "en"

    def get_direction(self, profile) -> str:
        return profile.language.direction if profile.language_id else "ltr"


class UserProfileUpdateSerializer(serializers.Serializer):
    country = serializers.CharField(required=False, allow_blank=True, max_length=2)
    language = serializers.CharField(required=False, allow_blank=True, max_length=8)
    timezone = serializers.CharField(required=False, max_length=64)
    display_name = serializers.CharField(required=False, allow_blank=True, max_length=255)
    search_preferences = serializers.DictField(required=False)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    mfa_code = serializers.CharField(required=False, write_only=True, trim_whitespace=True)
    recovery_code = serializers.CharField(required=False, write_only=True, trim_whitespace=True)

    def validate(self, attrs):
        request = self.context["request"]
        user = authenticate(request, username=attrs["email"], password=attrs["password"])
        if user is None:
            raise serializers.ValidationError("Invalid email or password.")
        attrs["user"] = user
        return attrs


class UserSerializer(serializers.ModelSerializer):
    # superuser / verification_reviewer / platform_auditor: drives the staff pages and links.
    platform_roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "is_email_verified",
            "must_change_password",
            "is_staff",
            "platform_roles",
        )
        read_only_fields = ("is_staff",)

    def get_platform_roles(self, user) -> list[str]:
        from apps.staff.roles import roles_of

        return roles_of(user) if user.is_staff else []


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)


class PasswordResetConfirmSerializer(TokenSerializer):
    password = serializers.CharField(write_only=True, min_length=12, trim_whitespace=False)


class MFAConfirmSerializer(serializers.Serializer):
    code = serializers.CharField(trim_whitespace=True)
