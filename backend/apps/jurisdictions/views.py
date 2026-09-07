from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Jurisdiction
from .serializers import JurisdictionSerializer


class JurisdictionListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        jurisdictions = Jurisdiction.objects.filter(is_active=True)
        return Response(JurisdictionSerializer(jurisdictions, many=True).data)
