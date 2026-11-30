import uuid

from django.core.exceptions import ValidationError
from django.db import models
from rest_framework import permissions, status
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.jurisdictions.geography import division_and_descendant_ids, get_division
from apps.jurisdictions.models import City, Country, Jurisdiction
from apps.jurisdictions.services import get_country, request_language_code
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission
from apps.scheduling.models import SchedulingProfile

from .conflicts import screen_inquiry
from .models import (
    DirectoryInquiry,
    LegalProfessional,
    PracticeArea,
    ProfessionalCredential,
    ProfessionalType,
)
from .selectors import get_own_profile
from .serializers import (
    DirectoryInquiryAcceptSerializer,
    DirectoryInquiryCreateSerializer,
    DirectoryInquiryDeclineSerializer,
    DirectoryInquirySerializer,
    LegalProfessionalCreateSerializer,
    LegalProfessionalSerializer,
    PracticeAreaSelectionSerializer,
    PracticeAreaSerializer,
    ProfessionalCredentialCreateSerializer,
    ProfessionalCredentialSerializer,
    ProfessionalPreferenceSerializer,
    ProfessionalProfileUpdateSerializer,
    ProfessionalTypeChangeSerializer,
    ProfessionalTypeSerializer,
    PublicProfessionalSerializer,
    ServiceGuideSerializer,
)
from .services import (
    ConflictsFoundError,
    accept_directory_inquiry,
    create_directory_inquiry,
    create_legal_professional,
    decline_directory_inquiry,
    delete_credential,
    professional_types_for_country,
    set_practice_areas,
    submit_credential,
    update_preferences,
    update_professional_type,
    update_profile_fields,
    verified_credentials_q,
)

MAX_CREDENTIALS_PER_PROFILE = 20


class InquiryThrottle(UserRateThrottle):
    """Caps consultation requests per account so a prospect cannot flood firms."""

    scope = "directory_inquiry"
    rate = "10/hour"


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


def _services_queryset():
    listed = models.Count(
        "professional_links__legal_professional",
        filter=models.Q(
            professional_links__legal_professional__is_public_listed=True,
            professional_links__legal_professional__organization__is_active=True,
        ),
        distinct=True,
    )
    return PracticeArea.objects.filter(is_active=True).annotate(listed_professionals=listed)


class ServiceGuideListView(APIView):
    """Public Legal Services index: every practice area with its general guide and how many
    directory-listed professionals offer it."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        serializer = ServiceGuideSerializer(
            _services_queryset(), many=True, context={"language": request_language_code(request)}
        )
        return Response(serializer.data)


class ServiceGuideDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, code):
        area = _services_queryset().filter(code=code.upper()).first()
        if area is None:
            return Response({"detail": "Service not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ServiceGuideSerializer(
            area, context={"language": request_language_code(request)}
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
        if "city_id" in fields:
            city_id = fields.pop("city_id")
            city = City.objects.filter(id=city_id, is_active=True).first() if city_id else None
            if city_id and (city is None or city.country_id != membership.organization.country_id):
                return Response(
                    {"detail": "Choose a city in your organization's country."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            fields["city"] = city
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


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


class DirectoryPagination(LimitOffsetPagination):
    default_limit = 20
    max_limit = 50


def _truthy(value: str | None) -> bool:
    return (value or "").lower() in {"1", "true", "yes"}


class PublicDirectoryListView(APIView):
    """The public lawyer/firm directory: anyone can browse it, no account required.

    Paginated (`limit`/`offset`, max 50). Filters: country, language, practice_area,
    professional_type, jurisdiction, `verified=1` (a VERIFIED, unexpired credential),
    `bookable=1` (accepts online booking) and free-text `q` across the professional's name,
    firm, title, bio, location and practice areas. Verified profiles sort first."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        params = request.query_params
        verified_exists = models.Exists(
            ProfessionalCredential.objects.filter(
                verified_credentials_q(), legal_professional=models.OuterRef("pk")
            )
        )
        bookable_exists = models.Exists(
            SchedulingProfile.objects.filter(
                membership__organization_id=models.OuterRef("organization_id"),
                membership__user_id=models.OuterRef("user_id"),
                membership__is_active=True,
                accepts_online_booking=True,
            )
        )
        profiles = (
            LegalProfessional.objects.filter(is_public_listed=True, organization__is_active=True)
            .annotate(
                has_verified_credential=verified_exists, accepts_online_booking=bookable_exists
            )
            .select_related(
                "organization",
                "professional_type",
                "default_jurisdiction",
                "user",
                "city__division",
            )
            .prefetch_related(
                "practice_areas__practice_area",
                "spoken_languages",
                models.Prefetch(
                    "credentials",
                    queryset=ProfessionalCredential.objects.filter(verified_credentials_q()),
                    to_attr="verified_credential_list",
                ),
            )
        )
        country = None
        if country_code := params.get("country"):
            profiles = profiles.filter(organization__country_id=country_code.upper())
            country = Country.objects.filter(code=country_code.upper()).first()
        if country is not None and (division_value := params.get("division")):
            division = get_division(country, division_value)
            if division is None:
                profiles = profiles.none()
            else:
                # A place filter: the professional's city lies inside the division, or (legacy
                # US listings without a city) their stated state is that division's jurisdiction.
                in_place = models.Q(city__division_id__in=division_and_descendant_ids(division))
                if division.legal_jurisdiction_id:
                    in_place |= models.Q(
                        city__isnull=True, default_jurisdiction_id=division.legal_jurisdiction_id
                    )
                profiles = profiles.filter(in_place)
        if city_id := params.get("city"):
            profiles = profiles.filter(city_id=city_id) if _is_uuid(city_id) else profiles.none()
        if language_code := params.get("language"):
            profiles = profiles.filter(spoken_languages__code=language_code.lower())
        if practice_area_code := params.get("practice_area"):
            profiles = profiles.filter(practice_areas__practice_area__code=practice_area_code)
        if professional_type_code := params.get("professional_type"):
            profiles = profiles.filter(professional_type__code=professional_type_code)
        if jurisdiction_code := params.get("jurisdiction"):
            profiles = profiles.filter(default_jurisdiction__code=jurisdiction_code)
        if _truthy(params.get("verified")):
            profiles = profiles.filter(has_verified_credential=True)
        if _truthy(params.get("bookable")):
            profiles = profiles.filter(accepts_online_booking=True)
        if query := (params.get("q") or "").strip()[:100]:
            text = models.Q()
            for term in query.split()[:5]:
                text &= (
                    models.Q(user__first_name__icontains=term)
                    | models.Q(user__last_name__icontains=term)
                    | models.Q(organization__name__icontains=term)
                    | models.Q(display_title__icontains=term)
                    | models.Q(bio__icontains=term)
                    | models.Q(public_location__icontains=term)
                    | models.Q(practice_areas__practice_area__display_name__icontains=term)
                )
            profiles = profiles.filter(text)
        # M2M filters can repeat rows; one distinct() at the end, then a stable order.
        profiles = profiles.distinct().order_by(
            "-has_verified_credential", "-accepts_online_booking", "organization__name", "id"
        )
        paginator = DirectoryPagination()
        page = paginator.paginate_queryset(profiles, request, view=self)
        return paginator.get_paginated_response(
            PublicProfessionalSerializer(
                page, many=True, context={"language": request_language_code(request)}
            ).data
        )


class DirectoryInquiryCreateView(APIView):
    """Submits a consultation request to one directory-listed professional.

    Anyone can research and search the directory anonymously; booking a consultation
    requires an account, so the request carries a real, verified contact (the account's
    own email) instead of a value anonymous visitors could fill in with anything."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [InquiryThrottle]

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
        ).select_related("legal_professional__user", "practice_area")
        return Response(DirectoryInquirySerializer(inquiries, many=True).data)


class DirectoryInquiryConflictsView(APIView):
    """Conflict screen for one inquiry, against this firm's own records only."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, inquiry_id):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.view"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        inquiry = DirectoryInquiry.objects.filter(
            id=inquiry_id, organization=membership.organization
        ).first()
        if inquiry is None:
            return Response({"detail": "Inquiry not found."}, status=status.HTTP_404_NOT_FOUND)
        hits = screen_inquiry(inquiry)
        return Response(
            {
                "searched": [inquiry.name, *inquiry.other_parties],
                "conflicts": [hit.as_dict() for hit in hits if hit.severity == "conflict"],
                "info": [hit.as_dict() for hit in hits if hit.severity == "info"],
                "notice": (
                    "Automated name screen of this firm's JusticeOS records only. A clean "
                    "result is not a clearance; apply your own conflict procedures."
                ),
            }
        )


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
        serializer = DirectoryInquiryAcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            accept_directory_inquiry(
                inquiry=inquiry,
                accepted_by=request.user,
                conflicts_reviewed=serializer.validated_data["conflicts_reviewed"],
            )
        except ConflictsFoundError as error:
            return Response(
                {"detail": error.messages[0], "code": "conflicts_found", "conflicts": error.hits},
                status=status.HTTP_409_CONFLICT,
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        inquiry.refresh_from_db()
        return Response(DirectoryInquirySerializer(inquiry).data)


class DirectoryInquiryDeclineView(APIView):
    """Firm action: closes an inquiry without creating a client."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, inquiry_id):
        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.view"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        inquiry = DirectoryInquiry.objects.filter(
            id=inquiry_id, organization=membership.organization
        ).first()
        if inquiry is None:
            return Response({"detail": "Inquiry not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DirectoryInquiryDeclineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            decline_directory_inquiry(
                inquiry=inquiry,
                declined_by=request.user,
                reason=serializer.validated_data["reason"],
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        inquiry.refresh_from_db()
        return Response(DirectoryInquirySerializer(inquiry).data)


def _own_profile(request) -> LegalProfessional | None:
    membership = _active_membership(request)
    if membership is None:
        return None
    return get_own_profile(organization=membership.organization, user=request.user)


class MyCredentialsView(APIView):
    """The signed-in professional's own credential claims. New claims always start PENDING;
    only platform staff can verify them (Django admin), so nothing here can set a status."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile = _own_profile(request)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        credentials = profile.credentials.select_related("jurisdiction")
        return Response(ProfessionalCredentialSerializer(credentials, many=True).data)

    def post(self, request):
        profile = _own_profile(request)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        if profile.credentials.count() >= MAX_CREDENTIALS_PER_PROFILE:
            return Response(
                {"detail": "Credential limit reached; remove one first."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = ProfessionalCredentialCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        credential = submit_credential(
            legal_professional=profile, submitted_by=request.user, **serializer.validated_data
        )
        return Response(
            ProfessionalCredentialSerializer(credential).data, status=status.HTTP_201_CREATED
        )


class MyCredentialDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, credential_id):
        profile = _own_profile(request)
        credential = (
            profile.credentials.filter(id=credential_id).first() if profile is not None else None
        )
        if credential is None:
            return Response({"detail": "Credential not found."}, status=status.HTTP_404_NOT_FOUND)
        delete_credential(credential=credential, deleted_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TriageThrottle(UserRateThrottle):
    """AI triage may call a paid provider; cap it per user."""

    scope = "ai_triage"
    rate = "30/hour"


class DirectoryInquiryTriageView(APIView):
    """Firm-side AI triage suggestion for one inquiry (advisory, NEEDS_REVIEW)."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [TriageThrottle]

    def post(self, request, inquiry_id):
        from apps.ai.providers import AIProviderError
        from apps.ai.triage import triage_inquiry

        membership = _active_membership(request)
        if membership is None or not has_permission(
            membership=membership, permission_code="client.view"
        ):
            return Response({"detail": "Client access denied."}, status=status.HTTP_403_FORBIDDEN)
        inquiry = (
            DirectoryInquiry.objects.filter(id=inquiry_id, organization=membership.organization)
            .select_related("practice_area")
            .first()
        )
        if inquiry is None:
            return Response({"detail": "Inquiry not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            triage_inquiry(inquiry=inquiry, membership=membership, user=request.user)
        except AIProviderError as error:
            return Response(
                {"detail": error.public_message, "retryable": error.retryable},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        inquiry.refresh_from_db()
        return Response(DirectoryInquirySerializer(inquiry).data)
