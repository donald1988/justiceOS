from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMembership

from .serializers import NextBestActionSerializer
from .services import next_best_actions


def _active_membership(request):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None
    return (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )


class NextBestActionListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        actions = next_best_actions(membership=membership)
        return Response(NextBestActionSerializer(actions, many=True).data)
