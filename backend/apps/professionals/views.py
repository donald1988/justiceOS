from django.core.exceptions import ValidationError
from django.db import models
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jurisdictions.models import Jurisdiction
from apps.jurisdictions.services import get_country, request_language_code
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .models import DirectoryInquiry, LegalProfessional, PracticeArea, ProfessionalType
from .selectors import get_own_profile
from .serializers import (
    DirectoryInquiryCreateSerializer,
    DirectoryInquirySerializer,
    LegalProfessionalCreateSerializer,
    LegalProfessionalSerializer,
    PracticeAreaSelectionSerializer,
    PracticeAreaSerializer,
    ProfessionalPreferenceSerializer,
    ProfessionalProfileUpdateSerializer,
    ProfessionalTypeChangeSerializer,
    ProfessionalTypeSerializer,
    PublicProfessionalSerializer,
)
from .services import (
    accept_directory_inquiry,
    create_directory_inquiry,
    create_legal_professional,
    professional_types_for_country,
    set_practice_areas,
    update_preferences,
    update_professional_type,
    update_profile_fields,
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
    """Reference catalog — public so the directory's category filter and the home page's
    anonymous search widget work for visitors who aren't signed in."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        """`?country=CM` returns universal types plus CM/civil-/mixed-law specific ones."""
        try:
            country = get_country(request.query_params.get("country"))
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        types = professional_types_for_country(country).prefetch_related(
            "legal_systems", "countries"
        )
        serializer = ProfessionalTypeSerializer(
            types, many=True, context={"language": request_language_code(request)}
        )
        return Response(serializer.data)


class PracticeAreaListView(APIView):
    """Reference catalog, not sensitive data — public so the directory filter works
    for anonymous visitors too."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        areas = PracticeArea.objects.filter(is_active=True)
        serializer = PracticeAreaSerializer(
            areas, many=True, context={"language": request_language_code(request)}
        )
        return Response(serializer.data)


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
                preferred_language=serializer.validated_data.get("preferred_language", ""),
                spoken_languages=serializer.validated_data.get("spoken_languages"),
            )
        except ValidationError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        if display_title := serializer.validated_data.get("display_title"):
            profile.display_title = display_title
            profile.save(update_fields=["display_title", "updated_at"])
        return Response(LegalProfessionalSerializer(profile).data, status=status.HTTP_201_CREATED)

    def patch(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response(
                {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
            )
        profile = get_own_profile(organization=membership.organization, user=request.user)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ProfessionalProfileUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        fields = dict(serializer.validated_data)
        if "default_jurisdiction_id" in fields:
            jurisdiction_id = fields.pop("default_jurisdiction_id")
            fields["default_jurisdiction"] = (
                Jurisdiction.objects.filter(id=jurisdiction_id, is_active=True).first()
                if jurisdiction_id
                else None
            )
        try:
            profile = update_profile_fields(legal_professional=profile, **fields)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(LegalProfessionalSerializer(profile).data)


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


class PublicDirectoryListView(APIView):
    """The public lawyer/firm directory: anyone can browse it, no account required."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        profiles = (
            LegalProfessional.objects.filter(is_public_listed=True, organization__is_active=True)
            .select_related("organization", "professional_type", "default_jurisdiction")
            .prefetch_related("practice_areas__practice_area", "spoken_languages")
        )
        if country_code := request.query_params.get("country"):
            profiles = profiles.filter(organization__country_id=country_code.upper())
        if language_code := request.query_params.get("language"):
            profiles = profiles.filter(spoken_languages__code=language_code.lower()).distinct()
        practice_area_code = request.query_params.get("practice_area")
        if practice_area_code:
            profiles = profiles.filter(
                practice_areas__practice_area__code=practice_area_code
            ).distinct()
        professional_type_code = request.query_params.get("professional_type")
        if professional_type_code:
            profiles = profiles.filter(professional_type__code=professional_type_code)
        jurisdiction_code = request.query_params.get("jurisdiction")
        if jurisdiction_code:
            profiles = profiles.filter(default_jurisdiction__code=jurisdiction_code)
        query = request.query_params.get("q")
        if query:
            profiles = profiles.filter(
                models.Q(organization__name__icontains=query)
                | models.Q(public_location__icontains=query)
            ).distinct()
        return Response(PublicProfessionalSerializer(profiles, many=True).data)


class DirectoryInquiryCreateView(APIView):
    """Submits a consultation request to one directory-listed professional.

    Anyone can research and search the directory anonymously; booking a consultation
    requires an account, so the request carries a real, verified contact (the account's
    own email) instead of a value anonymous visitors could fill in with anything."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, professional_id):
        professional = LegalProfessional.objects.filter(
            id=professional_id, is_public_listed=True, organization__is_active=True
        ).first()
        if professional is None:
            return Response({"detail": "Listing not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DirectoryInquiryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        create_directory_inquiry(
            legal_professional=professional,
            requested_by=request.user,
            **serializer.validated_data,
        )
        return Response({"detail": "Your request has been sent."}, status=status.HTTP_201_CREATED)


class DirectoryInquiryListView(APIView):
    """Inquiries received by the caller's active organization, for the firm to follow up on."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.view"
        ):
            return Response({"detail": "No active organization."}, status=status.HTTP_403_FORBIDDEN)
        inquiries = DirectoryInquiry.objects.filter(
            organization=membership.organization
        ).select_related("legal_professional__user")
        return Response(DirectoryInquirySerializer(inquiries, many=True).data)


class DirectoryInquiryAcceptView(APIView):
    """Firm action: turns a directory inquiry into a real client with immediate portal
    access, rather than a separate client-record-then-invite round trip."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, inquiry_id):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.create"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        inquiry = DirectoryInquiry.objects.filter(
            id=inquiry_id, organization=membership.organization
        ).first()
        if inquiry is None:
            return Response({"detail": "Inquiry not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            accept_directory_inquiry(inquiry=inquiry, accepted_by=request.user)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        inquiry.refresh_from_db()
        return Response(DirectoryInquirySerializer(inquiry).data)
