"""Country-aware geography: hierarchy config, divisions, city autocomplete and directory filters."""

from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.services import update_user_profile
from apps.jurisdictions.models import AdministrativeDivision, City, Jurisdiction
from apps.professionals.models import LegalProfessional
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _firm_client,
    _listed_professional,
)

api = APIClient()


@pytest.fixture(autouse=True)
def _clear():
    cache.clear()
    yield
    cache.clear()


def _city(country, name, division_code=None):
    queryset = City.objects.filter(country_id=country, name=name)
    if division_code:
        queryset = queryset.filter(division__code=division_code)
    return queryset.get()


def _place(profile, city):
    LegalProfessional.objects.filter(id=profile.id).update(city=city, public_location=city.name)


def _country_of(owner_email, country):
    from apps.organizations.models import Organization

    Organization.objects.filter(memberships__user__email=owner_email).update(country_id=country)


# --- hierarchy configuration ------------------------------------------------------------------


@pytest.mark.django_db
def test_country_catalog_exposes_search_hierarchy() -> None:
    rows = {row["code"]: row for row in api.get(reverse("country-list")).data}

    assert rows["US"]["search_levels"] == ["STATE"]
    assert rows["CA"]["search_levels"] == ["PROVINCE"]
    assert rows["FR"]["search_levels"] == ["DEPARTMENT"]
    assert rows["FR"]["division_levels"] == ["REGION", "DEPARTMENT"]
    assert rows["CM"]["search_levels"] == []  # direct city search
    assert rows["CM"]["division_levels"] == ["REGION", "DEPARTMENT"]  # tree kept internally


# --- the four reference journeys ---------------------------------------------------------------


@pytest.mark.django_db
def test_us_texas_dallas() -> None:
    states = api.get(reverse("division-list"), {"country": "US", "level": "STATE"}).data
    texas = next(s for s in states if s["code"] == "TX")
    cities = api.get(
        reverse("city-list"), {"country": "US", "division": texas["id"], "q": "dal"}
    ).data

    assert [c["name"] for c in cities] == ["Dallas"]
    assert cities[0]["path"][0]["code"] == "TX"
    division = AdministrativeDivision.objects.get(country_id="US", code="TX")
    assert division.legal_jurisdiction == Jurisdiction.objects.get(code="US-TX")


@pytest.mark.django_db
def test_cameroon_douala_without_region() -> None:
    cities = api.get(reverse("city-list"), {"country": "CM", "q": "doua"}).data

    assert [c["name"] for c in cities] == ["Douala"]
    # Hierarchy preserved internally even though the UI skips it.
    assert [p["name"] for p in cities[0]["path"]] == ["Littoral", "Wouri"]


@pytest.mark.django_db
def test_france_rhone_lyon_skipping_region() -> None:
    departments = api.get(reverse("division-list"), {"country": "FR", "level": "DEPARTMENT"}).data
    assert len(departments) == 101
    rhone = next(d for d in departments if d["code"] == "69")
    cities = api.get(reverse("city-list"), {"country": "FR", "division": rhone["id"]}).data

    assert {c["name"] for c in cities} == {"Lyon", "Villeurbanne"}
    assert [p["level"] for p in cities[0]["path"]] == ["REGION", "DEPARTMENT"]


@pytest.mark.django_db
def test_canada_ontario_toronto_with_provincial_jurisdiction() -> None:
    cities = api.get(reverse("city-list"), {"country": "CA", "division": "ON", "q": "tor"}).data

    assert [c["name"] for c in cities] == ["Toronto"]
    ontario = AdministrativeDivision.objects.get(country_id="CA", code="ON")
    assert ontario.legal_jurisdiction.code == "CA-ON"
    assert ontario.legal_jurisdiction.parent.code == "CA"


@pytest.mark.django_db
def test_localized_division_names() -> None:
    quebec = api.get(reverse("division-list"), {"country": "CA", "lang": "fr"}).data
    names = {d["code"]: d["name"] for d in quebec}
    assert names["QC"] == "Québec"
    assert names["BC"] == "Colombie-Britannique"


# --- autocomplete safety & same-name cities ---------------------------------------------------


@pytest.mark.django_db
def test_city_search_requires_country_and_is_capped() -> None:
    assert api.get(reverse("city-list"), {"q": "a"}).status_code == 400
    many = api.get(reverse("city-list"), {"country": "US", "limit": 500}).data
    assert len(many) == 20


@pytest.mark.django_db
def test_same_named_cities_are_distinct() -> None:
    portlands = api.get(reverse("city-list"), {"country": "US", "q": "portland"}).data
    assert {c["path"][0]["code"] for c in portlands} == {"ME", "OR"}
    assert len({c["id"] for c in portlands}) == 2


@pytest.mark.django_db
def test_accent_insensitive_search() -> None:
    assert [
        c["name"] for c in api.get(reverse("city-list"), {"country": "CM", "q": "yaounde"}).data
    ] == ["Yaoundé"]


# --- directory filters --------------------------------------------------------------------------


@pytest.mark.django_db
def test_directory_filters_by_division_city_and_country_level() -> None:
    _o1, _r1, lyon_pro = _listed_professional("lyon@firm.test", "Lyon Avocats")
    _o2, _r2, paris_pro = _listed_professional("paris@firm.test", "Paris Avocats")
    _o3, _r3, douala_pro = _listed_professional("douala@firm.test", "Douala Avocats")
    for email, country in (
        ("lyon@firm.test", "FR"),
        ("paris@firm.test", "FR"),
        ("douala@firm.test", "CM"),
    ):
        _country_of(email, country)
    _place(lyon_pro, _city("FR", "Lyon"))
    _place(paris_pro, _city("FR", "Paris"))
    _place(douala_pro, _city("CM", "Douala"))
    directory = reverse("professional-directory")

    def names(**params):
        return sorted(r["organization_name"] for r in api.get(directory, params).data["results"])

    assert names(country="FR") == ["Lyon Avocats", "Paris Avocats"]  # country-level, no city
    assert names(country="FR", division="69") == ["Lyon Avocats"]  # department
    assert names(country="FR", division="ARA") == ["Lyon Avocats"]  # region includes departments
    assert names(country="CM", city=str(_city("CM", "Douala").id)) == ["Douala Avocats"]
    assert names(country="FR", division="nope") == []
    row = api.get(directory, {"country": "FR", "division": "69"}).data["results"][0]
    assert row["city"]["name"] == "Lyon"
    assert [p["code"] for p in row["city"]["path"]] == ["ARA", "69"]


@pytest.mark.django_db
def test_legacy_us_listing_without_city_still_matches_its_state() -> None:
    _owner, _result, profile = _listed_professional("tx@firm.test", "Lone Star Law")
    LegalProfessional.objects.filter(id=profile.id).update(
        city=None, default_jurisdiction=Jurisdiction.objects.get(code="US-TX")
    )

    rows = api.get(reverse("professional-directory"), {"country": "US", "division": "TX"}).data
    assert [r["organization_name"] for r in rows["results"]] == ["Lone Star Law"]


@pytest.mark.django_db
def test_professional_city_must_be_in_their_country() -> None:
    owner, result, _profile = _listed_professional("ada@firm.test", "Ada Law")
    client = _firm_client(owner, result.organization)
    url = reverse("professional-me")

    foreign = client.patch(url, {"city_id": str(_city("CM", "Douala").id)}, format="json")
    local = client.patch(url, {"city_id": str(_city("US", "Dallas").id)}, format="json")

    assert foreign.status_code == 400
    assert local.status_code == 200
    assert local.data["city"]["name"] == "Dallas"


# --- saved search preferences ------------------------------------------------------------------


@pytest.mark.django_db
def test_search_preferences_are_validated_against_country() -> None:
    owner, _result, _profile = _listed_professional("ada@firm.test", "Ada Law")
    douala = _city("CM", "Douala")
    lyon = _city("FR", "Lyon")
    littoral = AdministrativeDivision.objects.get(country_id="CM", code="LT")
    from apps.accounts.services import get_or_create_profile

    before = get_or_create_profile(owner)
    country_before, language_before = before.country_id, before.language_id

    profile = update_user_profile(
        user=owner,
        search_preferences={
            "country": "cm",
            "divisions": {"REGION": str(littoral.id)},
            "city": str(lyon.id),  # wrong country: dropped
            "practice_area": "FAMILY_LAW",
            "kind": "firms",
            "residence": "should be ignored",
        },
    )
    assert profile.search_preferences == {
        "country": "CM",
        "divisions": {"REGION": str(littoral.id)},
        "practice_area": "FAMILY_LAW",
        "kind": "firms",
    }
    profile = update_user_profile(
        user=owner, search_preferences={"country": "CM", "city": str(douala.id)}
    )
    assert profile.search_preferences["city"] == str(douala.id)
    # A search preference never becomes the user's country (residence) or language.
    assert profile.country_id == country_before
    assert profile.language_id == language_before


# --- GeoNames import ---------------------------------------------------------------------------


def _geonames_row(geonames_id, name, country, admin1, admin2, population):
    columns = [str(geonames_id), name, name, "", "45.0", "4.8", "P", "PPL", country, ""]
    columns += [admin1, admin2, "", "", str(population), "", "", "Europe/Paris", "2024-01-01"]
    return "\t".join(columns)


@pytest.mark.django_db
def test_import_geonames_adopts_seeded_cities_and_attaches_divisions(tmp_path: Path) -> None:
    cities = tmp_path / "cities.txt"
    cities.write_text(
        "\n".join(
            [
                _geonames_row(2996944, "Lyon", "FR", "84", "69", 522000),
                _geonames_row(2967245, "Villefranche-sur-Saône", "FR", "84", "69", 36000),
                _geonames_row(9999999, "Tiny Village", "FR", "84", "69", 200),
            ]
        ),
        encoding="utf-8",
    )
    admin1 = tmp_path / "admin1.txt"
    admin1.write_text(
        "FR.84\tAuvergne-Rhône-Alpes\tAuvergne-Rhone-Alpes\t11071625\n", encoding="utf-8"
    )
    admin2 = tmp_path / "admin2.txt"
    admin2.write_text("FR.84.69\tRhône\tRhone\t2987410\n", encoding="utf-8")
    before = City.objects.filter(country_id="FR", name="Lyon").count()

    call_command(
        "import_geonames",
        country="FR",
        cities=str(cities),
        admin1=str(admin1),
        admin2=str(admin2),
        min_population=1000,
    )

    lyon = City.objects.get(country_id="FR", name="Lyon")
    assert City.objects.filter(country_id="FR", name="Lyon").count() == before == 1  # adopted
    assert lyon.geonames_id == 2996944
    villefranche = City.objects.get(geonames_id=2967245)
    assert villefranche.division.code == "69"
    assert not City.objects.filter(name="Tiny Village").exists()  # below min population
