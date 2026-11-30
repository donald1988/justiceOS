"""Directory trust (credential verification), search/pagination, and inquiry decisions."""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.audit.models import AuditEvent
from apps.clients.models import Client, ClientPortalAccess
from apps.organizations.services import create_organization
from apps.professionals.models import (
    DirectoryInquiry,
    LegalProfessional,
    PracticeArea,
    ProfessionalCredential,
    ProfessionalType,
)
from apps.professionals.services import (
    accept_directory_inquiry,
    create_directory_inquiry,
    create_legal_professional,
    decline_directory_inquiry,
    review_credential,
    set_practice_areas,
)
from apps.professionals.tests.test_professional_profile import _authenticated_client
from apps.scheduling.services import get_or_create_scheduling_profile

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _reset_throttles():
    cache.clear()
    yield
    cache.clear()


def _user(email, first="Ada", last="Lovelace", **extra):
    return get_user_model().objects.create_user(
        email, PASSWORD, first_name=first, last_name=last, **extra
    )


def _listed_professional(email, firm, *, first="Ada", last="Lovelace", bio=""):
    owner = _user(email, first=first, last=last)
    result = create_organization(owner=owner, name=firm, timezone="America/New_York")
    profile = create_legal_professional(
        organization=result.organization,
        user=owner,
        professional_type=ProfessionalType.objects.get(code="GENERAL_PRACTICE_ATTORNEY"),
    )
    LegalProfessional.objects.filter(id=profile.id).update(is_public_listed=True, bio=bio)
    profile.refresh_from_db()
    return owner, result, profile


def _firm_client(owner, organization):
    api = _authenticated_client(owner)
    api.put(
        reverse("organization-active"), {"organization_id": str(organization.id)}, format="json"
    )
    return api


def _verified_credential(profile, *, expires_at=None):
    staff = get_user_model().objects.filter(is_staff=True).first() or _user(
        "staff@justiceos.test", is_staff=True
    )
    credential = ProfessionalCredential.objects.create(
        legal_professional=profile,
        jurisdiction_label="New York",
        identifier="NY-123",
        expires_at=expires_at,
    )
    return review_credential(credential=credential, reviewer=staff, approve=True)


# --- credentials ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_professional_can_claim_credential_but_never_self_verify() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    api = _firm_client(owner, result.organization)

    response = api.post(
        reverse("professional-me-credentials"),
        {
            "credential_type": "BAR_ADMISSION",
            "jurisdiction_label": "New York",
            "identifier": "NY-555",
            "status": "VERIFIED",
            "is_verified": True,
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["status"] == "PENDING"
    assert response.data["is_verified"] is False
    credential = ProfessionalCredential.objects.get(id=response.data["id"])
    assert credential.status == ProfessionalCredential.Status.PENDING
    assert AuditEvent.objects.filter(action="professional.credential_submitted").exists()


@pytest.mark.django_db
def test_credential_requires_where_it_applies_and_valid_dates() -> None:
    owner, result, _profile = _listed_professional("ada@firm.test", "Ada Law")
    api = _firm_client(owner, result.organization)
    url = reverse("professional-me-credentials")

    missing_place = api.post(
        url, {"credential_type": "BAR_ADMISSION", "identifier": "X"}, format="json"
    )
    bad_dates = api.post(
        url,
        {
            "credential_type": "BAR_ADMISSION",
            "identifier": "X",
            "jurisdiction_label": "Ontario",
            "issued_at": "2020-01-01",
            "expires_at": "2019-01-01",
        },
        format="json",
    )

    assert missing_place.status_code == 400
    assert bad_dates.status_code == 400


@pytest.mark.django_db
def test_only_staff_can_review_credentials() -> None:
    _owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    credential = ProfessionalCredential.objects.create(
        legal_professional=profile, jurisdiction_label="NY", identifier="1"
    )

    with pytest.raises(ValidationError):
        review_credential(credential=credential, reviewer=profile.user, approve=True)


@pytest.mark.django_db
def test_professional_cannot_delete_another_firms_credential() -> None:
    _owner_a, _result_a, profile_a = _listed_professional("a@firm.test", "A Law")
    owner_b, result_b, _profile_b = _listed_professional("b@firm.test", "B Law")
    credential = _verified_credential(profile_a)
    api_b = _firm_client(owner_b, result_b.organization)

    response = api_b.delete(reverse("professional-me-credential-detail", args=[credential.id]))

    assert response.status_code == 404
    assert ProfessionalCredential.objects.filter(id=credential.id).exists()


# --- public directory -------------------------------------------------------------------------


@pytest.mark.django_db
def test_directory_shows_name_and_verified_badge_only_for_current_verification() -> None:
    _o1, _r1, verified = _listed_professional("v@firm.test", "Verified Law", first="Grace")
    _o2, _r2, expired = _listed_professional("e@firm.test", "Expired Law", first="Edith")
    _o3, _r3, _unverified = _listed_professional("u@firm.test", "Plain Law", first="Uma")
    _verified_credential(verified)
    _verified_credential(expired, expires_at=date.today() - timedelta(days=1))

    response = APIClient().get(reverse("professional-directory"))

    assert response.status_code == 200
    rows = {row["organization_name"]: row for row in response.data["results"]}
    assert rows["Verified Law"]["is_verified"] is True
    assert rows["Verified Law"]["professional_name"] == "Grace Lovelace"
    assert rows["Verified Law"]["verified_credentials"][0]["jurisdiction_label"] == "New York"
    assert rows["Expired Law"]["is_verified"] is False
    assert rows["Plain Law"]["is_verified"] is False
    assert response.data["results"][0]["organization_name"] == "Verified Law"  # sorted first
    assert all("email" not in row for row in response.data["results"])

    only_verified = APIClient().get(reverse("professional-directory"), {"verified": "1"})
    assert [row["organization_name"] for row in only_verified.data["results"]] == ["Verified Law"]


@pytest.mark.django_db
def test_directory_is_paginated() -> None:
    for index in range(3):
        _listed_professional(f"p{index}@firm.test", f"Firm {index}")

    first_page = APIClient().get(reverse("professional-directory"), {"limit": 2})
    second_page = APIClient().get(reverse("professional-directory"), {"limit": 2, "offset": 2})

    assert first_page.data["count"] == 3
    assert len(first_page.data["results"]) == 2
    assert first_page.data["next"]
    assert len(second_page.data["results"]) == 1


@pytest.mark.django_db
def test_directory_search_matches_name_bio_and_practice_area() -> None:
    _o, _r, immigration = _listed_professional(
        "i@firm.test", "Harbor Partners", first="Lucia", last="Moreno", bio="Asylum appeals."
    )
    set_practice_areas(
        legal_professional=immigration,
        practice_area_ids=[PracticeArea.objects.get(code="IMMIGRATION").id],
        primary_id=None,
    )
    _listed_professional("o@firm.test", "Other Firm", first="Tom", last="Baker")
    directory = reverse("professional-directory")

    def names(query):
        rows = APIClient().get(directory, {"q": query}).data["results"]
        return [row["organization_name"] for row in rows]

    assert names("moreno") == ["Harbor Partners"]
    assert names("asylum") == ["Harbor Partners"]
    assert names("immigration") == ["Harbor Partners"]
    assert names("lucia harbor") == ["Harbor Partners"]  # every term must match
    assert names("nobody") == []


@pytest.mark.django_db
def test_directory_bookable_filter_uses_scheduling_opt_in() -> None:
    _owner, result, _profile = _listed_professional("b@firm.test", "Bookable Law")
    _listed_professional("n@firm.test", "Not Bookable Law")
    scheduling = get_or_create_scheduling_profile(result.membership)
    scheduling.accepts_online_booking = True
    scheduling.save(update_fields=["accepts_online_booking"])

    rows = APIClient().get(reverse("professional-directory"), {"bookable": "1"}).data["results"]

    assert [row["organization_name"] for row in rows] == ["Bookable Law"]
    assert rows[0]["accepts_online_booking"] is True


# --- inquiry decisions ------------------------------------------------------------------------


def _inquiry(profile, prospect, message="Need help"):
    return create_directory_inquiry(
        legal_professional=profile,
        requested_by=prospect,
        name="Pat Prospect",
        phone="",
        message=message,
        notify=False,
    )


@pytest.mark.django_db
def test_second_inquiry_from_same_person_reuses_the_existing_client() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    prospect = _user("pat@example.test", first="Pat", last="Prospect")

    first_client = accept_directory_inquiry(inquiry=_inquiry(profile, prospect), accepted_by=owner)
    second_client = accept_directory_inquiry(
        inquiry=_inquiry(profile, prospect, "Another matter"), accepted_by=owner
    )

    assert first_client.id == second_client.id
    assert Client.objects.filter(organization=result.organization).count() == 1
    assert ClientPortalAccess.objects.filter(user=prospect).count() == 1
    assert set(DirectoryInquiry.objects.values_list("status", flat=True)) == {"ACCEPTED"}


@pytest.mark.django_db
def test_accepting_twice_is_rejected_without_a_duplicate_client() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    inquiry = _inquiry(profile, _user("pat@example.test"))
    api = _firm_client(owner, result.organization)
    url = reverse("directory-inquiry-accept", args=[inquiry.id])

    first = api.post(url)
    second = api.post(url)

    assert first.status_code == 200
    assert first.data["status"] == "ACCEPTED"
    assert second.status_code == 400
    assert Client.objects.filter(organization=result.organization).count() == 1


@pytest.mark.django_db
def test_decline_closes_inquiry_and_blocks_later_acceptance() -> None:
    owner, result, profile = _listed_professional("ada@firm.test", "Ada Law")
    inquiry = _inquiry(profile, _user("pat@example.test"))
    api = _firm_client(owner, result.organization)

    declined = api.post(
        reverse("directory-inquiry-decline", args=[inquiry.id]),
        {"reason": "Conflict of interest"},
        format="json",
    )
    accept_after = api.post(reverse("directory-inquiry-accept", args=[inquiry.id]))

    assert declined.status_code == 200
    assert declined.data["status"] == "DECLINED"
    assert declined.data["can_accept"] is False
    assert accept_after.status_code == 400
    assert not Client.objects.filter(organization=result.organization).exists()
    event = AuditEvent.objects.get(action="professional.directory_inquiry_declined")
    assert event.metadata["reason"] == "Conflict of interest"


@pytest.mark.django_db
def test_other_firm_cannot_decide_an_inquiry() -> None:
    _owner_a, _result_a, profile_a = _listed_professional("a@firm.test", "A Law")
    owner_b, result_b, _profile_b = _listed_professional("b@firm.test", "B Law")
    inquiry = _inquiry(profile_a, _user("pat@example.test"))
    api_b = _firm_client(owner_b, result_b.organization)

    assert api_b.post(reverse("directory-inquiry-decline", args=[inquiry.id])).status_code == 404
    assert api_b.post(reverse("directory-inquiry-accept", args=[inquiry.id])).status_code == 404
    inquiry.refresh_from_db()
    assert inquiry.status == DirectoryInquiry.Status.NEW


@pytest.mark.django_db
def test_decline_service_rejects_already_decided_inquiry() -> None:
    owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    inquiry = _inquiry(profile, _user("pat@example.test"))
    decline_directory_inquiry(inquiry=inquiry, declined_by=owner)

    with pytest.raises(ValidationError):
        decline_directory_inquiry(inquiry=inquiry, declined_by=owner)


@pytest.mark.django_db
def test_inquiry_creation_is_throttled_per_account() -> None:
    _owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    prospect = _user("pat@example.test")
    api = _authenticated_client(prospect)
    url = reverse("professional-directory-inquiry-create", args=[profile.id])
    payload = {"name": "Pat", "message": "Help", "notice_acknowledged": True}

    statuses = [api.post(url, payload, format="json").status_code for _ in range(11)]

    assert statuses[:10] == [201] * 10
    assert statuses[10] == 429
