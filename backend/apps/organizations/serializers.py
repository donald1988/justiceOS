from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.jurisdictions.serializers import default_first

from .models import Organization, OrganizationMembership, Role, UserPermission


class OrganizationSerializer(serializers.ModelSerializer):
    country = serializers.CharField(source="country_id", read_only=True, default=None)
    country_launch_status = serializers.CharField(
        source="country.launch_status", read_only=True, default=None
    )
    default_language = serializers.CharField(
        source="default_language_id", read_only=True, default=None
    )
    working_languages = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "organization_type",
            "home_region",
            "timezone",
            "country",
            "country_launch_status",
            "default_language",
            "working_languages",
            "currency_code",
            "require_mfa",
        )
        read_only_fields = ("id", "slug", "require_mfa")

    def get_working_languages(self, organization: Organization) -> list[str]:
        return default_first(organization.working_languages.all(), organization.default_language_id)


class OrganizationCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    organization_type = serializers.ChoiceField(
        choices=Organization.OrganizationType.choices,
        default=Organization.OrganizationType.LAW_FIRM,
    )
    timezone = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    country = serializers.CharField(max_length=2, required=False, allow_blank=True)
    default_language = serializers.CharField(max_length=8, required=False, allow_blank=True)
    working_languages = serializers.ListField(
        child=serializers.CharField(max_length=8), required=False, max_length=10
    )

    def validate_timezone(self, value: str) -> str:
        if value:
            from apps.accounts.services import validate_timezone

            try:
                validate_timezone(value)
            except DjangoValidationError as error:
                raise serializers.ValidationError(error.messages) from error
        return value


class ActiveOrganizationSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()


class MembershipSerializer(serializers.ModelSerializer):
    organization = OrganizationSerializer(read_only=True)
    role_key = serializers.CharField(source="role.key", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    mfa_required = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = OrganizationMembership
        fields = (
            "id",
            "organization",
            "role_key",
            "role_name",
            "is_active",
            "mfa_required",
            "permissions",
        )

    def get_permissions(self, membership: OrganizationMembership) -> list[str]:
        """Effective permission codes (role + per-member overrides): drives which sections of
        the workspace this person sees."""
        from .firm_admin import permission_codes_of

        return sorted(permission_codes_of(membership))

    def get_mfa_required(self, membership: OrganizationMembership) -> bool:
        """True when the firm requires two-factor authentication and this member has none yet."""
        from .firm_admin import user_has_mfa

        return membership.organization.require_mfa and not user_has_mfa(membership.user)


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role_id = serializers.UUIDField()


class TeamMemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    role_id = serializers.UUIDField(source="role.id", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = ("id", "email", "first_name", "last_name", "role_id", "role_name", "joined_at")


class TeamMemberCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    role_id = serializers.UUIDField()


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ("id", "key", "name", "description")


class InvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=True)


class DirectPermissionSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    permission_code = serializers.CharField(max_length=128)
    effect = serializers.ChoiceField(choices=UserPermission.Effect.choices)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
