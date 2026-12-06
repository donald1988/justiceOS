from django.http import FileResponse
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.connect import disconnect_client_account, get_connect_code, rotate_connect_code
from apps.clients.models import Client, ClientPortalAccess
from apps.documents.models import Document, DocumentVersion
from apps.documents.policies import client_can_access_document
from apps.documents.services import content_disposition_header
from apps.documents.storage import get_storage_provider
from apps.matters.serializers import MatterMessageCreateSerializer, MatterMessageSerializer
from apps.matters.services import post_matter_message

from .policies import has_portal_access
from .selectors import portal_clients_for_user, portal_visible_matters
from .serializers import PortalClientSerializer, PortalDocumentSerializer, PortalMatterSerializer


def _accessible_client(request, client_id):
    client = Client.objects.filter(id=client_id).first()
    if client is None or not has_portal_access(user=request.user, client=client):
        return None
    return client


class PortalClientListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        clients = portal_clients_for_user(request.user)
        return Response(PortalClientSerializer(clients, many=True).data)


class PortalMatterListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        matters = portal_visible_matters(client=client)
        return Response(PortalMatterSerializer(matters, many=True).data)


class PortalMatterDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id, matter_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        matter = portal_visible_matters(client=client).filter(id=matter_id).first()
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PortalMatterSerializer(matter).data)


class PortalMatterDocumentListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id, matter_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        matter = portal_visible_matters(client=client).filter(id=matter_id).first()
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        documents = (
            Document.objects.filter(organization_id=client.organization_id, matter=matter)
            .select_related("matter")
            .prefetch_related("versions")
        )
        visible = [
            document
            for document in documents
            if client_can_access_document(client=client, document=document)
        ]
        return Response(PortalDocumentSerializer(visible, many=True).data)


class PortalDocumentDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id, document_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        document = (
            Document.objects.filter(organization_id=client.organization_id, id=document_id)
            .select_related("matter")
            .first()
        )
        if document is None or not client_can_access_document(client=client, document=document):
            return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(PortalDocumentSerializer(document).data)


class PortalDocumentDownloadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id, document_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        document = (
            Document.objects.filter(organization_id=client.organization_id, id=document_id)
            .select_related("matter")
            .first()
        )
        if document is None or not client_can_access_document(client=client, document=document):
            return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        version = document.versions.filter(
            processing_status=DocumentVersion.ProcessingStatus.AVAILABLE
        ).first()
        if version is None:
            return Response(
                {"detail": "No available version to download."}, status=status.HTTP_404_NOT_FOUND
            )
        file_handle = get_storage_provider().open(key=version.storage_key)
        response = FileResponse(file_handle, content_type=version.content_type)
        response["Content-Disposition"] = content_disposition_header(version.original_filename)
        return response


class PortalMatterMessageListView(APIView):
    """A matter's private message thread, from the client's side — the secure,
    relationship-scoped alternative to a public "ask a lawyer" forum post."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, client_id, matter_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        matter = portal_visible_matters(client=client).filter(id=matter_id).first()
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(MatterMessageSerializer(matter.messages.all(), many=True).data)

    def post(self, request, client_id, matter_id):
        client = _accessible_client(request, client_id)
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        matter = portal_visible_matters(client=client).filter(id=matter_id).first()
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = MatterMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = post_matter_message(
            matter=matter,
            author=request.user,
            author_is_client=True,
            body=serializer.validated_data["body"],
        )
        return Response(MatterMessageSerializer(message).data, status=status.HTTP_201_CREATED)


class PortalConnectCodeView(APIView):
    """The signed-in person's one-time code to give a lawyer. POST makes a new one (e.g. if
    they shared it by mistake): the old code stops working immediately."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response({"code": get_connect_code(request.user).code})

    def post(self, request):
        return Response({"code": rotate_connect_code(request.user).code})


class PortalClientDisconnectView(APIView):
    """The client ends a firm's connection to their account."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, client_id):
        access = ClientPortalAccess.objects.filter(
            client_id=client_id, user=request.user, is_active=True
        ).first()
        if access is None:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        disconnect_client_account(access=access, disconnected_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
