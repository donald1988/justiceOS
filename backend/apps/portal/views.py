from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.documents.models import Document
from apps.documents.policies import client_can_access_document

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
