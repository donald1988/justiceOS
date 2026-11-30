import pytest
from django.urls import reverse

from apps.notifications.models import Notification
from apps.notifications.services import _safe_link
from apps.professionals.services import accept_directory_inquiry, create_directory_inquiry
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _listed_professional,
    _reset_throttles,  # noqa: F401 - autouse fixture
    _user,
)
from apps.professionals.tests.test_professional_profile import _authenticated_client


def test_links_are_restricted_to_in_app_paths() -> None:
    assert _safe_link("/billing") == "/billing"
    assert _safe_link("https://evil.example") == ""
    assert _safe_link("//evil.example") == ""
    assert _safe_link("/\\evil") == ""


@pytest.mark.django_db
def test_inquiry_flow_notifies_professional_then_prospect(
    django_capture_on_commit_callbacks,
) -> None:
    owner, _result, profile = _listed_professional("ada@firm.test", "Ada Law")
    prospect = _user("pat@example.test")

    with django_capture_on_commit_callbacks(execute=True):
        inquiry = create_directory_inquiry(
            legal_professional=profile, requested_by=prospect, name="Pat", message="Help"
        )
        accept_directory_inquiry(inquiry=inquiry, accepted_by=owner)

    received = Notification.objects.get(kind="INQUIRY_RECEIVED")
    accepted = Notification.objects.get(kind="INQUIRY_ACCEPTED")
    assert received.recipient == owner
    assert accepted.recipient == prospect
    assert accepted.params == {"firm": "Ada Law"}


@pytest.mark.django_db
def test_users_only_see_and_mark_their_own_notifications() -> None:
    alice, bob = _user("alice@example.test"), _user("bob@example.test")
    mine = Notification.objects.create(recipient=alice, kind="INVOICE_ISSUED", title="Mine")
    theirs = Notification.objects.create(recipient=bob, kind="INVOICE_ISSUED", title="Theirs")
    api = _authenticated_client(alice)

    listing = api.get(reverse("notification-list"))
    assert [row["id"] for row in listing.data["results"]] == [str(mine.id)]
    assert listing.data["unread"] == 1

    marked = api.post(reverse("notification-mark-read"), {"ids": [str(theirs.id)]}, format="json")
    assert marked.data["updated"] == 0  # can't touch someone else's notice
    theirs.refresh_from_db()
    assert theirs.read_at is None

    api.post(reverse("notification-mark-read"), {}, format="json")
    assert api.get(reverse("notification-unread-count")).data == {"unread": 0}
    assert api.get(reverse("notification-list"), {"unread": "1"}).data["results"] == []


@pytest.mark.django_db
def test_notifications_require_authentication() -> None:
    from rest_framework.test import APIClient

    assert APIClient().get(reverse("notification-list")).status_code in (401, 403)
