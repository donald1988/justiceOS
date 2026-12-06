"""Clients with their own account: the client shares a one-time code, the firm connects it."""

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.ai.tests.test_ai_security import _activate, _authenticated_client
from apps.clients.connect import (
    connect_client_account,
    get_connect_code,
    normalize_code,
    preview_account,
)
from apps.clients.models import ClientPortalAccess
from apps.clients.services import create_client
from apps.notifications.models import Notification
from apps.organizations.services import create_organization

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


def _person(email, first="Dana", last="Client"):
    return get_user_model().objects.create_user(email, PASSWORD, first_name=first, last_name=last)


def _connect(client, person, owner):
    code = get_connect_code(person).code
    return connect_client_account(client=client, code=code, connected_by=owner)


@pytest.fixture
def firm():
    owner = _person("lawyer@firm.test", "Lee", "Lawyer")
    result = create_organization(owner=owner, name="Harbor Law", timezone="UTC")
    client = create_client(
        organization=result.organization, created_by=owner, display_name="Dana Client"
    )
    api = _authenticated_client(owner)
    _activate(api, result.organization.id)
    return owner, result, client, api


def test_codes_are_normalized_and_unambiguous() -> None:
    assert normalize_code(" k7qm 4xpd ") == "K7QM-4XPD"
    assert normalize_code("K7QM-4XP") == ""  # too short
    assert normalize_code("K7QM-4XP0") == ""  # 0 is never used (looks like O)


@pytest.mark.django_db
def test_client_sees_a_stable_code_until_it_is_used_or_renewed() -> None:
    dana = _person("dana@example.test")
    api = _authenticated_client(dana)
    url = reverse("portal-connect-code")
    first = api.get(url).json()["code"]
    assert normalize_code(first) == first
    assert api.get(url).json()["code"] == first
    renewed = api.post(url).json()["code"]
    assert renewed != first


@pytest.mark.django_db
def test_firm_previews_then_connects_with_the_code_and_the_code_is_one_time(firm) -> None:
    owner, result, client, api = firm
    dana = _person("dana@example.test")
    code = get_connect_code(dana).code

    preview = api.post(
        reverse("client-account-preview", args=[client.id]), {"code": code.lower()}, format="json"
    ).json()
    assert preview == {
        "name": "Dana Client",
        "email": "da••@example.test",
        "already_connected": False,
    }

    with patch("apps.clients.connect.send_email") as email:
        from django.test import TestCase

        with TestCase.captureOnCommitCallbacks(execute=True):
            response = api.post(
                reverse("client-accounts", args=[client.id]), {"code": code}, format="json"
            )
    assert response.status_code == 201
    assert response.json()[0]["name"] == "Dana Client"
    assert ClientPortalAccess.objects.filter(client=client, user=dana, is_active=True).exists()
    assert email.call_args.kwargs["key"] == "client.account_connected"
    assert Notification.objects.filter(recipient=dana, kind="CLIENT_ACCOUNT_CONNECTED").exists()

    # The used code no longer works; the client has a fresh one.
    assert get_connect_code(dana).code != code
    other = create_client(organization=result.organization, created_by=owner, display_name="X")
    with pytest.raises(ValidationError):
        connect_client_account(client=other, code=code, connected_by=owner)

    # The client now sees the firm in their portal.
    portal = _authenticated_client(dana).get(reverse("portal-client-list")).json()
    assert portal == [
        {"id": str(client.id), "display_name": "Dana Client", "organization_name": "Harbor Law"}
    ]


@pytest.mark.django_db
def test_wrong_code_reveals_nothing(firm) -> None:
    _owner, _result, client, api = firm
    response = api.post(
        reverse("client-account-preview", args=[client.id]), {"code": "AAAA-BBBB"}, format="json"
    )
    assert response.status_code == 400
    assert "doesn't match any client account" in response.json()["detail"]


@pytest.mark.django_db
def test_cannot_connect_a_colleague_or_a_client_of_another_firm(firm) -> None:
    owner, result, client, _api = firm
    with pytest.raises(ValidationError, match="member of your organization"):
        preview_account(client=client, code=get_connect_code(owner).code)

    # Firm B can't touch firm A's client file even with a valid code.
    other_owner = _person("other@firm.test")
    other = create_organization(owner=other_owner, name="Other", timezone="UTC")
    other_api = _authenticated_client(other_owner)
    _activate(other_api, other.organization.id)
    dana = _person("dana@example.test")
    response = other_api.post(
        reverse("client-accounts", args=[client.id]),
        {"code": get_connect_code(dana).code},
        format="json",
    )
    assert response.status_code == 404
    assert not ClientPortalAccess.objects.exists()


@pytest.mark.django_db
def test_client_or_firm_can_disconnect(firm) -> None:
    owner, _result, client, api = firm
    dana = _person("dana@example.test")
    access = _connect(client, dana, owner)

    dana_api = _authenticated_client(dana)
    assert dana_api.post(reverse("portal-client-disconnect", args=[client.id])).status_code == 204
    access.refresh_from_db()
    assert not access.is_active
    assert dana_api.get(reverse("portal-client-list")).json() == []

    access = _connect(client, dana, owner)
    assert (
        api.delete(reverse("client-account-detail", args=[client.id, access.id])).status_code == 204
    )
    assert api.get(reverse("client-accounts", args=[client.id])).json() == []


@pytest.mark.django_db
def test_firm_adds_a_client_straight_from_the_code(firm) -> None:
    owner, result, _client, api = firm
    dana = _person("dana@example.test")
    from apps.accounts.services import get_or_create_profile
    from apps.jurisdictions.models import Country, Language

    profile = get_or_create_profile(dana)
    profile.country = Country.objects.get(code="FR")
    profile.language = Language.objects.get(code="fr")
    profile.save()
    code = get_connect_code(dana).code
    url = reverse("client-from-code")

    preview = api.post(url, {"code": code}, format="json").json()
    assert preview["name"] == "Dana Client" and preview["existing_client"] is None

    response = api.post(url, {"code": code, "confirm": True}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["display_name"] == "Dana Client" and body["created"] is True
    assert body["primary_email"] == "dana@example.test"
    assert body["country"] == "FR" and body["preferred_language"] == "fr"
    connected = ClientPortalAccess.objects.filter(client_id=body["id"], user=dana, is_active=True)
    assert connected.exists()

    # With the new code, the firm is told it already has this client: no duplicate file.
    again = get_connect_code(dana).code
    existing = api.post(url, {"code": again}, format="json").json()["existing_client"]
    assert existing["id"] == body["id"]
    repeat = api.post(url, {"code": again, "confirm": True}, format="json")
    assert repeat.status_code == 200 and repeat.json()["id"] == body["id"]


@pytest.mark.django_db
def test_adding_from_an_unknown_code_creates_nothing(firm) -> None:
    _owner, result, _client, api = firm
    before = result.organization.clients.count()
    body = {"code": "AAAA-BBBB", "confirm": True}
    response = api.post(reverse("client-from-code"), body, format="json")
    assert response.status_code == 400
    assert result.organization.clients.count() == before
