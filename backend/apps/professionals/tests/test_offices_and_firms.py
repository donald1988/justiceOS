"""Multi-office firms, service areas, firm search/profiles and consultation/licensing filters."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.jurisdictions.models import City, Country, Jurisdiction
from apps.organizations.models import Organization, Role
from apps.organizations.services import create_firm_member
from apps.professionals.models import (
    LegalProfessional,
    Office,
    ProfessionalCredential,
    ProfessionalType,
)
from apps.professionals.services import (
    add_service_area,
    create_legal_professional,
    review_credential,
    save_office,
)
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _firm_client,
    _listed_professional,
    _reset_throttles,  # noqa: F401 - autouse fixture
    _user,
)
from apps.scheduling.models import SchedulingProfile
from apps.scheduling.services import get_or_create_scheduling_profile
from apps.staff.services import set_roles
from apps.verification.testing import verify_lawyer

api = APIClient()
DIRECTORY = "professional-directory"


def city(country, name):
    return City.objects.get(country_id=country, name=name)


def names(url_name, **params):
    rows = api.get(reverse(url_name), params).data["results"]
    key = "name" if url_name == "firm-list" else "organization_name"
    return sorted(row[key] for row in rows)


def _move(email, country):
    Organization.objects.filter(memberships__user__email=email).update(country_id=country)


def _second_lawyer(owner, result, email="assoc@firm.test"):
    role = Role.objects.get(organization=result.organization, key="attorney")
    membership, _ = create_firm_member(
        organization=result.organization,
        created_by=owner,
        email=email,
        first_name="Ann",
        last_name="Assoc",
        role=role,
    )
    profile = create_legal_professional(
        organization=result.organization,
        user=membership.user,
        professional_type=ProfessionalType.objects.get(code="GENERAL_PRACTICE_ATTORNEY"),
    )
    LegalProfessional.objects.filter(id=profile.id).update(is_public_listed=True)
    return verify_lawyer(profile)


# --- offices ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_lawyer_with_multiple_offices_is_found_in_each_city() -> None:
    owner, result, profile = _listed_professional("tx@firm.test", "Lone Star Law")
    dallas = save_office(organization=result.organization, actor=owner, city=city("US", "Dallas"))
    houston = save_office(organization=result.organization, actor=owner, city=city("US", "Houston"))
    profile.offices.set([dallas, houston])

    assert names(DIRECTORY, country="US", city=str(city("US", "Dallas").id)) == ["Lone Star Law"]
    assert names(DIRECTORY, country="US", city=str(city("US", "Houston").id)) == ["Lone Star Law"]
    assert names(DIRECTORY, country="US", city=str(city("US", "Austin").id)) == []
    row = api.get(reverse(DIRECTORY), {"country": "US", "division": "TX"}).data["results"][0]
    assert {office["city"]["name"] for office in row["offices"]} == {"Dallas", "Houston"}


@pytest.mark.django_db
def test_firm_with_multiple_locations_appears_once_with_all_offices() -> None:
    owner, result, profile = _listed_professional("fr@firm.test", "Cabinet Rhône-Seine")
    Organization.objects.filter(id=result.organization.id).update(country_id="FR")
    lyon = save_office(organization=result.organization, actor=owner, city=city("FR", "Lyon"))
    paris = save_office(organization=result.organization, actor=owner, city=city("FR", "Paris"))
    profile.offices.set([lyon])
    associate = _second_lawyer(owner, result)
    associate.offices.set([paris])

    firms = api.get(reverse("firm-list"), {"country": "FR"}).data
    assert firms["count"] == 1
    firm = firms["results"][0]
    assert firm["team_count"] == 2
    assert {office["city"]["name"] for office in firm["offices"]} == {"Lyon", "Paris"}
    assert [o["is_primary"] for o in firm["offices"]].count(
        True
    ) == 1  # first office became primary
    assert names("firm-list", country="FR", division="75") == ["Cabinet Rhône-Seine"]


@pytest.mark.django_db
def test_only_one_primary_office() -> None:
    owner, result, _profile = _listed_professional("a@firm.test", "A Law")
    first = save_office(organization=result.organization, actor=owner, city=city("US", "Dallas"))
    second = save_office(
        organization=result.organization, actor=owner, city=city("US", "Austin"), is_primary=True
    )
    first.refresh_from_db()
    assert second.is_primary and not first.is_primary


@pytest.mark.django_db
def test_office_management_requires_firm_admin_and_stays_in_tenant() -> None:
    owner, result, _profile = _listed_professional("a@firm.test", "A Law")
    associate = _second_lawyer(owner, result)
    other_owner, other, _p = _listed_professional("b@firm.test", "B Law")
    foreign_office = save_office(
        organization=other.organization, actor=other_owner, city=city("US", "Dallas")
    )
    payload = {"city_id": str(city("US", "Dallas").id), "address": "1 Main St"}

    created = _firm_client(owner, result.organization).post(
        reverse("firm-office-list"), payload, format="json"
    )
    denied = _firm_client(associate.user, result.organization).post(
        reverse("firm-office-list"), payload, format="json"
    )
    cross = _firm_client(owner, result.organization).delete(
        reverse("firm-office-detail", args=[foreign_office.id])
    )

    assert created.status_code == 201 and created.data["is_primary"] is True
    assert denied.status_code == 403
    assert cross.status_code == 404
    assert Office.objects.filter(id=foreign_office.id).exists()


@pytest.mark.django_db
def test_professional_can_only_pick_own_firm_offices() -> None:
    owner, result, _profile = _listed_professional("a@firm.test", "A Law")
    own = save_office(organization=result.organization, actor=owner, city=city("US", "Dallas"))
    other_owner, other, _p = _listed_professional("b@firm.test", "B Law")
    foreign = save_office(
        organization=other.organization, actor=other_owner, city=city("US", "Austin")
    )
    client = _firm_client(owner, result.organization)

    bad = client.patch(reverse("professional-me"), {"office_ids": [str(foreign.id)]}, format="json")
    good = client.patch(reverse("professional-me"), {"office_ids": [str(own.id)]}, format="json")

    assert bad.status_code == 400
    assert good.status_code == 200


@pytest.mark.django_db
def test_private_offices_are_not_shown_or_searched() -> None:
    owner, result, profile = _listed_professional("a@firm.test", "A Law")
    hidden = save_office(
        organization=result.organization, actor=owner, city=city("US", "Austin"), is_public=False
    )
    profile.offices.set([hidden])
    LegalProfessional.objects.filter(id=profile.id).update(city=None)

    assert names(DIRECTORY, country="US", city=str(city("US", "Austin").id)) == []


# --- service areas: located vs. serving -------------------------------------------------------


@pytest.mark.django_db
def test_service_areas_match_but_local_professionals_come_first() -> None:
    _o1, _r1, local = _listed_professional("local@firm.test", "Douala Local")
    o2, _r2, remote = _listed_professional("remote@firm.test", "Yaoundé Remote")
    for email in ("local@firm.test", "remote@firm.test"):
        _move(email, "CM")
    LegalProfessional.objects.filter(id=local.id).update(city=city("CM", "Douala"))
    LegalProfessional.objects.filter(id=remote.id).update(city=city("CM", "Yaoundé"))
    add_service_area(
        legal_professional=remote, actor=o2, country=Country.objects.get(code="CM"),
        city=city("CM", "Douala"), remote=True,
    )  # fmt: skip

    rows = api.get(
        reverse(DIRECTORY), {"country": "CM", "city": str(city("CM", "Douala").id)}
    ).data["results"]

    assert [r["organization_name"] for r in rows] == ["Douala Local", "Yaoundé Remote"]
    assert [r["is_local"] for r in rows] == [True, False]
    assert rows[1]["offers_virtual"] is True


@pytest.mark.django_db
def test_country_wide_service_area_and_cross_border_service() -> None:
    owner, _result, profile = _listed_professional("paris@firm.test", "Paris Cross-Border")
    _move("paris@firm.test", "FR")
    add_service_area(
        legal_professional=profile, actor=owner, country=Country.objects.get(code="CM")
    )

    assert names(DIRECTORY, country="CM") == ["Paris Cross-Border"]
    assert names(DIRECTORY, country="CM", city=str(city("CM", "Douala").id)) == [
        "Paris Cross-Border"
    ]


@pytest.mark.django_db
def test_service_area_validation() -> None:
    owner, result, profile = _listed_professional("a@firm.test", "A Law")
    client = _firm_client(owner, result.organization)
    url = reverse("professional-me-service-areas")
    lyon = city("FR", "Lyon")
    from apps.jurisdictions.models import AdministrativeDivision

    wrong_country = client.post(url, {"country": "CM", "city_id": str(lyon.id)}, format="json")
    wrong_region = client.post(
        url,
        {
            "country": "FR",
            "division_id": str(AdministrativeDivision.objects.get(country_id="FR", code="IDF").id),
            "city_id": str(lyon.id),
        },
        format="json",
    )
    ok = client.post(url, {"country": "FR", "city_id": str(lyon.id)}, format="json")
    duplicate = client.post(url, {"country": "FR", "city_id": str(lyon.id)}, format="json")

    assert wrong_country.status_code == 400
    assert wrong_region.status_code == 400
    assert ok.status_code == 201 and ok.data["city"]["name"] == "Lyon"
    assert duplicate.status_code == 400


# --- consultation & licensing filters ---------------------------------------------------------


@pytest.mark.django_db
def test_consultation_filters() -> None:
    owner_a, result_a, in_person = _listed_professional("office@firm.test", "Office Law")
    owner_b, result_b, _virtual = _listed_professional("video@firm.test", "Video Law")
    in_person.offices.set(
        [save_office(organization=result_a.organization, actor=owner_a, city=city("US", "Dallas"))]
    )
    profile = get_or_create_scheduling_profile(result_b.membership)
    SchedulingProfile.objects.filter(id=profile.id).update(
        accepts_online_booking=True, offered_locations=["ZOOM", "PHONE"]
    )

    assert names(DIRECTORY, consultation="in_person") == ["Office Law"]
    assert names(DIRECTORY, consultation="virtual") == ["Video Law"]


@pytest.mark.django_db
def test_licensed_in_requires_a_verified_credential() -> None:
    _o1, _r1, verified = _listed_professional("v@firm.test", "Verified TX")
    _o2, _r2, claimed = _listed_professional("c@firm.test", "Claimed TX")
    texas = Jurisdiction.objects.get(code="US-TX")
    staff = _user("staff@justiceos.test", is_staff=True)
    set_roles(staff, {"verification_reviewer"})
    for profile in (verified, claimed):
        ProfessionalCredential.objects.create(
            legal_professional=profile,
            jurisdiction=texas,
            jurisdiction_label="Texas",
            identifier="1",
        )
    review_credential(
        credential=verified.credentials.get(jurisdiction=texas), reviewer=staff, approve=True
    )

    assert names(DIRECTORY, licensed_in="US-TX") == ["Verified TX"]
    assert names(DIRECTORY, licensed_in="US-NY") == []


# --- firm privacy ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_firm_profile_shows_only_listed_team_and_no_private_data() -> None:
    owner, result, _profile = _listed_professional("a@firm.test", "Public Firm")
    hidden = _second_lawyer(owner, result, "hidden@firm.test")
    LegalProfessional.objects.filter(id=hidden.id).update(is_public_listed=False)
    Organization.objects.filter(id=result.organization.id).update(
        public_description="Family and immigration law.", website="https://example.org"
    )

    detail = api.get(reverse("firm-detail", args=[result.organization.id])).data

    assert detail["team_count"] == 1
    assert [member["organization_name"] for member in detail["team"]] == ["Public Firm"]
    assert detail["public_description"] == "Family and immigration law."
    assert "hidden@firm.test" not in str(detail) and "a@firm.test" not in str(detail)


@pytest.mark.django_db
def test_unlisted_and_solo_organizations_are_not_firms() -> None:
    _owner, result, profile = _listed_professional("a@firm.test", "Ghost Firm")
    LegalProfessional.objects.filter(id=profile.id).update(is_public_listed=False)
    _o2, solo, _p2 = _listed_professional("solo@firm.test", "Solo Practice")
    Organization.objects.filter(id=solo.organization.id).update(organization_type="INDIVIDUAL")

    assert api.get(reverse("firm-detail", args=[result.organization.id])).status_code == 404
    assert api.get(reverse("firm-detail", args=[solo.organization.id])).status_code == 404
    assert names("firm-list") == []


@pytest.mark.django_db
def test_firm_public_profile_editing_requires_admin() -> None:
    owner, result, _profile = _listed_professional("a@firm.test", "A Law")
    associate = _second_lawyer(owner, result)
    url = reverse("firm-profile")
    payload = {"public_description": "We help families.", "website": "https://a-law.example"}

    denied = _firm_client(associate.user, result.organization).patch(url, payload, format="json")
    allowed = _firm_client(owner, result.organization).patch(url, payload, format="json")
    bad_url = _firm_client(owner, result.organization).patch(
        url, {"website": "javascript:alert(1)"}, format="json"
    )

    assert denied.status_code == 403
    assert allowed.status_code == 200 and allowed.data["website"] == "https://a-law.example"
    assert bad_url.status_code == 400
