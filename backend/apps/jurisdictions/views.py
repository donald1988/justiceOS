from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record_audit_event

from .models import Country, Jurisdiction, Language
from .serializers import (
    CountrySerializer,
    JurisdictionSerializer,
    LanguageSerializer,
    WaitlistJoinSerializer,
)
from .services import get_country, get_language, join_waitlist, request_language_code


class JurisdictionListView(APIView):
    """Reference catalog, not sensitive data — public so the directory's state filter and
    the home page's anonymous search widget work for visitors who aren't signed in.

    `?country=CM` narrows to one country's hierarchy."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        jurisdictions = Jurisdiction.objects.filter(is_active=True)
        if country := request.query_params.get("country"):
            jurisdictions = jurisdictions.filter(country_id=country.upper())
        return Response(JurisdictionSerializer(jurisdictions, many=True).data)


class CountryListView(APIView):
    """Public: the registration form needs it before anyone is signed in.

    `?status=AVAILABLE,BETA` filters by launch status."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        countries = (
            Country.objects.filter(is_active=True)
            .select_related("legal_system", "default_language")
            .prefetch_related("official_languages")
        )
        if statuses := request.query_params.get("status"):
            countries = countries.filter(launch_status__in=statuses.upper().split(","))
        serializer = CountrySerializer(
            countries, many=True, context={"language": request_language_code(request)}
        )
        return Response(serializer.data)


class LanguageListView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        languages = Language.objects.filter(is_active=True)
        if request.query_params.get("ui") in ("1", "true"):
            languages = languages.filter(is_ui_available=True)
        return Response(LanguageSerializer(languages, many=True).data)


class WaitlistThrottle(AnonRateThrottle):
    scope = "authentication"


class CountryWaitlistView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [WaitlistThrottle]

    def post(self, request):
        serializer = WaitlistJoinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            country = get_country(data["country"], required=True)
            language = get_language(data.get("language"))
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        user = request.user if request.user.is_authenticated else None
        entry, created = join_waitlist(
            country=country,
            email=data["email"],
            user=user,
            organization_name=data.get("organization_name", ""),
            organization_type=data.get("organization_type", ""),
            language=language,
        )
        if created:
            record_audit_event(
                action="country.waitlist_joined",
                resource_type="country_waitlist_entry",
                resource_id=entry.id,
                actor_id=user.id if user else None,
                metadata={"country": country.code},
            )
        # Same response either way: never reveal whether an email was already on the list.
        return Response(
            {"country": country.code, "launch_status": country.launch_status},
            status=status.HTTP_201_CREATED,
        )
