from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import AuditEvent
from .serializers import AuditEventSerializer


class AuditEventListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        scope = getattr(request, "tenant_scope", None)
        membership = (
            None
            if scope is None
            else OrganizationMembership.objects.select_related("role")
            .filter(id=scope.membership_id, user=request.user, is_active=True)
            .first()
        )
        if membership is None or not has_permission(
            membership=membership, permission_code="audit.view"
        ):
            return Response({"detail": "Audit access denied."}, status=status.HTTP_403_FORBIDDEN)
        events = (
            AuditEvent.objects.filter(organization_id=scope.organization_id)
            .select_related("actor")
            .order_by("-timestamp")
        )
        action = request.query_params.get("action")
        if action:
            events = events.filter(action=action)
        if prefix := request.query_params.get("area"):
            events = events.filter(action__startswith=f"{prefix}.")
        if actor := request.query_params.get("actor"):
            events = events.filter(actor_id=actor)
        return Response(AuditEventSerializer(events[:100], many=True).data)
