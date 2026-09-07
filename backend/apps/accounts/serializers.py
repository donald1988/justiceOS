from django.contrib.auth import authenticate
from rest_framework import serializers

from .models import User


class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=12, trim_whitespace=False)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150)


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
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "is_email_verified")


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)


class PasswordResetConfirmSerializer(TokenSerializer):
    password = serializers.CharField(write_only=True, min_length=12, trim_whitespace=False)


class MFAConfirmSerializer(serializers.Serializer):
    code = serializers.CharField(trim_whitespace=True)
