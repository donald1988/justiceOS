"""Public directory search, shared by the lawyer list and the law-firm list.

Only data professionals chose to publish is ever read here: listed profiles, public offices and
service areas, and *verified* credentials. Three separate notions are filtered separately:
- where a professional is (primary city or a public office),
- where they offer services (service areas; may be remote or country-wide),
- where they are licensed (`licensed_in`: a VERIFIED, unexpired credential for a jurisdiction).
None of these is ever inferred from another.
"""

import uuid

from django.db import models

from apps.jurisdictions.geography import (
    division_ancestor_ids,
    division_and_descendant_ids,
    get_division,
)
from apps.jurisdictions.models import City, Country
from apps.organizations.models import Organization
from apps.scheduling.models import SchedulingProfile

from .models import LegalProfessional, Office, ProfessionalCredential, ServiceArea
from .services import verified_credentials_q

VIRTUAL_ONLY_IN_PERSON = ["IN_PERSON"]


def _truthy(value: str | None) -> bool:
    return (value or "").lower() in {"1", "true", "yes"}


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def _public_offices():
    return Office.objects.filter(is_public=True).select_related("city__division")


def base_queryset():
    verified_exists = models.Exists(
        ProfessionalCredential.objects.filter(
            verified_credentials_q(), legal_professional=models.OuterRef("pk")
        )
    )
    booking = SchedulingProfile.objects.filter(
        membership__organization_id=models.OuterRef("organization_id"),
        membership__user_id=models.OuterRef("user_id"),
        membership__is_active=True,
        accepts_online_booking=True,
    )
    return (
        # Only verified lawyers are shown: listing is offering legal services to the public.
        LegalProfessional.objects.filter(
            is_public_listed=True,
            organization__is_active=True,
            verification_status=LegalProfessional.VerificationStatus.VERIFIED,
        )
        .annotate(
            has_verified_credential=verified_exists,
            accepts_online_booking=models.Exists(booking),
            # Bookable for video/phone unless the booking profile offers in-person only.
            offers_virtual_booking=models.Exists(
                booking.exclude(offered_locations=VIRTUAL_ONLY_IN_PERSON)
            ),
            has_remote_area=models.Exists(
                ServiceArea.objects.filter(legal_professional=models.OuterRef("pk"), remote=True)
            ),
            has_in_person_office=models.Exists(
                Office.objects.filter(
                    professionals=models.OuterRef("pk"), is_public=True, offers_in_person=True
                )
            ),
        )
        .select_related(
            "organization", "professional_type", "default_jurisdiction", "user", "city__division"
        )
        .prefetch_related(
            "practice_areas__practice_area",
            "spoken_languages",
            "service_areas__division",
            "service_areas__city__division",
            models.Prefetch("offices", queryset=_public_offices(), to_attr="public_offices"),
            models.Prefetch(
                "credentials",
                queryset=ProfessionalCredential.objects.filter(
                    verified_credentials_q()
                ).select_related("jurisdiction"),
                to_attr="verified_credential_list",
            ),
        )
    )


def _place_filter(*, country: Country, division_ids: list, ancestor_ids: list, city: City | None):
    """(located-here Q, serves-here Q) for a division (with descendants) or a single city."""
    if city is not None:
        located = models.Q(city=city) | models.Q(offices__city=city, offices__is_public=True)
        area_divisions = division_ancestor_ids(city.division)
        serves = models.Q(service_areas__city=city) | models.Q(
            service_areas__division_id__in=area_divisions, service_areas__city__isnull=True
        )
    else:
        located = models.Q(city__division_id__in=division_ids) | models.Q(
            offices__city__division_id__in=division_ids, offices__is_public=True
        )
        serves = models.Q(service_areas__division_id__in=division_ids + ancestor_ids) | models.Q(
            service_areas__city__division_id__in=division_ids
        )
    country_wide = models.Q(
        service_areas__country=country,
        service_areas__division__isnull=True,
        service_areas__city__isnull=True,
    )
    return located, serves | country_wide


def search_professionals(params):
    """Filtered, ordered queryset for the public directory (see module docstring)."""
    profiles = base_queryset()
    country = None
    if country_code := params.get("country"):
        country = Country.objects.filter(code=country_code.upper()).first()
        if country is None:
            return profiles.none()
        # Based in the country, or offering services there.
        profiles = profiles.filter(
            models.Q(organization__country=country) | models.Q(service_areas__country=country)
        )

    located = None
    division_value, city_value = params.get("division"), params.get("city")
    if country is not None and (division_value or city_value):
        city = None
        division = None
        if city_value:
            city = (
                City.objects.filter(id=city_value, country=country)
                .select_related("division")
                .first()
                if _is_uuid(city_value)
                else None
            )
            if city is None:
                return profiles.none()
        elif division_value:
            division = get_division(country, division_value)
            if division is None:
                return profiles.none()
        division_ids = division_and_descendant_ids(division) if division else []
        located, serves = _place_filter(
            country=country,
            division_ids=division_ids,
            ancestor_ids=division_ancestor_ids(division.parent) if division else [],
            city=city,
        )
        if division is not None and division.legal_jurisdiction_id:
            # Legacy US listings with no city still match their stated state.
            located |= models.Q(
                city__isnull=True, default_jurisdiction_id=division.legal_jurisdiction_id
            )
        profiles = profiles.filter(located | serves)

    if language_code := params.get("language"):
        profiles = profiles.filter(spoken_languages__code=language_code.lower())
    if practice_area_code := params.get("practice_area"):
        profiles = profiles.filter(practice_areas__practice_area__code=practice_area_code)
    if professional_type_code := params.get("professional_type"):
        profiles = profiles.filter(professional_type__code=professional_type_code)
    if jurisdiction_code := params.get("jurisdiction"):
        profiles = profiles.filter(default_jurisdiction__code=jurisdiction_code)
    if licensed_in := params.get("licensed_in"):
        profiles = profiles.filter(
            models.Exists(
                ProfessionalCredential.objects.filter(
                    verified_credentials_q(),
                    legal_professional=models.OuterRef("pk"),
                    jurisdiction__code__iexact=licensed_in,
                )
            )
        )
    consultation = params.get("consultation")
    if consultation == "in_person":
        profiles = profiles.filter(has_in_person_office=True)
    elif consultation == "virtual":
        profiles = profiles.filter(
            models.Q(offers_virtual_booking=True) | models.Q(has_remote_area=True)
        )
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

    if located is not None:
        # Professionals physically in the place first, then those who serve it.
        profiles = profiles.annotate(
            is_local=models.Exists(
                LegalProfessional.objects.filter(located, pk=models.OuterRef("pk"))
            )
        )
        order = ["-is_local"]
    else:
        profiles = profiles.annotate(
            is_local=models.Value(True, output_field=models.BooleanField())
        )
        order = []
    return profiles.distinct().order_by(
        *order, "-has_verified_credential", "-accepts_online_booking", "organization__name", "id"
    )


def search_firms(params):
    """Law firms (not solo practices) with at least one listed professional matching the same
    filters. Team counts only include publicly listed professionals."""
    matching = search_professionals(params).values("organization_id")
    listed = models.Q(legal_professionals__is_public_listed=True)
    return (
        Organization.objects.filter(id__in=matching, is_active=True)
        .exclude(organization_type=Organization.OrganizationType.INDIVIDUAL)
        .annotate(team_count=models.Count("legal_professionals", filter=listed, distinct=True))
        .select_related("country")
        .prefetch_related(
            "working_languages",
            models.Prefetch("offices", queryset=_public_offices(), to_attr="public_offices"),
        )
        .order_by("name", "id")
    )


def firm_public_profile(firm_id):
    """A firm is public only while it has at least one listed professional."""
    if not _is_uuid(str(firm_id)):
        return None
    return (
        Organization.objects.filter(
            id=firm_id, is_active=True, legal_professionals__is_public_listed=True
        )
        .exclude(organization_type=Organization.OrganizationType.INDIVIDUAL)
        .select_related("country")
        .prefetch_related(
            "working_languages",
            models.Prefetch("offices", queryset=_public_offices(), to_attr="public_offices"),
        )
        .distinct()
        .first()
    )
