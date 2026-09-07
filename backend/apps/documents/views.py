from django.http import FileResponse
from rest_framework import permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.matters.models import Matter
from apps.matters.policies import bulk_matter_access, has_matter_access
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import Document, DocumentVersion
from .policies import has_document_access
from .serializers import DocumentSerializer, DocumentShareSerializer, DocumentUploadSerializer
from .services import content_disposition_header, share_document_with_client, upload_document
from .storage import get_storage_provider


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


class DocumentListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        documents = list(
            Document.objects.for_organization(membership.organization_id)
            .select_related("matter")
            .prefetch_related("versions")
        )
        access = bulk_matter_access(
            membership=membership, matter_ids=[document.matter_id for document in documents]
        )
        visible = [document for document in documents if access.get(document.matter_id)]
        return Response(DocumentSerializer(visible, many=True).data)


class DocumentUploadView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="document.upload"):
            return Response({"detail": "Document access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = DocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        matter = (
            Matter.objects.for_organization(membership.organization_id)
            .filter(id=serializer.validated_data["matter_id"])
            .first()
        )
        if matter is None or not has_matter_access(membership=membership, matter=matter):
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        uploaded_file = serializer.validated_data["file"]
        document = upload_document(
            organization=membership.organization,
            matter=matter,
            uploaded_by=request.user,
            title=serializer.validated_data["title"],
            original_filename=uploaded_file.name,
            content_type=uploaded_file.content_type or "application/octet-stream",
            content=uploaded_file.read(),
            category=serializer.validated_data["category"],
            classification=serializer.validated_data["classification"],
        )
        latest_version = document.versions.first()
        if latest_version.processing_status != DocumentVersion.ProcessingStatus.AVAILABLE:
            return Response(
                {
                    "detail": "Upload rejected by security scan.",
                    "document": DocumentSerializer(document).data,
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class DocumentDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, document_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        document = (
            Document.objects.for_organization(membership.organization_id)
            .filter(id=document_id)
            .first()
        )
        if document is None or not has_document_access(membership=membership, document=document):
            return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(DocumentSerializer(document).data)


class DocumentDownloadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, document_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        document = (
            Document.objects.for_organization(membership.organization_id)
            .filter(id=document_id)
            .first()
        )
        if document is None or not has_document_access(membership=membership, document=document):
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


class DocumentShareView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, document_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        document = (
            Document.objects.for_organization(membership.organization_id)
            .filter(id=document_id)
            .first()
        )
        if document is None or not has_document_access(membership=membership, document=document):
            return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        if not has_permission(membership=membership, permission_code="document.share"):
            return Response({"detail": "Document access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = DocumentShareSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client = (
            Client.objects.for_organization(membership.organization_id)
            .filter(id=serializer.validated_data["client_id"])
            .first()
        )
        if client is None:
            return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)
        share = share_document_with_client(document=document, client=client, shared_by=request.user)
        return Response(
            {"id": share.id, "is_active": share.is_active}, status=status.HTTP_201_CREATED
        )
