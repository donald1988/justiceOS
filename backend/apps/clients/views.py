from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .connect import (
    add_client_from_code,
    connect_client_account,
    disconnect_client_account,
    preview_account,
    preview_new_client,
)
from .models import Client, ClientPortalAccess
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


class ConnectCodeThrottle(UserRateThrottle):
    """Codes are short enough to type: cap guesses per lawyer."""

    scope = "client_connect_code"
    rate = "30/hour"


def _managed_client(request, client_id):
    """(client, error response) for a client the active member may manage portal access for."""
    membership = _active_membership(request)
    if membership is None or not has_permission(
        membership=membership, permission_code="client.portal_invite"
    ):
        return None, Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
    client = (
        Client.objects.for_organization(membership.organization_id)
        .select_related("organization")
        .filter(id=client_id)
        .first()
    )
    if client is None:
        return None, Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
    return client, None


def _account_rows(client: Client) -> list[dict]:
    from .connect import mask_email

    accesses = ClientPortalAccess.objects.filter(client=client, is_active=True).select_related(
        "user"
    )
    return [
        {
            "id": str(access.id),
            "name": f"{access.user.first_name} {access.user.last_name}".strip(),
            "email": mask_email(access.user.email),
            "connected_at": access.accepted_at,
        }
        for access in accesses
    ]


class ClientAccountsView(APIView):
    """GET: the client accounts connected to this client file. POST {code}: connect one."""

    permission_classes = [permissions.IsAuthenticated]

    def get_throttles(self):
        return [ConnectCodeThrottle()] if self.request.method == "POST" else []

    def get(self, request, client_id):
        client, error = _managed_client(request, client_id)
        if error:
            return error
        return Response(_account_rows(client))

    def post(self, request, client_id):
        client, error = _managed_client(request, client_id)
        if error:
            return error
        try:
            connect_client_account(
                client=client, code=str(request.data.get("code", "")), connected_by=request.user
            )
        except ValidationError as validation_error:
            return Response(
                {"detail": validation_error.messages[0]}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(_account_rows(client), status=status.HTTP_201_CREATED)


class ClientAccountPreviewView(APIView):
    """POST {code}: whose account a code belongs to, to confirm before connecting."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ConnectCodeThrottle]

    def post(self, request, client_id):
        client, error = _managed_client(request, client_id)
        if error:
            return error
        try:
            preview = preview_account(client=client, code=str(request.data.get("code", "")))
        except ValidationError as validation_error:
            return Response(
                {"detail": validation_error.messages[0]}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(preview)


class ClientAccountDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, client_id, access_id):
        client, error = _managed_client(request, client_id)
        if error:
            return error
        access = ClientPortalAccess.objects.filter(client=client, id=access_id).first()
        if access is None:
            return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        disconnect_client_account(access=access, disconnected_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClientFromCodeView(APIView):
    """POST {code}: preview whose account it is. POST {code, confirm: true}: create the client
    file from that account and connect it (or return the one already connected)."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ConnectCodeThrottle]

    def post(self, request):
        membership = _active_membership(request)
        if membership is None or not all(
            has_permission(membership=membership, permission_code=code)
            for code in ("client.create", "client.portal_invite")
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        code = str(request.data.get("code", ""))
        try:
            if request.data.get("confirm") is not True:
                return Response(preview_new_client(organization=membership.organization, code=code))
            client, created = add_client_from_code(
                organization=membership.organization, code=code, created_by=request.user
            )
        except ValidationError as validation_error:
            return Response(
                {"detail": validation_error.messages[0]}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(
            {**ClientSerializer(client).data, "created": created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
