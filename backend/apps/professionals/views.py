from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMembership

from .models import PracticeArea, ProfessionalType
from .selectors import get_own_profile
from .serializers import (
    LegalProfessionalCreateSerializer,
    LegalProfessionalSerializer,
    PracticeAreaSelectionSerializer,
    PracticeAreaSerializer,
    ProfessionalPreferenceSerializer,
    ProfessionalTypeChangeSerializer,
    ProfessionalTypeSerializer,
)
from .services import (
    create_legal_professional,
    set_practice_areas,
    update_preferences,
    update_professional_type,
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


class ProfessionalTypeListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        types = ProfessionalType.objects.filter(is_active=True)
        return Response(ProfessionalTypeSerializer(types, many=True).data)


class PracticeAreaListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        areas = PracticeArea.objects.filter(is_active=True)
        return Response(PracticeAreaSerializer(areas, many=True).data)


class MyProfessionalProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        profile = get_own_profile(organization=membership.organization, user=request.user)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(LegalProfessionalSerializer(profile).data)

    def post(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        serializer = LegalProfessionalCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        professional_type = ProfessionalType.objects.filter(
            id=serializer.validated_data["professional_type_id"], is_active=True
        ).first()
        if professional_type is None:
            return Response(
                {"detail": "Professional type not found."}, status=status.HTTP_404_NOT_FOUND
            )
        try:
            profile = create_legal_professional(
                organization=membership.organization,
                user=request.user,
                professional_type=professional_type,
            )
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        if display_title := serializer.validated_data.get("display_title"):
            profile.display_title = display_title
            profile.save(update_fields=["display_title", "updated_at"])
        return Response(LegalProfessionalSerializer(profile).data, status=status.HTTP_201_CREATED)


class MyProfessionalTypeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        profile = get_own_profile(organization=membership.organization, user=request.user)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ProfessionalTypeChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_type = ProfessionalType.objects.filter(
            id=serializer.validated_data["professional_type_id"], is_active=True
        ).first()
        if new_type is None:
            return Response(
                {"detail": "Professional type not found."}, status=status.HTTP_404_NOT_FOUND
            )
        profile = update_professional_type(
            legal_professional=profile, new_type=new_type, changed_by=request.user
        )
        return Response(LegalProfessionalSerializer(profile).data)


class MyPracticeAreasView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        profile = get_own_profile(organization=membership.organization, user=request.user)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = PracticeAreaSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        set_practice_areas(
            legal_professional=profile,
            practice_area_ids=serializer.validated_data["practice_area_ids"],
            primary_id=serializer.validated_data.get("primary_id"),
        )
        profile.refresh_from_db()
        return Response(LegalProfessionalSerializer(profile).data)


class MyProfessionalPreferenceView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        profile = get_own_profile(organization=membership.organization, user=request.user)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ProfessionalPreferenceSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        preference = update_preferences(legal_professional=profile, **serializer.validated_data)
        return Response(ProfessionalPreferenceSerializer(preference).data)
