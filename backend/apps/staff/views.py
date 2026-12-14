"""The JusticeOS team (/api/v1/staff/team/...). Platform administrators only; rules live in
services.py."""

from django.core.exceptions import ValidationError
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing import subscriptions

from . import services
from .roles import is_platform_admin


class IsPlatformAdmin(permissions.BasePermission):
    def has_permission(self, request, view) -> bool:
        return is_platform_admin(request.user)


class AddMemberSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150, allow_blank=True, required=False, default="")
    last_name = serializers.CharField(max_length=150, allow_blank=True, required=False, default="")
    roles = serializers.ListField(child=serializers.CharField(max_length=32), allow_empty=False)


class RolesSerializer(serializers.Serializer):
    roles = serializers.ListField(child=serializers.CharField(max_length=32), allow_empty=False)


def _run(action):
    try:
        action()
    except PermissionError as error:
        return Response({"detail": str(error)}, status=status.HTTP_403_FORBIDDEN)
    except ValidationError as error:
        return Response({"detail": " ".join(error.messages)}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"team": services.team()})


class PaymentSerializer(serializers.Serializer):
    method = serializers.CharField(max_length=16)
    reference = serializers.CharField(max_length=128, allow_blank=True, required=False, default="")
    note = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")


class WaiveSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=500)


class PlanSerializer(serializers.Serializer):
    plan_code = serializers.CharField(max_length=32)


def _billing(action):
    try:
        action()
    except PermissionError as error:
        return Response({"detail": str(error)}, status=status.HTTP_403_FORBIDDEN)
    except ValidationError as error:
        return Response({"detail": " ".join(error.messages)}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"detail": "Saved."})


class ChargePaidView(APIView):
    """Records a subscription payment received outside the app (transfer, mobile money...)."""

    permission_classes = [IsPlatformAdmin]

    def post(self, request, charge_id):
        data = PaymentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return _billing(
            lambda: subscriptions.mark_paid(
                actor=request.user, charge_id=charge_id, **data.validated_data
            )
        )


class ChargeWaiveView(APIView):
    permission_classes = [IsPlatformAdmin]

    def post(self, request, charge_id):
        data = WaiveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return _billing(
            lambda: subscriptions.waive(
                actor=request.user, charge_id=charge_id, **data.validated_data
            )
        )


class FirmPlanView(APIView):
    """A platform administrator moves a firm to another plan (e.g. a negotiated Enterprise deal)."""

    permission_classes = [IsPlatformAdmin]

    def post(self, request, organization_id):
        data = PlanSerializer(data=request.data)
        data.is_valid(raise_exception=True)

        def change():
            from apps.billing.services import subscribe_organization
            from apps.organizations.models import Organization

            services.require_platform_admin(request.user)
            organization = Organization.objects.filter(id=organization_id).first()
            if organization is None:
                raise ValidationError("Firm not found.")
            subscribe_organization(
                organization=organization,
                plan_code=data.validated_data["plan_code"],
                actor=request.user,
            )

        return _billing(change)


class TeamView(APIView):
    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        return Response({"team": services.team()})

    def post(self, request):
        data = AddMemberSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return _run(lambda: services.add_member(actor=request.user, **data.validated_data))


class TeamMemberView(APIView):
    permission_classes = [IsPlatformAdmin]

    def patch(self, request, user_id):
        data = RolesSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        return _run(
            lambda: services.change_roles(
                actor=request.user, user_id=user_id, roles=data.validated_data["roles"]
            )
        )

    def delete(self, request, user_id):
        return _run(lambda: services.remove_member(actor=request.user, user_id=user_id))
