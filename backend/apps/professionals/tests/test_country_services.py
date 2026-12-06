"""Country-aware legal services: one global taxonomy with per-country availability and terms."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.organizations.models import Organization
from apps.professionals.models import PracticeArea, PracticeAreaCountry
from apps.professionals.services import set_practice_areas
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _listed_professional,
    _reset_throttles,  # noqa: F401 - autouse fixture
)

api = APIClient()


def _names(url_name, **params):
    return {row["code"]: row["display_name"] for row in api.get(reverse(url_name), params).data}


@pytest.mark.django_db
def test_cameroon_uses_local_terms_in_french_and_english() -> None:
    french = _names("practice-area-list", country="CM", lang="fr")
    english = _names("practice-area-list", country="CM", lang="en")

    assert french["REAL_ESTATE"] == "Droit foncier et immobilier"
    assert french["ESTATE_PLANNING"] == "Droit des successions"
    assert french["COMMERCIAL"] == "Droit des affaires"
    assert english["REAL_ESTATE"] == "Land and property law"


@pytest.mark.django_db
def test_united_states_and_france_terms_and_generic_fallback() -> None:
    us = _names("practice-area-list", country="US", lang="en")
    france = _names("practice-area-list", country="FR", lang="fr")
    generic = _names("practice-area-list", lang="en")

    assert us["CORPORATE"] == "Business Law"
    assert france["REAL_ESTATE"] == "Droit immobilier"
    assert france["COMMERCIAL"] == "Droit commercial"
    assert generic["REAL_ESTATE"] == "Real Estate"  # no country: global name
    # France has no Spanish local term → generic Spanish translation, never an English leak.
    spanish_in_france = _names("practice-area-list", country="FR", lang="es")
    assert (
        spanish_in_france["REAL_ESTATE"]
        == PracticeArea.objects.get(code="REAL_ESTATE").translations["es"]
    )


@pytest.mark.django_db
def test_codes_are_stable_and_generic_name_is_exposed() -> None:
    rows = api.get(reverse("practice-area-list"), {"country": "CM", "lang": "fr"}).data
    land = next(row for row in rows if row["code"] == "REAL_ESTATE")
    assert land["generic_name"] != land["display_name"]
    assert {row["code"] for row in rows} == set(
        PracticeArea.objects.filter(is_active=True).values_list("code", flat=True)
    )


@pytest.mark.django_db
def test_unavailable_area_is_hidden_only_in_that_country() -> None:
    area = PracticeArea.objects.get(code="BANKING_FINANCE")
    PracticeAreaCountry.objects.update_or_create(
        practice_area=area, country_id="CM", defaults={"is_available": False}
    )

    assert "BANKING_FINANCE" not in _names("practice-area-list", country="CM")
    assert "BANKING_FINANCE" in _names("practice-area-list", country="FR")
    assert (
        api.get(
            reverse("service-guide-detail", args=["BANKING_FINANCE"]), {"country": "CM"}
        ).status_code
        == 404
    )
    assert api.get(reverse("service-guide-detail", args=["BANKING_FINANCE"])).status_code == 200


@pytest.mark.django_db
def test_service_guides_count_professionals_in_the_selected_country() -> None:
    _owner, result, profile = _listed_professional("cm@firm.test", "Douala Avocats")
    Organization.objects.filter(id=result.organization.id).update(country_id="CM")
    set_practice_areas(
        legal_professional=profile,
        practice_area_ids=[PracticeArea.objects.get(code="REAL_ESTATE").id],
        primary_id=None,
    )

    def count(country):
        rows = api.get(reverse("service-guide-list"), {"country": country, "lang": "fr"}).data
        row = next(r for r in rows if r["code"] == "REAL_ESTATE")
        return row["listed_professionals"], row["display_name"]

    assert count("CM") == (1, "Droit foncier et immobilier")
    assert count("FR") == (0, "Droit immobilier")


@pytest.mark.django_db
def test_directory_cards_use_the_professionals_country_terms() -> None:
    _owner, result, profile = _listed_professional("cm@firm.test", "Douala Avocats")
    Organization.objects.filter(id=result.organization.id).update(country_id="CM")
    set_practice_areas(
        legal_professional=profile,
        practice_area_ids=[PracticeArea.objects.get(code="REAL_ESTATE").id],
        primary_id=None,
    )

    row = api.get(reverse("professional-directory"), {"country": "CM", "lang": "fr"}).data[
        "results"
    ][0]

    assert row["practice_areas"] == ["Droit foncier et immobilier"]
