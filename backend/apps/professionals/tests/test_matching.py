"""Matching: deterministic eligibility gate, ranking, AI re-ranking limits and auditing."""

import json
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.clients.services import create_client
from apps.jurisdictions.models import City, Jurisdiction
from apps.organizations.models import Organization
from apps.professionals.models import (
    LegalProfessional,
    MatchRequest,
    MatchResult,
    PracticeArea,
    ProfessionalCredential,
)
from apps.professionals.services import review_credential, save_office, set_practice_areas
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _listed_professional,
    _reset_throttles,  # noqa: F401 - autouse fixture
    _user,
)
from apps.professionals.tests.test_professional_profile import _authenticated_client
from apps.staff.services import set_roles

URL = "professional-match"


def _lawyer(email, firm, *, country="US", licensed_in=None, verified=True, area="FAMILY_LAW",
            expires=None, languages=(), city=None, years=None):  # fmt: skip
    owner, result, profile = _listed_professional(email, firm)
    Organization.objects.filter(id=result.organization.id).update(country_id=country)
    set_practice_areas(
        legal_professional=profile,
        practice_area_ids=[PracticeArea.objects.get(code=area).id],
        primary_id=PracticeArea.objects.get(code=area).id,
    )
    updates = {}
    if city:
        updates["city"] = City.objects.get(country_id=country, name=city)
    if years:
        updates["years_of_experience"] = years
    if updates:
        LegalProfessional.objects.filter(id=profile.id).update(**updates)
    if languages:
        from apps.jurisdictions.models import Language

        profile.spoken_languages.set(Language.objects.filter(code__in=languages))
    if licensed_in:
        credential = ProfessionalCredential.objects.create(
            legal_professional=profile,
            jurisdiction=Jurisdiction.objects.get(code=licensed_in),
            jurisdiction_label=licensed_in,
            identifier="X",
            expires_at=expires,
        )
        if verified:
            staff = _user(f"staff-{email}", is_staff=True)
            set_roles(staff, {"verification_reviewer"})
            review_credential(credential=credential, reviewer=staff, approve=True)
    profile.refresh_from_db()
    return owner, result, profile


def _match(client_user=None, **payload):
    from django.contrib.auth import get_user_model

    user = client_user or (
        get_user_model().objects.filter(email="client@example.test").first()
        or _user("client@example.test")
    )
    api = _authenticated_client(user)
    body = {"country": "US", "matter_jurisdiction": "US-TX", "practice_area": "FAMILY_LAW"}
    body.update(payload)
    return api.post(reverse(URL), body, format="json")


def _ranked(response):
    return [row["professional"]["organization_name"] for row in response.data["results"]]


# --- Layer A: eligibility ---------------------------------------------------------------------


@pytest.mark.django_db
def test_only_verified_unexpired_licence_for_the_matter_state_is_eligible() -> None:
    _lawyer("ok@f.test", "Texas Licensed", licensed_in="US-TX")
    _lawyer("ny@f.test", "New York Only", licensed_in="US-NY")
    _lawyer("claim@f.test", "Unverified Claim", licensed_in="US-TX", verified=False)
    _lawyer(
        "old@f.test",
        "Expired Licence",
        licensed_in="US-TX",
        expires=date.today() - timedelta(days=1),
    )
    _lawyer("none@f.test", "No Credential")

    response = _match()

    assert response.status_code == 200
    assert _ranked(response) == ["Texas Licensed"]
    assert response.data["exclusions"]["no_verified_licence_for_jurisdiction"] == 4
    row = response.data["results"][0]
    assert row["professional"]["is_verified"] is True
    assert {"code": "licensed", "jurisdiction": "US-TX"} in row["reasons"]


@pytest.mark.django_db
def test_national_admission_covers_the_whole_country() -> None:
    _lawyer("cm@f.test", "Douala Avocats", country="CM", licensed_in="CM")

    response = _match(country="CM", matter_jurisdiction="CM")

    assert _ranked(response) == ["Douala Avocats"]


@pytest.mark.django_db
def test_provincial_admission_does_not_cover_another_province() -> None:
    _lawyer("on@f.test", "Ontario Counsel", country="CA", licensed_in="CA-ON")
    _lawyer("qc@f.test", "Quebec Counsel", country="CA", licensed_in="CA-QC")

    assert _ranked(_match(country="CA", matter_jurisdiction="CA-ON")) == ["Ontario Counsel"]


@pytest.mark.django_db
def test_federal_matter_accepts_state_admission_but_flags_court_admission() -> None:
    _lawyer("tx@f.test", "Texas Licensed", licensed_in="US-TX")

    response = _match(matter_jurisdiction="US-FED")

    assert _ranked(response) == ["Texas Licensed"]
    assert {"code": "court_admission_not_verified"} in response.data["results"][0]["reasons"]


@pytest.mark.django_db
def test_practice_area_and_jurisdiction_validation() -> None:
    _lawyer("tx@f.test", "Family Firm", licensed_in="US-TX", area="FAMILY_LAW")
    _lawyer("tax@f.test", "Tax Firm", licensed_in="US-TX", area="TAX")

    assert _ranked(_match(practice_area="TAX")) == ["Tax Firm"]
    assert _match(matter_jurisdiction="CM").status_code == 400  # not in the chosen country
    assert _match(practice_area="ASTROLOGY").status_code == 400


@pytest.mark.django_db
def test_consultation_type_is_a_hard_requirement() -> None:
    owner, result, office_lawyer = _lawyer("office@f.test", "Office Firm", licensed_in="US-TX")
    office_lawyer.offices.set(
        [
            save_office(
                organization=result.organization, actor=owner, city=City.objects.get(name="Dallas")
            )
        ]
    )
    _lawyer("nooffice@f.test", "Remote Firm", licensed_in="US-TX")

    response = _match(consultation="in_person")

    assert _ranked(response) == ["Office Firm"]
    assert response.data["exclusions"]["consultation_type_unavailable"] == 1


@pytest.mark.django_db
def test_conflict_excludes_firm_without_revealing_it() -> None:
    owner, result, _p = _lawyer("conf@f.test", "Conflicted Firm", licensed_in="US-TX")
    create_client(
        organization=result.organization, created_by=owner, display_name="Harbor Rentals LLC"
    )
    _lawyer("clean@f.test", "Clean Firm", licensed_in="US-TX")

    response = _match(other_parties=["Harbor Rentals"])

    assert _ranked(response) == ["Clean Firm"]
    assert response.data["exclusions"] == {"conflict_check": 1}
    assert "Conflicted" not in json.dumps(response.data)


@pytest.mark.django_db
def test_practice_area_is_suggested_from_the_description_when_missing() -> None:
    _lawyer("tx@f.test", "Family Firm", licensed_in="US-TX", area="FAMILY_LAW")
    _lawyer("tax@f.test", "Tax Firm", licensed_in="US-TX", area="TAX")

    response = _match(
        practice_area="", description="We are getting a divorce and need to agree on custody."
    )

    assert response.data["practice_area"] == "FAMILY_LAW"
    assert response.data["practice_area_was_suggested"] is True
    assert _ranked(response) == ["Family Firm"]


# --- Layer B: ranking -------------------------------------------------------------------------


@pytest.mark.django_db
def test_ranking_prefers_language_and_location_with_reasons() -> None:
    _lawyer("a@f.test", "Austin Generalist", licensed_in="US-TX", city="Austin")
    _lawyer("b@f.test", "Dallas Spanish", licensed_in="US-TX", city="Dallas", languages=("es",))

    dallas = City.objects.get(country_id="US", name="Dallas")
    response = _match(language="es", city_id=str(dallas.id))

    assert _ranked(response) == ["Dallas Spanish", "Austin Generalist"]
    codes = [reason["code"] for reason in response.data["results"][0]["reasons"]]
    assert "speaks_language" in codes and "same_city" in codes


# --- audit & privacy --------------------------------------------------------------------------


@pytest.mark.django_db
def test_match_is_audited_without_storing_the_description() -> None:
    _lawyer("tx@f.test", "Texas Licensed", licensed_in="US-TX")
    private_text = "My spouse hid assets in an account at Example Bank."

    _match(description=private_text)

    request = MatchRequest.objects.get()
    assert request.description_chars == len(private_text)
    assert private_text not in json.dumps(
        {field.name: str(getattr(request, field.name)) for field in MatchRequest._meta.fields}
    )
    assert MatchResult.objects.filter(request=request).count() == 1


@pytest.mark.django_db
def test_visitors_can_match_without_conflict_probing_or_ai() -> None:
    """Visitors see who can handle their case before signing up, but the conflict check
    (which would reveal which firms act for whom) and AI re-ranking need an account."""
    from rest_framework.test import APIClient

    owner, result, _p = _lawyer("conf@f.test", "Busy Firm", licensed_in="US-TX")
    create_client(
        organization=result.organization, created_by=owner, display_name="Harbor Rentals LLC"
    )
    body = {
        "country": "US",
        "matter_jurisdiction": "US-TX",
        "practice_area": "FAMILY_LAW",
        "other_parties": ["Harbor Rentals"],
    }
    with (
        patch("apps.professionals.matching.ai_rerank") as rerank,
        override_settings(AI_PROVIDER_MODE="anthropic"),
    ):
        response = APIClient().post(reverse(URL), {**body, "description": "x" * 40}, format="json")
    assert response.status_code == 200
    assert _ranked(response) == ["Busy Firm"]
    assert response.data["signed_in"] is False and response.data["conflict_checked"] is False
    rerank.assert_not_called()
    assert MatchRequest.objects.get().requested_by is None

    # Signed in, the same parties trigger the conflict check.
    signed_in = _match(other_parties=["Harbor Rentals"])
    assert _ranked(signed_in) == [] and signed_in.data["conflict_checked"] is True


# --- AI re-ranking cannot override eligibility ------------------------------------------------


def _claude(ranking):
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=json.dumps({"ranking": ranking}))],
        stop_reason="end_turn",
        model="claude-sonnet-5-5",
    )
    client = MagicMock()
    client.messages.create.return_value = response
    return client


@override_settings(AI_PROVIDER_MODE="anthropic")
@pytest.mark.django_db
def test_ai_can_reorder_but_never_add_ineligible_professionals() -> None:
    _o, _r, first = _lawyer("a@f.test", "Alpha Law", licensed_in="US-TX")
    _o, _r, second = _lawyer("b@f.test", "Beta Law", licensed_in="US-TX")
    _o, _r, outsider = _lawyer("c@f.test", "Ineligible NY", licensed_in="US-NY")
    client = _claude(
        [
            {"id": str(outsider.id), "explanation": "Injected"},
            {"id": str(second.id), "explanation": "Best fit for custody questions."},
        ]
    )

    with patch("apps.ai.claude._client", return_value=client):
        response = _match(description="Custody question")

    assert _ranked(response) == ["Beta Law", "Alpha Law"]  # reordered, outsider dropped
    assert response.data["method"] == "AI_RERANK"
    assert response.data["results"][0]["ai_explanation"] == "Best fit for custody questions."
    schema = client.messages.create.call_args.kwargs["output_config"]["format"]["schema"]
    allowed = schema["properties"]["ranking"]["items"]["properties"]["id"]["enum"]
    assert str(outsider.id) not in allowed
    assert {first.id, second.id} == {LegalProfessional.objects.get(id=i).id for i in allowed}


@override_settings(AI_PROVIDER_MODE="anthropic")
@pytest.mark.django_db
def test_ai_failure_falls_back_to_deterministic_order() -> None:
    _lawyer("a@f.test", "Alpha Law", licensed_in="US-TX", years=20)
    _lawyer("b@f.test", "Beta Law", licensed_in="US-TX")
    client = MagicMock()
    client.messages.create.side_effect = RuntimeError("network down")

    with patch("apps.ai.claude._client", return_value=client):
        response = _match(description="Custody question")

    assert response.status_code == 200
    assert response.data["method"] == "DETERMINISTIC"
    assert _ranked(response) == ["Alpha Law", "Beta Law"]
