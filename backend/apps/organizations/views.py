from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jurisdictions.services import CountryNotAvailableError

from .models import OrganizationMembership, Permission, Role
from .policies import has_permission
from .serializers import (
    ActiveOrganizationSerializer,
    DirectPermissionSerializer,
    InvitationAcceptSerializer,
    InvitationCreateSerializer,
    MembershipSerializer,
    OrganizationCreateSerializer,
    OrganizationSerializer,
    RoleSerializer,
    TeamMemberCreateSerializer,
    TeamMemberSerializer,
)
from .services import (
    accept_invitation,
    create_firm_member,
    create_organization,
    invite_member,
    list_members,
    set_direct_permission,
)


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization", "role")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


class MyMembershipsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        memberships = (
            OrganizationMembership.objects.select_related(
                "organization", "organization__country", "role"
            )
            .prefetch_related("organization__working_languages")
            .filter(user=request.user, is_active=True, organization__is_active=True)
        )
        return Response(MembershipSerializer(memberships, many=True).data)


class OrganizationCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = OrganizationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = create_organization(owner=request.user, **serializer.validated_data)
        except CountryNotAvailableError as error:
            return Response(
                {
                    "detail": error.messages[0],
                    "code": "country_not_available",
                    "country": error.country.code,
                },
                status=status.HTTP_409_CONFLICT,
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        request.session["active_organization_id"] = str(result.organization.id)
        request.session["active_membership_id"] = str(result.membership.id)
        return Response(
            OrganizationSerializer(result.organization).data, status=status.HTTP_201_CREATED
        )


class ActiveOrganizationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request):
        serializer = ActiveOrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = (
            OrganizationMembership.objects.select_related("organization")
            .filter(
                organization_id=serializer.validated_data["organization_id"],
                user=request.user,
                is_active=True,
                organization__is_active=True,
            )
            .first()
        )
        if membership is None:
            return Response(
                {"detail": "Organization access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        if membership.organization.require_mfa:
            from .firm_admin import user_has_mfa

            if not user_has_mfa(request.user):
                return Response(
                    {
                        "code": "mfa_required",
                        "detail": "Your firm requires two-factor authentication. Set it up to "
                        "continue.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
        request.session["active_organization_id"] = str(membership.organization_id)
        request.session["active_membership_id"] = str(membership.id)
        return Response(OrganizationSerializer(membership.organization).data)


class InvitationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="user.invite"
        ):
            return Response(
                {"detail": "Invitation access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        role = Role.objects.filter(
            id=serializer.validated_data["role_id"], organization=membership.organization
        ).first()
        if role is None:
            return Response({"detail": "Role not found."}, status=status.HTTP_404_NOT_FOUND)
        token = invite_member(
            organization=membership.organization,
            invited_by=request.user,
            email=serializer.validated_data["email"],
            role=role,
        )
        response = {"detail": "Invitation created."}
        if request.user.is_staff:
            response["token"] = token
        return Response(response, status=status.HTTP_201_CREATED)


class InvitationAcceptView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = InvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            membership = accept_invitation(user=request.user, **serializer.validated_data)
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        request.session["active_organization_id"] = str(membership.organization_id)
        request.session["active_membership_id"] = str(membership.id)
        return Response(OrganizationSerializer(membership.organization).data)


class DirectPermissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request):
        serializer = DirectPermissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        actor_membership = _active_membership(request)
        if actor_membership is None or not has_permission(
            membership=actor_membership, permission_code="user.role_assign"
        ):
            return Response(
                {"detail": "Permission administration denied."}, status=status.HTTP_403_FORBIDDEN
            )
        target_membership = OrganizationMembership.objects.filter(
            id=serializer.validated_data["membership_id"],
            organization=actor_membership.organization,
        ).first()
        permission = Permission.objects.filter(
            code=serializer.validated_data["permission_code"]
        ).first()
        if target_membership is None or permission is None:
            return Response(
                {"detail": "Membership or permission not found."}, status=status.HTTP_404_NOT_FOUND
            )
        assignment = set_direct_permission(
            membership=target_membership,
            permission=permission,
            effect=serializer.validated_data["effect"],
            expires_at=serializer.validated_data.get("expires_at"),
        )
        return Response({"id": assignment.id, "effect": assignment.effect})


class RoleListView(APIView):
    """Roles available in the caller's active organization, for the team-member role picker."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response({"detail": "No active organization."}, status=status.HTTP_403_FORBIDDEN)
        roles = Role.objects.filter(organization=membership.organization).order_by("name")
        return Response(RoleSerializer(roles, many=True).data)


class TeamView(APIView):
    """Lets a firm admin see and directly add lawyers under their own organization, instead
    of requiring every new hire to self-register through the separate invite-accept flow."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response({"detail": "No active organization."}, status=status.HTTP_403_FORBIDDEN)
        members = list_members(organization=membership.organization)
        return Response(TeamMemberSerializer(members, many=True).data)

    def post(self, request):
        serializer = TeamMemberCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="user.invite"
        ):
            return Response(
                {"detail": "Team management access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        role = Role.objects.filter(
            id=serializer.validated_data["role_id"], organization=membership.organization
        ).first()
        if role is None:
            return Response({"detail": "Role not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            new_membership, _raw_token = create_firm_member(
                organization=membership.organization,
                created_by=request.user,
                email=serializer.validated_data["email"],
                first_name=serializer.validated_data["first_name"],
                last_name=serializer.validated_data["last_name"],
                role=role,
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(TeamMemberSerializer(new_membership).data, status=status.HTTP_201_CREATED)
