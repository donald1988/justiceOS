from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import Client
from .serializers import (
    ClientCreateSerializer,
    ClientPortalInvitationAcceptSerializer,
    ClientPortalInviteSerializer,
    ClientSerializer,
)
from .services import accept_client_portal_invitation, create_client, invite_client_portal_access


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


class ClientListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.view"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        clients = Client.objects.for_organization(membership.organization_id)
        return Response(ClientSerializer(clients, many=True).data)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.create"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ClientCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            client = create_client(
                organization=membership.organization,
                created_by=request.user,
                **serializer.validated_data,
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ClientSerializer(client).data, status=status.HTTP_201_CREATED)


class ClientDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.view"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        client = (
            Client.objects.for_organization(membership.organization_id).filter(id=client_id).first()
        )
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ClientSerializer(client).data)


class ClientPortalInviteView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, client_id):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.portal_invite"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        client = (
            Client.objects.for_organization(membership.organization_id).filter(id=client_id).first()
        )
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ClientPortalInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = invite_client_portal_access(
            client=client, invited_by=request.user, email=serializer.validated_data["email"]
        )
        response = {"detail": "Invitation created."}
        if request.user.is_staff:
            response["token"] = token
        return Response(response, status=status.HTTP_201_CREATED)


class ClientPortalInvitationAcceptView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = ClientPortalInvitationAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            access = accept_client_portal_invitation(user=request.user, **serializer.validated_data)
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"client_id": str(access.client_id), "is_active": access.is_active})
