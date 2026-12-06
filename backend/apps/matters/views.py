from datetime import timedelta

from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import record_audit_event
from apps.clients.models import Client
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission
from apps.professionals.models import PracticeArea

from .models import EmergencyAccessRequest, FirmPracticeArea, MatterAssignment
from .selectors import for_organization, get_accessible_matter, visible_matters
from .serializers import (
    EmergencyAccessDecisionSerializer,
    EmergencyAccessRequestReadSerializer,
    EmergencyAccessRequestSerializer,
    EthicalWallCreateSerializer,
    EthicalWallReadSerializer,
    FirmPracticeAreaSerializer,
    MatterAssignmentSerializer,
    MatterCreateSerializer,
    MatterMessageCreateSerializer,
    MatterMessageSerializer,
    MatterPermissionSerializer,
    MatterSerializer,
    TemporaryAccessGrantSerializer,
)
from .services import (
    assign_member,
    create_ethical_wall,
    create_matter,
    decide_emergency_access,
    grant_temporary_access,
    post_matter_message,
    request_emergency_access,
    set_matter_permission,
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


def _can_manage_matter(*, membership, matter) -> bool:
    if has_permission(membership=membership, permission_code="matter.permission_manage"):
        return True
    return MatterAssignment.objects.filter(
        matter=matter,
        membership=membership,
        is_active=True,
        assignment_role__in=[
            MatterAssignment.AssignmentRole.OWNER,
            MatterAssignment.AssignmentRole.LEAD_ATTORNEY,
        ],
    ).exists()


class MatterListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matters = visible_matters(organization_id=membership.organization_id, membership=membership)
        return Response(MatterSerializer(matters, many=True).data)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="matter.create"):
            return Response({"detail": "Matter access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = MatterCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        client = (
            Client.objects.for_organization(membership.organization_id)
            .filter(id=data.pop("client_id"))
            .first()
        )
        lead_lawyer = OrganizationMembership.objects.filter(
            id=data.pop("lead_lawyer_membership_id"), organization=membership.organization
        ).first()
        if client is None or lead_lawyer is None:
            return Response(
                {"detail": "Client or lead lawyer not found."}, status=status.HTTP_404_NOT_FOUND
            )
        practice_area_id = data.pop("practice_area_id", None)
        practice_area = (
            PracticeArea.objects.filter(id=practice_area_id).first() if practice_area_id else None
        )
        if practice_area_id and practice_area is None:
            return Response(
                {"detail": "Unknown practice area."}, status=status.HTTP_400_BAD_REQUEST
            )
        firm_area_id = data.pop("firm_practice_area_id", None)
        firm_area = (
            FirmPracticeArea.objects.for_organization(membership.organization_id)
            .filter(id=firm_area_id, is_active=True)
            .first()
            if firm_area_id
            else None
        )
        if firm_area_id and firm_area is None:
            return Response(
                {"detail": "Unknown practice area."}, status=status.HTTP_400_BAD_REQUEST
            )
        if practice_area is not None and firm_area is not None:
            return Response(
                {"detail": "Choose one practice area."}, status=status.HTTP_400_BAD_REQUEST
            )
        chosen = (
            practice_area.display_name if practice_area else (firm_area.name if firm_area else "")
        )
        if chosen and not data.get("matter_type"):
            # Kept in step for anything that still reads the free-text type.
            data["matter_type"] = chosen[:64]
        try:
            matter = create_matter(
                organization=membership.organization,
                created_by=request.user,
                client=client,
                lead_lawyer=lead_lawyer,
                practice_area=practice_area,
                **data,
            )
            if firm_area is not None:
                matter.firm_practice_area = firm_area
                matter.save(update_fields=["firm_practice_area"])
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(MatterSerializer(matter).data, status=status.HTTP_201_CREATED)


class MatterDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = get_accessible_matter(
            organization_id=membership.organization_id, membership=membership, matter_id=matter_id
        )
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(MatterSerializer(matter).data)


class MatterAssignmentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = for_organization(membership.organization_id).filter(id=matter_id).first()
        if matter is None or not _can_manage_matter(membership=membership, matter=matter):
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = MatterAssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_membership = OrganizationMembership.objects.filter(
            id=serializer.validated_data["membership_id"], organization=membership.organization
        ).first()
        if target_membership is None:
            return Response({"detail": "Membership not found."}, status=status.HTTP_404_NOT_FOUND)
        assignment = assign_member(
            matter=matter,
            membership=target_membership,
            assignment_role=serializer.validated_data["assignment_role"],
            assigned_by=request.user,
        )
        return Response(
            {"id": assignment.id, "assignment_role": assignment.assignment_role},
            status=status.HTTP_201_CREATED,
        )


class MatterPermissionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = for_organization(membership.organization_id).filter(id=matter_id).first()
        if matter is None or not _can_manage_matter(membership=membership, matter=matter):
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = MatterPermissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_membership = OrganizationMembership.objects.filter(
            id=serializer.validated_data["membership_id"], organization=membership.organization
        ).first()
        if target_membership is None:
            return Response({"detail": "Membership not found."}, status=status.HTTP_404_NOT_FOUND)
        permission = set_matter_permission(
            matter=matter,
            membership=target_membership,
            effect=serializer.validated_data["effect"],
            expires_at=serializer.validated_data.get("expires_at"),
            changed_by=request.user,
        )
        return Response({"id": permission.id, "effect": permission.effect})


class EthicalWallView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="matter.ethical_wall_manage"):
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        matter = for_organization(membership.organization_id).filter(id=matter_id).first()
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = EthicalWallCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wall = create_ethical_wall(
            matter=matter,
            reason=serializer.validated_data["reason"],
            created_by=request.user,
            membership_ids=serializer.validated_data["membership_ids"],
        )
        return Response(EthicalWallReadSerializer(wall).data, status=status.HTTP_201_CREATED)


class TemporaryAccessGrantView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = for_organization(membership.organization_id).filter(id=matter_id).first()
        if matter is None or not _can_manage_matter(membership=membership, matter=matter):
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TemporaryAccessGrantSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_membership = OrganizationMembership.objects.filter(
            id=serializer.validated_data["membership_id"], organization=membership.organization
        ).first()
        if target_membership is None:
            return Response({"detail": "Membership not found."}, status=status.HTTP_404_NOT_FOUND)
        grant = grant_temporary_access(
            matter=matter,
            membership=target_membership,
            granted_by=request.user,
            reason=serializer.validated_data["reason"],
            expires_at=serializer.validated_data["expires_at"],
        )
        return Response(
            {"id": grant.id, "expires_at": grant.expires_at}, status=status.HTTP_201_CREATED
        )


class EmergencyAccessRequestView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = for_organization(membership.organization_id).filter(id=matter_id).first()
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = EmergencyAccessRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access_request = request_emergency_access(
            matter=matter, requested_by=membership, reason=serializer.validated_data["reason"]
        )
        return Response(
            EmergencyAccessRequestReadSerializer(access_request).data,
            status=status.HTTP_201_CREATED,
        )


class EmergencyAccessDecisionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, request_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="matter.emergency_approve"):
            return Response({"detail": "Request not found."}, status=status.HTTP_404_NOT_FOUND)
        access_request = EmergencyAccessRequest.objects.filter(
            id=request_id, matter__organization=membership.organization
        ).first()
        if access_request is None:
            return Response({"detail": "Request not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = EmergencyAccessDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access_request = decide_emergency_access(
            request=access_request,
            approve=serializer.validated_data["approve"],
            decided_by=request.user,
            grant_duration=timedelta(hours=serializer.validated_data["grant_duration_hours"]),
        )
        return Response(EmergencyAccessRequestReadSerializer(access_request).data)


class MatterMessageListView(APIView):
    """A matter's private message thread, from the firm side."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = get_accessible_matter(
            organization_id=membership.organization_id, membership=membership, matter_id=matter_id
        )
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(MatterMessageSerializer(matter.messages.all(), many=True).data)

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        matter = get_accessible_matter(
            organization_id=membership.organization_id, membership=membership, matter_id=matter_id
        )
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = MatterMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = post_matter_message(
            matter=matter,
            author=request.user,
            author_is_client=False,
            body=serializer.validated_data["body"],
        )
        return Response(MatterMessageSerializer(message).data, status=status.HTTP_201_CREATED)


class FirmPracticeAreaListView(APIView):
    """GET: the firm's own practice areas. POST {name}: add one (or return the existing one with
    the same name). Areas already in the shared list can't be duplicated here."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        areas = FirmPracticeArea.objects.for_organization(membership.organization_id).filter(
            is_active=True
        )
        return Response(FirmPracticeAreaSerializer(areas, many=True).data)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="matter.create"):
            return Response({"detail": "Matter access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = FirmPracticeAreaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = " ".join(serializer.validated_data["name"].split())
        folded = name.casefold()
        shared = PracticeArea.objects.filter(is_active=True).only("display_name")
        if any(area.display_name.casefold() == folded for area in shared):
            return Response(
                {"detail": "This area is already in the list."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        existing = next(
            (
                area
                for area in FirmPracticeArea.objects.for_organization(membership.organization_id)
                if area.name.casefold() == folded
            ),
            None,
        )
        if existing is not None:
            if not existing.is_active:
                existing.is_active = True
                existing.save(update_fields=["is_active"])
            return Response(FirmPracticeAreaSerializer(existing).data)
        area = FirmPracticeArea.objects.create(
            organization=membership.organization, name=name, created_by=request.user
        )
        record_audit_event(
            action="matter.firm_practice_area_created",
            resource_type="firm_practice_area",
            resource_id=area.id,
            organization_id=membership.organization_id,
            actor_id=request.user.id,
            metadata={"name": name},
        )
        return Response(FirmPracticeAreaSerializer(area).data, status=status.HTTP_201_CREATED)
