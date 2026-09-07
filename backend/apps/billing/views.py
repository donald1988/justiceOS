from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import SubscriptionPlan
from .serializers import (
    OrganizationSubscriptionSerializer,
    SubscribeSerializer,
    SubscriptionPlanSerializer,
)
from .services import cancel_subscription, current_subscription, seat_usage, subscribe_organization


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


class SubscriptionPlanListView(APIView):
    """Public pricing catalog; no authentication required so prospects can see plans."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        plans = SubscriptionPlan.objects.filter(is_active=True)
        return Response(SubscriptionPlanSerializer(plans, many=True).data)


class OrganizationSubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        subscription = current_subscription(organization=membership.organization)
        payload = OrganizationSubscriptionSerializer(subscription).data
        payload["seats_used"] = seat_usage(organization=membership.organization)
        return Response(payload)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="organization.billing_manage"):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = SubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            subscription = subscribe_organization(
                organization=membership.organization,
                plan_code=serializer.validated_data["plan_code"],
                actor=request.user,
            )
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrganizationSubscriptionSerializer(subscription).data)


class SubscriptionCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        if not has_permission(membership=membership, permission_code="organization.billing_manage"):
            return Response({"detail": "Billing access denied."}, status=status.HTTP_403_FORBIDDEN)
        subscription = cancel_subscription(organization=membership.organization, actor=request.user)
        return Response(OrganizationSubscriptionSerializer(subscription).data)
