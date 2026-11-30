from django.core.exceptions import ValidationError
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record_audit_event

from .geography import divisions_for, get_division, search_cities
from .models import City, Country, Jurisdiction, Language
from .serializers import (
    CitySerializer,
    CountrySerializer,
    DivisionSerializer,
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


def _country_or_400(request):
    try:
        return get_country(request.query_params.get("country"), required=True), None
    except ValidationError as error:
        return None, Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)


class DivisionListView(APIView):
    """`?country=FR&level=DEPARTMENT[&parent=<id|code>]` — places below country level."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        country, error = _country_or_400(request)
        if error:
            return error
        parent = get_division(country, request.query_params.get("parent"))
        divisions = divisions_for(
            country=country, level=request.query_params.get("level"), parent=parent
        )[:500]
        return Response(
            DivisionSerializer(
                divisions, many=True, context={"language": request_language_code(request)}
            ).data
        )


class CityListView(APIView):
    """Autocomplete: `?country=CM[&division=<id|code>][&q=dou][&limit=20]` (max 20 rows)."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        country, error = _country_or_400(request)
        if error:
            return error
        division = get_division(country, request.query_params.get("division"))
        if request.query_params.get("division") and division is None:
            return Response([])
        try:
            limit = int(request.query_params.get("limit", 20))
        except ValueError:
            limit = 20
        cities = search_cities(
            country=country,
            query=request.query_params.get("q", ""),
            division=division,
            limit=max(1, min(limit, 20)),
        )
        return Response(
            CitySerializer(
                cities, many=True, context={"language": request_language_code(request)}
            ).data
        )


class CityDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, city_id):
        city = City.objects.filter(id=city_id, is_active=True).select_related("division").first()
        if city is None:
            return Response({"detail": "City not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            CitySerializer(city, context={"language": request_language_code(request)}).data
        )
