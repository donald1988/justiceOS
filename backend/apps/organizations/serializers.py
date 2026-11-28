from rest_framework import serializers

from .models import Organization, OrganizationMembership, Role, UserPermission


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ("id", "name", "slug", "organization_type", "home_region", "timezone")
        read_only_fields = ("id", "slug")


class OrganizationCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    organization_type = serializers.ChoiceField(
        choices=Organization.OrganizationType.choices,
        default=Organization.OrganizationType.LAW_FIRM,
    )
    timezone = serializers.CharField(max_length=64, default="America/New_York")


class ActiveOrganizationSerializer(serializers.Serializer):
    organization_id = serializers.UUIDField()


class MembershipSerializer(serializers.ModelSerializer):
    organization = OrganizationSerializer(read_only=True)
    role_key = serializers.CharField(source="role.key", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = OrganizationMembership
        fields = ("id", "organization", "role_key", "role_name", "is_active")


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
