from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Jurisdiction
from .serializers import JurisdictionSerializer


class JurisdictionListView(APIView):
    """Reference catalog, not sensitive data — public so the directory's state filter and
    the home page's anonymous search widget work for visitors who aren't signed in."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        jurisdictions = Jurisdiction.objects.filter(is_active=True)
        return Response(JurisdictionSerializer(jurisdictions, many=True).data)
