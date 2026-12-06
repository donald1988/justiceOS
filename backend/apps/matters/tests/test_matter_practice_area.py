"""Matters are classified with the shared practice-area list, not free text."""

import uuid

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.ai.tests.test_ai_security import _activate, _authenticated_client
from apps.clients.services import create_client
from apps.matters.models import Matter
from apps.organizations.services import create_organization
from apps.professionals.models import PracticeArea


@pytest.fixture
def firm():
    owner = get_user_model().objects.create_user("matters@firm.test", "Strong-password-2026")
    result = create_organization(owner=owner, name="Area Firm", timezone="UTC")
    client = create_client(organization=result.organization, created_by=owner, display_name="C")
    api = _authenticated_client(owner)
    _activate(api, result.organization.id)
    return result, client, api


def _create(api, result, client, **extra):
    body = {
        "title": "Custody dispute",
        "client_id": str(client.id),
        "lead_lawyer_membership_id": str(result.membership.id),
        **extra,
    }
    return api.post(reverse("matter-list-create"), body, format="json")


@pytest.mark.django_db
def test_practice_area_is_saved_and_fills_the_type(firm) -> None:
    result, client, api = firm
    area = PracticeArea.objects.get(code="FAMILY_LAW")
    response = _create(api, result, client, practice_area_id=str(area.id))
    assert response.status_code == 201
    matter = Matter.objects.get(id=response.json()["id"])
    assert matter.practice_area == area
    assert matter.matter_type == area.display_name


@pytest.mark.django_db
def test_practice_area_is_optional_and_unknown_ids_are_rejected(firm) -> None:
    result, client, api = firm
    assert _create(api, result, client).status_code == 201
    unknown = _create(api, result, client, practice_area_id=str(uuid.uuid4()))
    assert unknown.status_code == 400


# --- the firm's own areas -----------------------------------------------------------------------


@pytest.mark.django_db
def test_firm_adds_its_own_area_and_uses_it_on_a_matter(firm) -> None:
    result, client, api = firm
    url = reverse("firm-practice-areas")
    created = api.post(url, {"name": "  Maritime   law "}, format="json")
    assert created.status_code == 201 and created.json()["name"] == "Maritime law"
    # Same name again (any case): the existing area comes back, no duplicate.
    again = api.post(url, {"name": "MARITIME LAW"}, format="json")
    assert again.status_code == 200 and again.json()["id"] == created.json()["id"]
    assert [area["name"] for area in api.get(url).json()] == ["Maritime law"]

    response = _create(api, result, client, firm_practice_area_id=created.json()["id"])
    assert response.status_code == 201
    matter = Matter.objects.get(id=response.json()["id"])
    assert matter.firm_practice_area_id is not None and matter.practice_area is None
    assert matter.matter_type == "Maritime law"


@pytest.mark.django_db
def test_shared_names_and_other_firms_areas_are_refused(firm) -> None:
    result, client, api = firm
    url = reverse("firm-practice-areas")
    shared = PracticeArea.objects.get(code="FAMILY_LAW").display_name
    assert api.post(url, {"name": shared.upper()}, format="json").status_code == 400

    other_owner = get_user_model().objects.create_user("other@firm.test", "Strong-password-2026")
    other = create_organization(owner=other_owner, name="Other Firm", timezone="UTC")
    other_api = _authenticated_client(other_owner)
    _activate(other_api, other.organization.id)
    foreign = other_api.post(url, {"name": "Space law"}, format="json").json()["id"]
    assert api.get(url).json() == []  # never visible to another firm
    assert _create(api, result, client, firm_practice_area_id=foreign).status_code == 400


@pytest.mark.django_db
def test_firm_areas_never_reach_the_public_list(firm) -> None:
    _result, _client, api = firm
    api.post(reverse("firm-practice-areas"), {"name": "Maritime law"}, format="json")
    public = api.get("/api/v1/professionals/practice-areas/").json()
    assert "Maritime law" not in {area["display_name"] for area in public}
