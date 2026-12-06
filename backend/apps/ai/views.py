from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.matters.policies import has_matter_access
from apps.matters.selectors import for_organization as matters_for_organization
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .legal_sources import (
    JurisdictionRequired,
    jurisdiction_options,
    resolve_governing_jurisdiction,
)
from .models import AIOutput
from .providers import AIProviderError
from .serializers import (
    AIOutputSerializer,
    ApprovalDecisionSerializer,
    AskQuestionSerializer,
    JurisdictionOptionSerializer,
)
from .services import approve_ai_output, ask_matter_question

_OUTPUT_RELATED = ("execution__jurisdiction",)
_OUTPUT_PREFETCH = ("citations__legal_source_chunk__source__jurisdiction",)


def _validation_detail(error: ValidationError):
    return error.message_dict if hasattr(error, "error_dict") else {"detail": error.messages}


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


class MatterAskView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, matter_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="ai.query"):
            return Response({"detail": "AI access denied."}, status=status.HTTP_403_FORBIDDEN)
        matter = _accessible_matter(membership, matter_id)
        if matter is None:
            return Response({"detail": "Matter not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = AskQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            output = ask_matter_question(
                membership=membership,
                matter=matter,
                user=request.user,
                query=serializer.validated_data["query"],
                jurisdiction_code=serializer.validated_data["jurisdiction"],
            )
        except JurisdictionRequired as error:
            return Response(
                {
                    "code": "jurisdiction_required",
                    "detail": error.public_message,
                    "options": JurisdictionOptionSerializer(
                        jurisdiction_options(matter=matter), many=True
                    ).data,
                },
                status=status.HTTP_409_CONFLICT,
            )
        except ValidationError as error:
            return Response(_validation_detail(error), status=status.HTTP_400_BAD_REQUEST)
        except AIProviderError as error:
            return Response(
                {"detail": error.public_message, "retryable": error.retryable},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        output = (
            AIOutput.objects.select_related(*_OUTPUT_RELATED)
            .prefetch_related(*_OUTPUT_PREFETCH)
            .get(id=output.id)
        )
        return Response(AIOutputSerializer(output).data, status=status.HTTP_201_CREATED)


class MatterJurisdictionView(APIView):
    """The governing jurisdiction the assistant will use for a matter, and the choices."""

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
        current = resolve_governing_jurisdiction(matter=matter)
        return Response(
            {
                "current": JurisdictionOptionSerializer(current).data if current else None,
                "options": JurisdictionOptionSerializer(
                    jurisdiction_options(matter=matter), many=True
                ).data,
            }
        )


class MatterOutputListView(APIView):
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
        outputs = (
            AIOutput.objects.filter(organization_id=membership.organization_id, matter=matter)
            .select_related(*_OUTPUT_RELATED)
            .prefetch_related(*_OUTPUT_PREFETCH)
        )
        return Response(AIOutputSerializer(outputs, many=True).data)


class AIOutputApprovalView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, output_id):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="ai.approve"):
            return Response(
                {"detail": "AI approval access denied."}, status=status.HTTP_403_FORBIDDEN
            )
        output = (
            AIOutput.objects.filter(organization_id=membership.organization_id, id=output_id)
            .select_related("matter")
            .first()
        )
        if output is None:
            return Response({"detail": "AI output not found."}, status=status.HTTP_404_NOT_FOUND)
        if output.matter is not None and not has_matter_access(
            membership=membership, matter=output.matter
        ):
            return Response({"detail": "AI output not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ApprovalDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            output = approve_ai_output(
                output=output, decided_by=request.user, **serializer.validated_data
            )
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AIOutputSerializer(output).data)
