"""Guided intake, conflict screening before acceptance, and the public Legal Services guides."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.audit.models import AuditEvent
from apps.clients.models import Client
from apps.clients.services import create_client
from apps.matters.models import MatterParticipant
from apps.matters.services import create_matter
from apps.professionals.conflicts import names_match, normalize_tokens
from apps.professionals.models import DirectoryInquiry, PracticeArea
from apps.professionals.services import create_directory_inquiry, set_practice_areas
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _firm_client,
    _listed_professional,
    _reset_throttles,  # noqa: F401 - autouse fixture
    _user,
)
from apps.professionals.tests.test_professional_profile import _authenticated_client

# --- name matching ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ("José García", "jose garcia", True),
        ("Maria Lopez", "Maria Elena Lopez", True),
        ("Acme Holdings Inc.", "ACME HOLDINGS", True),
        ("Société Générale S.A.", "Societe Generale", True),
        ("Maria", "Maria Lopez", False),  # single words only match exactly
        ("Acme", "Acme", True),
        ("John Smith", "Jane Smith", False),
        ("", "Anyone", False),
    ],
)
def test_names_match(left, right, expected) -> None:
    assert names_match(left, right) is expected


def test_normalize_drops_entity_suffixes_and_punctuation() -> None:
    assert normalize_tokens("The O'Brien Co., Ltd.") == {"o", "brien"}


# --- intake -----------------------------------------------------------------------------------


def _intake_payload(**overrides):
    payload = {
        "name": "Pat Prospect",
        "message": "My landlord kept my deposit.",
        "practice_area": "REAL_ESTATE",
        "urgency": "SOON",
        "known_deadline": "2027-01-15",
        "other_parties": ["Harbor Rentals LLC", "  harbor rentals llc ", ""],
        "notice_acknowledged": True,
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_guided_intake_is_stored_structured() -> None:
    _owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    api = _authenticated_client(_user("pat@example.test"))

    response = api.post(
        reverse("professional-directory-inquiry-create", args=[profile.id]),
        _intake_payload(),
        format="json",
    )

    assert response.status_code == 201
    inquiry = DirectoryInquiry.objects.get()
    assert inquiry.practice_area.code == "REAL_ESTATE"
    assert inquiry.urgency == "SOON"
    assert str(inquiry.known_deadline) == "2027-01-15"
    assert inquiry.other_parties == ["Harbor Rentals LLC"]  # trimmed, de-duplicated, no blanks
    assert inquiry.notice_acknowledged_at is not None


@pytest.mark.django_db
def test_intake_requires_notice_acknowledgement_and_valid_area() -> None:
    _owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    api = _authenticated_client(_user("pat@example.test"))
    url = reverse("professional-directory-inquiry-create", args=[profile.id])

    unacknowledged = api.post(url, _intake_payload(notice_acknowledged=False), format="json")
    bad_area = api.post(url, _intake_payload(practice_area="ASTROLOGY"), format="json")

    assert unacknowledged.status_code == 400
    assert bad_area.status_code == 400
    assert not DirectoryInquiry.objects.exists()


# --- conflicts --------------------------------------------------------------------------------


def _matter_with_opponent(owner, result, *, client_name, opponent_name):
    client_record = create_client(
        organization=result.organization, created_by=owner, display_name=client_name
    )
    matter = create_matter(
        organization=result.organization,
        created_by=owner,
        client=client_record,
        lead_lawyer=result.membership,
        title=f"{client_name} v. {opponent_name}",
    )
    opponent = create_client(
        organization=result.organization, created_by=owner, display_name=opponent_name
    )
    MatterParticipant.objects.create(
        matter=matter, client=opponent, role=MatterParticipant.Role.OPPOSING_PARTY
    )
    return matter


def _inquiry(profile, prospect, *, name="Pat Prospect", other_parties=()):
    return create_directory_inquiry(
        legal_professional=profile,
        requested_by=prospect,
        name=name,
        message="Help",
        other_parties=list(other_parties),
        notify=False,
    )


@pytest.mark.django_db
def test_other_party_who_is_a_current_client_blocks_acceptance_until_reviewed() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    _matter_with_opponent(owner, result, client_name="Harbor Rentals LLC", opponent_name="X Co")
    inquiry = _inquiry(profile, _user("pat@example.test"), other_parties=["Harbor Rentals"])
    api = _firm_client(owner, result.organization)
    accept_url = reverse("directory-inquiry-accept", args=[inquiry.id])

    screen = api.get(reverse("directory-inquiry-conflicts", args=[inquiry.id]))
    blocked = api.post(accept_url, {}, format="json")

    assert screen.status_code == 200
    assert [hit["matched_name"] for hit in screen.data["conflicts"]] == ["Harbor Rentals LLC"]
    assert screen.data["conflicts"][0]["matter_roles"][0]["role"] == "PRIMARY_CLIENT"
    assert blocked.status_code == 409
    assert blocked.data["code"] == "conflicts_found"
    inquiry.refresh_from_db()
    assert inquiry.status == DirectoryInquiry.Status.NEW
    clients_before = Client.objects.filter(organization=result.organization).count()

    accepted = api.post(accept_url, {"conflicts_reviewed": True}, format="json")

    assert accepted.status_code == 200
    inquiry.refresh_from_db()
    assert inquiry.conflicts_reviewed_by == owner
    assert Client.objects.filter(organization=result.organization).count() == clients_before + 1
    event = AuditEvent.objects.get(action="professional.directory_inquiry_accepted")
    assert event.metadata["conflicts_reviewed"][0]["name"] == "Harbor Rentals LLC"


@pytest.mark.django_db
def test_prospect_recorded_as_opposing_party_is_flagged() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    _matter_with_opponent(owner, result, client_name="Dana Client", opponent_name="Pat Prospect")
    inquiry = _inquiry(profile, _user("pat@example.test"))
    api = _firm_client(owner, result.organization)

    screen = api.get(reverse("directory-inquiry-conflicts", args=[inquiry.id])).data

    assert len(screen["conflicts"]) == 1
    assert screen["conflicts"][0]["matter_roles"][0]["role"] == "OPPOSING_PARTY"


@pytest.mark.django_db
def test_returning_client_is_informational_and_does_not_block() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    create_client(organization=result.organization, created_by=owner, display_name="Pat Prospect")
    inquiry = _inquiry(profile, _user("pat@example.test"))
    api = _firm_client(owner, result.organization)

    screen = api.get(reverse("directory-inquiry-conflicts", args=[inquiry.id])).data
    accepted = api.post(reverse("directory-inquiry-accept", args=[inquiry.id]), {}, format="json")

    assert screen["conflicts"] == []
    assert len(screen["info"]) == 1
    assert accepted.status_code == 200


@pytest.mark.django_db
def test_parties_named_across_inquiries_are_cross_checked() -> None:
    _owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    _inquiry(profile, _user("first@example.test"), name="Sam Tenant", other_parties=["Lee Owner"])
    second = _inquiry(profile, _user("lee@example.test"), name="Lee Owner")
    api = _firm_client(_owner, result.organization)

    screen = api.get(reverse("directory-inquiry-conflicts", args=[second.id])).data

    assert [hit["source"] for hit in screen["conflicts"]] == ["inquiry_other_party"]


@pytest.mark.django_db
def test_conflict_screen_never_sees_another_firms_records() -> None:
    owner_a, result_a, _profile_a = _listed_professional("a@firm.test", "A Law")
    _matter_with_opponent(owner_a, result_a, client_name="Harbor Rentals", opponent_name="Y")
    owner_b, result_b, profile_b = _listed_professional("b@firm.test", "B Law")
    inquiry = _inquiry(profile_b, _user("pat@example.test"), other_parties=["Harbor Rentals"])
    api_b = _firm_client(owner_b, result_b.organization)
    api_a = _firm_client(owner_a, result_a.organization)

    screen = api_b.get(reverse("directory-inquiry-conflicts", args=[inquiry.id])).data
    foreign = api_a.get(reverse("directory-inquiry-conflicts", args=[inquiry.id]))

    assert screen["conflicts"] == []
    assert foreign.status_code == 404


# --- legal services guides --------------------------------------------------------------------


@pytest.mark.django_db
def test_service_guides_are_public_with_listed_counts() -> None:
    _owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    set_practice_areas(
        legal_professional=profile,
        practice_area_ids=[PracticeArea.objects.get(code="IMMIGRATION").id],
        primary_id=None,
    )

    listing = APIClient().get(reverse("service-guide-list"))
    detail = APIClient().get(reverse("service-guide-detail", args=["immigration"]))
    missing = APIClient().get(reverse("service-guide-detail", args=["nope"]))

    assert listing.status_code == 200
    by_code = {row["code"]: row for row in listing.data}
    assert by_code["IMMIGRATION"]["listed_professionals"] == 1
    assert by_code["TAX"]["listed_professionals"] == 0
    assert all(row["summary"] for row in listing.data)  # every area has guide content
    assert detail.data["preparation_checklist"]
    assert missing.status_code == 404


@pytest.mark.django_db
def test_service_guide_uses_translation_when_available() -> None:
    PracticeArea.objects.filter(code="TAX").update(
        guide_translations={"fr": {"summary": "Fiscalité des particuliers et des entreprises."}}
    )

    french = APIClient().get(reverse("service-guide-detail", args=["TAX"]), {"lang": "fr"}).data
    english = APIClient().get(reverse("service-guide-detail", args=["TAX"])).data

    assert french["summary"] == "Fiscalité des particuliers et des entreprises."
    assert french["typical_matters"] == english["typical_matters"]  # falls back per field
    assert english["summary"] != french["summary"]


@pytest.mark.django_db
def test_every_service_guide_is_available_in_french_and_spanish() -> None:
    for area in PracticeArea.objects.filter(is_active=True):
        for language in ("fr", "es"):
            guide = area.guide_translations.get(language, {})
            assert guide.get("summary"), (area.code, language)
            assert guide.get("typical_matters"), (area.code, language)
            assert guide.get("preparation_checklist"), (area.code, language)

    spanish = APIClient().get(reverse("service-guide-detail", args=["FAMILY_LAW"]), {"lang": "es"})
    assert spanish.data["summary"].startswith("Asuntos jurídicos")
