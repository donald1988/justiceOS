"""Country/language support across registration, workspaces, professionals, clients, directory."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserProfile, UserSession
from apps.accounts.services import register_user
from apps.clients.services import create_client
from apps.jurisdictions.models import Country, CountryWaitlistEntry
from apps.organizations.models import Organization
from apps.organizations.services import create_organization
from apps.professionals.models import LegalProfessional, ProfessionalType
from apps.professionals.services import create_legal_professional
from apps.verification.testing import verify_lawyer

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _reset_throttles():
    """Registration shares the 10/minute auth throttle with other test modules."""
    cache.clear()
    yield
    cache.clear()


def _signed_in(user) -> APIClient:
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


def _user(email="owner@example.com", **profile):
    user, _ = register_user(email=email, password=PASSWORD, first_name="Ada", **profile)
    return user


# --- reference data ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_country_catalog_is_public_and_describes_legal_context() -> None:
    response = APIClient().get(reverse("country-list"))

    assert response.status_code == 200
    by_code = {row["code"]: row for row in response.data}
    assert by_code["US"]["launch_status"] == "AVAILABLE"
    cameroon = by_code["CM"]
    assert cameroon["legal_system"]["code"] == "MIXED"
    assert cameroon["official_languages"] == ["fr", "en"]
    assert cameroon["currency_code"] == "XAF"
    assert "OHADA" in cameroon["supranational_bodies"]
    assert cameroon["allows_workspaces"] is True
    assert by_code["DE"]["allows_workspaces"] is False


@pytest.mark.django_db
def test_country_catalog_localizes_legal_system_names_and_filters_by_status() -> None:
    response = APIClient().get(reverse("country-list"), {"status": "AVAILABLE", "lang": "fr"})

    assert [row["code"] for row in response.data] == ["US"]
    assert response.data[0]["legal_system"]["display_name"] == "Common law"
    france = APIClient().get(reverse("country-list"), HTTP_ACCEPT_LANGUAGE="fr-FR,fr;q=0.9")
    fr_row = next(row for row in france.data if row["code"] == "FR")
    assert fr_row["legal_system"]["display_name"] == "Droit civil"


@pytest.mark.django_db
def test_language_catalog_marks_which_languages_the_app_ships() -> None:
    response = APIClient().get(reverse("language-list"), {"ui": "1"})

    assert [row["code"] for row in response.data] == ["en", "fr", "es"]
    arabic = next(
        row for row in APIClient().get(reverse("language-list")).data if row["code"] == "ar"
    )
    assert arabic["direction"] == "rtl"


@pytest.mark.django_db
def test_every_country_has_a_national_jurisdiction() -> None:
    response = APIClient().get(reverse("jurisdiction-list"), {"country": "CM"})

    assert [(row["code"], row["level"]) for row in response.data] == [("CM", "NATIONAL")]
    us_codes = {
        row["code"] for row in APIClient().get(reverse("jurisdiction-list"), {"country": "US"}).data
    }
    assert {"US", "US-FED", "US-NY"} <= us_codes


# --- registration & profile -------------------------------------------------------------------


@pytest.mark.django_db
def test_registration_derives_language_locale_and_timezone_from_country() -> None:
    response = APIClient().post(
        reverse("register"),
        {"email": "avocat@example.cm", "password": PASSWORD, "country": "cm"},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["profile"] == {
        "display_name": "",
        "country": "CM",
        "language": "fr",
        "direction": "ltr",
        "locale": "fr-CM",
        "timezone": "Africa/Douala",
        "search_preferences": {},
    }


@pytest.mark.django_db
def test_registration_respects_explicit_language_and_browser_timezone() -> None:
    response = APIClient().post(
        reverse("register"),
        {
            "email": "lawyer@example.ca",
            "password": PASSWORD,
            "country": "CA",
            "language": "fr",
            "timezone": "America/Montreal",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["profile"]["locale"] == "fr-CA"
    assert response.data["profile"]["timezone"] == "America/Montreal"


@pytest.mark.django_db
def test_country_without_shipped_ui_language_falls_back_to_a_shipped_official_language() -> None:
    user = _user(country="MA")  # Morocco: default Arabic (not shipped yet), French official

    assert user.profile.language_id == "fr"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "extra",
    [{"country": "ZZ"}, {"language": "xx"}, {"timezone": "Mars/Olympus_Mons"}],
)
def test_registration_rejects_unknown_country_language_or_timezone(extra) -> None:
    response = APIClient().post(
        reverse("register"),
        {"email": "x@example.com", "password": PASSWORD, **extra},
        format="json",
    )

    assert response.status_code == 400
    assert not get_user_model().objects.filter(email="x@example.com").exists()


@pytest.mark.django_db
def test_session_and_profile_endpoints_expose_and_update_preferences() -> None:
    user = _user(country="US")
    api_client = _signed_in(user)

    session = api_client.get(reverse("session"))
    assert session.data["profile"]["locale"] == "en-US"

    response = api_client.patch(
        reverse("profile"), {"language": "es", "country": "MX"}, format="json"
    )

    assert response.status_code == 200
    assert response.data["locale"] == "es-MX"
    assert UserProfile.objects.get(user=user).language_id == "es"


# --- workspaces -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_workspace_country_defaults_from_owner_profile_with_country_defaults() -> None:
    owner = _user(country="SN")

    organization = create_organization(owner=owner, name="Cabinet Diop").organization

    assert organization.country_id == "SN"
    assert organization.currency_code == "XOF"
    assert organization.timezone == "Africa/Dakar"
    assert organization.default_language_id == "fr"
    assert list(organization.working_languages.values_list("code", flat=True)) == ["fr"]


@pytest.mark.django_db
def test_bilingual_workspace_via_api() -> None:
    api_client = _signed_in(_user(country="CM"))

    response = api_client.post(
        reverse("organization-create"),
        {
            "name": "Cabinet Yaoundé",
            "organization_type": "LAW_FIRM",
            "country": "CM",
            "default_language": "fr",
            "working_languages": ["fr", "en"],
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["country"] == "CM"
    assert response.data["country_launch_status"] == "BETA"
    assert response.data["working_languages"] == ["fr", "en"]
    assert response.data["currency_code"] == "XAF"


@pytest.mark.django_db
def test_waitlist_country_blocks_workspace_and_offers_waitlist() -> None:
    owner = _user(email="anwalt@example.de", country="DE")
    api_client = _signed_in(owner)

    response = api_client.post(
        reverse("organization-create"), {"name": "Kanzlei", "country": "DE"}, format="json"
    )

    assert response.status_code == 409
    assert response.data["code"] == "country_not_available"
    assert not Organization.objects.filter(name="Kanzlei").exists()

    for _ in range(2):  # idempotent
        joined = api_client.post(
            reverse("country-waitlist"),
            {"country": "DE", "email": "Anwalt@example.de", "organization_name": "Kanzlei"},
            format="json",
        )
        assert joined.status_code == 201
    entry = CountryWaitlistEntry.objects.get(country_id="DE")
    assert entry.email == "anwalt@example.de"
    assert entry.user == owner


@pytest.mark.django_db
def test_opening_a_country_is_a_data_change_not_a_deploy() -> None:
    owner = _user(country="DE")
    Country.objects.filter(code="DE").update(launch_status=Country.LaunchStatus.BETA)

    organization = create_organization(owner=owner, name="Kanzlei").organization

    assert organization.country_id == "DE"
    assert organization.default_language_id == "en"  # German UI not shipped yet


# --- professionals & directory ----------------------------------------------------------------


@pytest.mark.django_db
def test_professional_types_are_country_specific_and_localized() -> None:
    def codes(country):
        data = APIClient().get(reverse("professional-type-list"), {"country": country}).data
        return {row["code"] for row in data}

    france, britain = codes("FR"), codes("GB")
    assert {"NOTARY", "JUDICIAL_OFFICER"} <= france
    assert not {"SOLICITOR", "BARRISTER"} & france
    assert {"SOLICITOR", "BARRISTER"} <= britain
    assert "NOTARY" not in britain
    assert "ADVOCATE" in codes("CM") and "NOTARY" in codes("CM")  # bijural Cameroon
    assert "CORPORATE_ATTORNEY" in france  # universal types stay everywhere

    localized = APIClient().get(reverse("professional-type-list"), {"country": "FR", "lang": "fr"})
    notary = next(row for row in localized.data if row["code"] == "NOTARY")
    assert notary["display_name"] == "Notaire"
    assert notary["is_country_specific"] is True


@pytest.mark.django_db
def test_cannot_pick_a_profession_that_does_not_exist_in_the_firms_country() -> None:
    owner = _user(country="FR")
    organization = create_organization(owner=owner, name="Cabinet").organization

    with pytest.raises(Exception, match="not offered in your country"):
        create_legal_professional(
            organization=organization,
            user=owner,
            professional_type=ProfessionalType.objects.get(code="SOLICITOR"),
        )


@pytest.mark.django_db
def test_professional_profile_inherits_language_and_national_jurisdiction() -> None:
    owner = _user(country="CM", language="en")
    organization = create_organization(owner=owner, name="Chambers").organization

    profile = create_legal_professional(
        organization=organization,
        user=owner,
        professional_type=ProfessionalType.objects.get(code="ADVOCATE"),
        spoken_languages=["en", "fr"],
    )

    assert profile.preferred_language == "en"
    assert profile.timezone == "Africa/Douala"
    assert profile.default_jurisdiction.code == "CM"
    assert set(profile.spoken_languages.values_list("code", flat=True)) == {"en", "fr"}


@pytest.mark.django_db
def test_directory_filters_by_country_and_spoken_language() -> None:
    for email, country, languages in [
        ("a@example.cm", "CM", ["fr", "en"]),
        ("b@example.fr", "FR", ["fr"]),
        ("c@example.com", "US", ["en", "es"]),
    ]:
        owner = _user(email=email, country=country)
        organization = create_organization(owner=owner, name=email).organization
        profile = create_legal_professional(
            organization=organization,
            user=owner,
            professional_type=ProfessionalType.objects.get(code="GENERAL_PRACTICE_ATTORNEY"),
            spoken_languages=languages,
        )
        LegalProfessional.objects.filter(id=profile.id).update(is_public_listed=True)
        verify_lawyer(profile)
    directory = reverse("professional-directory")

    french = APIClient().get(directory, {"language": "fr"}).data["results"]
    in_cameroon = APIClient().get(directory, {"country": "cm", "language": "fr"}).data["results"]
    spanish = APIClient().get(directory, {"language": "es"}).data["results"]

    assert {row["organization_name"] for row in french} == {"a@example.cm", "b@example.fr"}
    assert [row["country"] for row in in_cameroon] == ["CM"]
    assert len(spanish) == 1
    assert set(spanish[0]["spoken_languages"]) == {"en", "es"}


# --- clients ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_client_defaults_to_firm_country_and_language_but_can_differ() -> None:
    owner = _user(country="BE")
    organization = create_organization(
        owner=owner, name="Cabinet", working_languages=["fr", "nl"]
    ).organization

    local = create_client(organization=organization, created_by=owner, display_name="Local")
    expat = create_client(
        organization=organization,
        created_by=owner,
        display_name="Expat",
        country="ES",
        preferred_language="es",
    )

    assert (local.country_id, local.preferred_language_id) == ("BE", "fr")
    assert (expat.country_id, expat.preferred_language_id) == ("ES", "es")
