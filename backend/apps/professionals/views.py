import uuid

from django.core.exceptions import ValidationError
from django.db import models
from rest_framework import permissions, status
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.jurisdictions.models import AdministrativeDivision, City, Country, Jurisdiction
from apps.jurisdictions.services import get_country, request_language_code
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from .conflicts import screen_inquiry
from .directory import firm_public_profile, search_firms, search_professionals
from .models import (
    DirectoryInquiry,
    LegalProfessional,
    Office,
    PracticeArea,
    ProfessionalType,
)
from .selectors import get_own_profile
from .serializers import (
    DirectoryInquiryAcceptSerializer,
    DirectoryInquiryCreateSerializer,
    DirectoryInquiryDeclineSerializer,
    DirectoryInquirySerializer,
    FirmProfileSerializer,
    FirmSerializer,
    LegalProfessionalCreateSerializer,
    LegalProfessionalSerializer,
    MatchRequestSerializer,
    OfficeSerializer,
    OfficeWriteSerializer,
    PracticeAreaSelectionSerializer,
    PracticeAreaSerializer,
    ProfessionalCredentialCreateSerializer,
    ProfessionalCredentialSerializer,
    ProfessionalPreferenceSerializer,
    ProfessionalProfileUpdateSerializer,
    ProfessionalTypeChangeSerializer,
    ProfessionalTypeSerializer,
    PublicProfessionalSerializer,
    ServiceAreaSerializer,
    ServiceAreaWriteSerializer,
    ServiceGuideSerializer,
)
from .services import (
    ConflictsFoundError,
    accept_directory_inquiry,
    add_service_area,
    area_name,
    area_terminology,
    create_directory_inquiry,
    create_legal_professional,
    decline_directory_inquiry,
    delete_credential,
    delete_office,
    professional_types_for_country,
    save_office,
    set_practice_areas,
    set_professional_offices,
    submit_credential,
    unavailable_area_ids,
    update_firm_public_profile,
    update_preferences,
    update_professional_type,
    update_profile_fields,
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
        """`?country=CM` hides areas not offered there and uses the country's local terms."""
        context = _area_context(request)
        areas = PracticeArea.objects.filter(is_active=True).exclude(id__in=_unavailable(context))
        return Response(PracticeAreaSerializer(areas, many=True, context=context).data)


def _area_context(request) -> dict:
    country = (request.query_params.get("country") or "").upper()[:2]
    return {
        "language": request_language_code(request),
        "country": country if Country.objects.filter(code=country).exists() else "",
        "terminology": area_terminology(),
    }


def _unavailable(context) -> list:
    if not context["country"]:
        return []
    return unavailable_area_ids(context["country"], context["terminology"])


def _services_queryset(context=None):
    listed_filter = models.Q(
        professional_links__legal_professional__is_public_listed=True,
        professional_links__legal_professional__organization__is_active=True,
    )
    queryset = PracticeArea.objects.filter(is_active=True)
    if context and context["country"]:
        # Count professionals based in, or offering services in, the selected country.
        country = context["country"]
        listed_filter &= models.Q(
            professional_links__legal_professional__organization__country_id=country
        ) | models.Q(professional_links__legal_professional__service_areas__country_id=country)
        queryset = queryset.exclude(id__in=_unavailable(context))
    listed = models.Count(
        "professional_links__legal_professional", filter=listed_filter, distinct=True
    )
    return queryset.annotate(listed_professionals=listed)


class ServiceGuideListView(APIView):
    """Public Legal Services index: every practice area with its general guide and how many
    directory-listed professionals offer it."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        context = _area_context(request)
        serializer = ServiceGuideSerializer(_services_queryset(context), many=True, context=context)
        return Response(serializer.data)


class ServiceGuideDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, code):
        context = _area_context(request)
        area = _services_queryset(context).filter(code=code.upper()).first()
        if area is None:
            return Response({"detail": "Service not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ServiceGuideSerializer(area, context=context).data)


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
        if "office_ids" in fields:
            try:
                set_professional_offices(
                    legal_professional=profile, office_ids=fields.pop("office_ids")
                )
            except ValidationError as error:
                return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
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
    """The public lawyer directory: anyone can browse it, no account required.

    Paginated (`limit`/`offset`, max 50). Filters (see `directory.search_professionals`):
    country, division, city, language, practice_area, professional_type, jurisdiction,
    licensed_in (verified credential), consultation (in_person|virtual), verified, bookable, q.
    In a place search, professionals located there come before those who only serve it."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        profiles = search_professionals(request.query_params)
        paginator = DirectoryPagination()
        page = paginator.paginate_queryset(profiles, request, view=self)
        return paginator.get_paginated_response(
            PublicProfessionalSerializer(
                page,
                many=True,
                context={
                    "language": request_language_code(request),
                    "terminology": area_terminology(),
                },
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
        try:
            create_directory_inquiry(
                legal_professional=professional,
                requested_by=request.user,
                **serializer.validated_data,
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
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
        ).select_related(
            "legal_professional__user", "practice_area", "matter_jurisdiction", "intake_template"
        )
        return Response(
            DirectoryInquirySerializer(
                inquiries, many=True, context={"language": request_language_code(request)}
            ).data
        )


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


# --- law firms (public) -----------------------------------------------------------------------


def _firm_extras(firm_ids, *, language: str = "en", terminology: dict | None = None) -> dict:
    """Aggregates over each firm's *publicly listed* professionals only."""
    extras: dict = {}
    listed = search_professionals({}).filter(organization_id__in=list(firm_ids))
    for profile in listed:
        entry = extras.setdefault(
            profile.organization_id,
            {
                "practice_areas": [],
                "languages": [],
                "verified": 0,
                "bookable": False,
                "team_count": 0,
            },
        )
        entry["team_count"] += 1
        entry["verified"] += int(bool(profile.has_verified_credential))
        entry["bookable"] = entry["bookable"] or bool(profile.accepts_online_booking)
        for link in profile.practice_areas.all():
            name = area_name(
                link.practice_area,
                language=language,
                country_code=profile.organization.country_id,
                terminology=terminology or {},
            )
            if name not in entry["practice_areas"]:
                entry["practice_areas"].append(name)
        for language in profile.spoken_languages.all():
            if language.code not in entry["languages"]:
                entry["languages"].append(language.code)
    return extras


class FirmListView(APIView):
    """Public law-firm search; accepts the same filters as the lawyer directory."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        paginator = DirectoryPagination()
        page = paginator.paginate_queryset(search_firms(request.query_params), request, view=self)
        language, terminology = request_language_code(request), area_terminology()
        context = {
            "language": language,
            "terminology": terminology,
            "extras": _firm_extras(
                (firm.id for firm in page), language=language, terminology=terminology
            ),
        }
        return paginator.get_paginated_response(
            FirmSerializer(page, many=True, context=context).data
        )


class FirmDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, firm_id):
        firm = firm_public_profile(firm_id)
        if firm is None:
            return Response({"detail": "Firm not found."}, status=status.HTTP_404_NOT_FOUND)
        language, terminology = request_language_code(request), area_terminology()
        extras = _firm_extras([firm.id], language=language, terminology=terminology)
        data = FirmSerializer(firm, context={"language": language, "extras": extras}).data
        team = search_professionals({}).filter(organization_id=firm.id)
        data["team"] = PublicProfessionalSerializer(
            team, many=True, context={"language": language, "terminology": terminology}
        ).data
        return Response(data)


# --- firm administration (members) -----------------------------------------------------------


def _can_manage_firm(membership) -> bool:
    return has_permission(membership=membership, permission_code="organization.manage")


def _office_fields(data):
    fields = dict(data)
    if "city_id" in fields:
        fields["city"] = City.objects.filter(id=fields.pop("city_id"), is_active=True).first()
    return fields


class FirmProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response({"detail": "No active organization."}, status=status.HTTP_403_FORBIDDEN)
        organization = membership.organization
        return Response(
            {
                "public_description": organization.public_description,
                "website": organization.website,
                "can_manage": _can_manage_firm(membership),
            }
        )

    def patch(self, request):
        membership = _active_membership(request)
        if membership is None or not _can_manage_firm(membership):
            return Response({"detail": "Firm management denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = FirmProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        organization = update_firm_public_profile(
            organization=membership.organization, actor=request.user, **serializer.validated_data
        )
        return Response(
            {"public_description": organization.public_description, "website": organization.website}
        )


class OfficeListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership = _active_membership(request)
        if membership is None:
            return Response({"detail": "No active organization."}, status=status.HTTP_403_FORBIDDEN)
        offices = Office.objects.filter(organization=membership.organization).select_related(
            "city__division"
        )
        return Response(
            OfficeSerializer(
                offices, many=True, context={"language": request_language_code(request)}
            ).data
        )

    def post(self, request):
        membership = _active_membership(request)
        if membership is None or not _can_manage_firm(membership):
            return Response({"detail": "Firm management denied."}, status=status.HTTP_403_FORBIDDEN)
        serializer = OfficeWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            office = save_office(
                organization=membership.organization,
                actor=request.user,
                **_office_fields(serializer.validated_data),
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            OfficeSerializer(office, context={"language": request_language_code(request)}).data,
            status=status.HTTP_201_CREATED,
        )


class OfficeDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _office(self, request):
        membership = _active_membership(request)
        if membership is None or not _can_manage_firm(membership):
            return membership, None
        return membership, Office.objects.filter(
            id=self.kwargs["office_id"], organization=membership.organization
        ).first()

    def patch(self, request, office_id):
        membership, office = self._office(request)
        if membership is None or not _can_manage_firm(membership):
            return Response({"detail": "Firm management denied."}, status=status.HTTP_403_FORBIDDEN)
        if office is None:
            return Response({"detail": "Office not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = OfficeWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            office = save_office(
                organization=membership.organization,
                actor=request.user,
                office=office,
                **_office_fields(serializer.validated_data),
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            OfficeSerializer(office, context={"language": request_language_code(request)}).data
        )

    def delete(self, request, office_id):
        membership, office = self._office(request)
        if membership is None or not _can_manage_firm(membership):
            return Response({"detail": "Firm management denied."}, status=status.HTTP_403_FORBIDDEN)
        if office is None:
            return Response({"detail": "Office not found."}, status=status.HTTP_404_NOT_FOUND)
        delete_office(office=office, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MyServiceAreasView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile = _own_profile(request)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        areas = profile.service_areas.select_related("division", "city__division")
        return Response(
            ServiceAreaSerializer(
                areas, many=True, context={"language": request_language_code(request)}
            ).data
        )

    def post(self, request):
        profile = _own_profile(request)
        if profile is None:
            return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ServiceAreaWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        country = Country.objects.filter(code=data["country"].upper(), is_active=True).first()
        if country is None:
            return Response({"detail": "Unknown country."}, status=status.HTTP_400_BAD_REQUEST)
        division = (
            AdministrativeDivision.objects.filter(id=data["division_id"]).first()
            if data.get("division_id")
            else None
        )
        city = (
            City.objects.filter(id=data["city_id"]).select_related("division").first()
            if data.get("city_id")
            else None
        )
        if (data.get("division_id") and division is None) or (data.get("city_id") and city is None):
            return Response({"detail": "Unknown place."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            area = add_service_area(
                legal_professional=profile,
                actor=request.user,
                country=country,
                division=division,
                city=city,
                remote=data["remote"],
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            ServiceAreaSerializer(area, context={"language": request_language_code(request)}).data,
            status=status.HTTP_201_CREATED,
        )


class MyServiceAreaDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, area_id):
        profile = _own_profile(request)
        area = profile.service_areas.filter(id=area_id).first() if profile is not None else None
        if area is None:
            return Response({"detail": "Service area not found."}, status=status.HTTP_404_NOT_FOUND)
        area.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- matching ---------------------------------------------------------------------------------


class MatchThrottle(UserRateThrottle):
    scope = "professional_match"
    rate = "20/hour"


class MatchView(APIView):
    """POST: eligible, ranked professionals for a described matter (see matching.py).

    Open to visitors so they can see who can handle their case before creating an account
    (requests are audited without storing the description; the throttle is per account, or per
    IP address for visitors). Signed-in only: the conflict check against other parties (it would
    otherwise reveal which firms act for whom) and the AI re-ranking (cost). Results never include
    anyone who failed the eligibility gate."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [MatchThrottle]

    def post(self, request):
        from .matching import MatchInput, run_match, validate_matter_jurisdiction

        serializer = MatchRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        country = Country.objects.filter(code=data["country"].upper(), is_active=True).first()
        matter = Jurisdiction.objects.filter(code=data["matter_jurisdiction"].upper()).first()
        if country is None or matter is None or not validate_matter_jurisdiction(country, matter):
            return Response(
                {"detail": "Choose the country and the jurisdiction that governs your matter."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        city = None
        if data.get("city_id"):
            city = (
                City.objects.filter(id=data["city_id"], country=country)
                .select_related("division")
                .first()
            )
            if city is None:
                return Response({"detail": "Unknown city."}, status=status.HTTP_400_BAD_REQUEST)
        area = None
        if data.get("practice_area"):
            area = PracticeArea.objects.filter(code=data["practice_area"], is_active=True).first()
            if area is None:
                return Response(
                    {"detail": "Unknown practice area."}, status=status.HTTP_400_BAD_REQUEST
                )
        language = request_language_code(request)
        signed_in = bool(request.user and request.user.is_authenticated)
        match_request, candidates = run_match(
            data=MatchInput(
                country=country,
                matter_jurisdiction=matter,
                description=data["description"],
                practice_area=area,
                city=city,
                language=(data["language"] or "").lower(),
                consultation=data["consultation"],
                other_parties=[name.strip() for name in data["other_parties"] if name.strip()]
                if signed_in
                else [],
                reader_language=language,
            ),
            user=request.user if signed_in else None,
            allow_ai=signed_in,
        )
        context = {"language": language, "terminology": area_terminology()}
        return Response(
            {
                "request_id": str(match_request.id),
                "practice_area": match_request.practice_area.code
                if match_request.practice_area
                else None,
                "practice_area_was_suggested": match_request.practice_area_was_suggested,
                "method": match_request.method,
                "candidates_considered": match_request.candidates_considered,
                "exclusions": match_request.exclusions,
                "signed_in": signed_in,
                "conflict_checked": signed_in and bool(data["other_parties"]),
                "results": [
                    {
                        "rank": index + 1,
                        "score": round(candidate.score, 2),
                        "reasons": candidate.reasons,
                        "ai_explanation": candidate.ai_explanation,
                        "professional": PublicProfessionalSerializer(
                            candidate.profile, context=context
                        ).data,
                    }
                    for index, candidate in enumerate(candidates)
                ],
            }
        )


class IntakeTemplateView(APIView):
    """Public: extra intake questions for `?country=CM&practice_area=FAMILY_LAW` (localized).
    General reference content — the client's answers are only ever sent with an inquiry."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from .intake import localized_questions, resolve_template

        country = Country.objects.filter(
            code=(request.query_params.get("country") or "").upper()
        ).first()
        area = PracticeArea.objects.filter(
            code=request.query_params.get("practice_area") or "", is_active=True
        ).first()
        template = resolve_template(country, area) if (country or area) else None
        return Response(
            {
                "template_id": str(template.id) if template else None,
                "version": template.version if template else None,
                "questions": localized_questions(template, request_language_code(request)),
            }
        )
