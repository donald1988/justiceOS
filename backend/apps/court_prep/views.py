from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.matters.policies import has_matter_access
from apps.matters.selectors import for_organization as matters_for_organization
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import CourtEvent, CourtPreparationItem, Deadline
from .serializers import (
    CourtEventCreateSerializer,
    CourtEventSerializer,
    CourtPreparationItemCreateSerializer,
    CourtPreparationItemSerializer,
    DeadlineApprovalSerializer,
    DeadlineCreateSerializer,
    DeadlineSerializer,
)
from .services import (
    add_preparation_item,
    approve_deadline,
    archive_past_due_court_events,
    create_court_event,
    create_deadline,
    set_preparation_item_complete,
)


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


def _accessible_matter(membership, matter_id):
    matter = matters_for_organization(membership.organization_id).filter(id=matter_id).first()
    if matter is None or not has_matter_access(membership=membership, matter=matter):
        return None
    return matter


def _accessible_event(membership, event_id):
    event = (
        CourtEvent.objects.filter(organization_id=membership.organization_id, id=event_id)
        .select_related("matter", "preparation")
        .first()
    )
    if event is None or not has_matter_access(membership=membership, matter=event.matter):
        return None
    return event


class MatterCourtEventListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = _accessible_matter(membership, matter_id)
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        archive_past_due_court_events(organization_id=membership.organization_id)
        events = CourtEvent.objects.filter(
            organization_id=membership.organization_id, matter=matter
        ).select_related("preparation")
        return Response(CourtEventSerializer(events, many=True).data)

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="court_prep.manage"):
            return Response(
                {"detail": "Court preparation access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        matter = _accessible_matter(membership, matter_id)
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = CourtEventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = create_court_event(
            organization=membership.organization,
            matter=matter,
            created_by=request.user,
            **serializer.validated_data,
        )
        return Response(CourtEventSerializer(event).data, status=status.HTTP_201_CREATED)


class CourtEventDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, event_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        archive_past_due_court_events(organization_id=membership.organization_id)
        event = _accessible_event(membership, event_id)
        if event is None:
            return Response({"detail": "Court event not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(CourtEventSerializer(event).data)


class CourtPreparationItemListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, event_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        event = _accessible_event(membership, event_id)
        if event is None:
            return Response({"detail": "Court event not found."}, status=status.HTTP_404_NOT_FOUND)
        items = event.preparation.items.all()
        return Response(CourtPreparationItemSerializer(items, many=True).data)

    def post(self, request, event_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        event = _accessible_event(membership, event_id)
        if event is None:
            return Response({"detail": "Court event not found."}, status=status.HTTP_404_NOT_FOUND)
        if not has_permission(membership=membership, permission_code="court_prep.manage"):
            return Response(
                {"detail": "Court preparation access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        serializer = CourtPreparationItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        document_id = data.pop("document_id", None)
        document = None
        if document_id:
            document = (
                Document.objects.for_organization(membership.organization_id)
                .filter(id=document_id)
                .first()
            )
            if document is None:
                return Response({"detail": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        item = add_preparation_item(preparation=event.preparation, document=document, **data)
        return Response(CourtPreparationItemSerializer(item).data, status=status.HTTP_201_CREATED)


class CourtPreparationItemToggleView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, item_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        item = (
            CourtPreparationItem.objects.filter(
                preparation__court_event__organization_id=membership.organization_id, id=item_id
            )
            .select_related("preparation__court_event__matter")
            .first()
        )
        if item is None or not has_matter_access(
            membership=membership, matter=item.preparation.court_event.matter
        ):
            return Response(
                {"detail": "Preparation item not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if not has_permission(membership=membership, permission_code="court_prep.manage"):
            return Response(
                {"detail": "Court preparation access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        item = set_preparation_item_complete(
            item=item, is_complete=bool(request.data.get("is_complete", True))
        )
        return Response(CourtPreparationItemSerializer(item).data)


class MatterDeadlineListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = _accessible_matter(membership, matter_id)
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        deadlines = Deadline.objects.filter(
            organization_id=membership.organization_id, matter=matter
        )
        return Response(DeadlineSerializer(deadlines, many=True).data)

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="court_prep.manage"):
            return Response(
                {"detail": "Court preparation access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        matter = _accessible_matter(membership, matter_id)
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DeadlineCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        court_event_id = data.pop("court_event_id", None)
        court_event = None
        if court_event_id:
            court_event = CourtEvent.objects.filter(
                organization_id=membership.organization_id, id=court_event_id, matter=matter
            ).first()
            if court_event is None:
                return Response(
                    {"detail": "Court event not found."}, status=status.HTTP_404_NOT_FOUND
                )
        deadline = create_deadline(
            organization=membership.organization,
            matter=matter,
            created_by=request.user,
            court_event=court_event,
            **data,
        )
        return Response(DeadlineSerializer(deadline).data, status=status.HTTP_201_CREATED)


class DeadlineApprovalView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, deadline_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="court_prep.manage"):
            return Response(
                {"detail": "Court preparation access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        deadline = (
            Deadline.objects.filter(organization_id=membership.organization_id, id=deadline_id)
            .select_related("matter")
            .first()
        )
        if deadline is None or not has_matter_access(membership=membership, matter=deadline.matter):
            return Response({"detail": "Deadline not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DeadlineApprovalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            deadline = approve_deadline(
                deadline=deadline, approved_by=request.user, **serializer.validated_data
            )
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DeadlineSerializer(deadline).data)
