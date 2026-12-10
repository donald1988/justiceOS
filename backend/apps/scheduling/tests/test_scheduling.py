"""Tasks, calendar, availability engine, auto-planning and online consultation booking."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.accounts.services import register_user
from apps.clients.services import create_client
from apps.court_prep.models import CourtEvent, Deadline
from apps.matters.services import create_matter
from apps.organizations.services import create_organization
from apps.professionals.models import LegalProfessional, ProfessionalType
from apps.professionals.services import create_legal_professional
from apps.scheduling.availability import bookable_slots
from apps.scheduling.models import CalendarEvent, ConsultationBooking, SchedulingProfile, Task
from apps.scheduling.services import (
    auto_plan_tasks,
    create_task,
    get_or_create_scheduling_profile,
    update_task,
)
from apps.verification.testing import verify_lawyer

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture
NY = ZoneInfo("America/New_York")
MONDAY = date(2026, 12, 7)  # a Monday, outside any DST transition
EARLY_MONDAY = datetime(2026, 12, 7, 7, 0, tzinfo=NY)


@pytest.fixture(autouse=True)
def _reset_throttles():
    cache.clear()
    yield
    cache.clear()


def _signed_in(user) -> APIClient:
    api_client = APIClient()
    api_client.force_login(user)
    UserSession.objects.create(user=user, session_key=api_client.session.session_key)
    return api_client


def _activate(api_client, organization) -> None:
    response = api_client.put(
        reverse("organization-active"), {"organization_id": str(organization.id)}, format="json"
    )
    assert response.status_code == 200


def _lawyer(email="lawyer@example.com", **profile_fields):
    user, _ = register_user(
        email=email, password=PASSWORD, first_name="Grace", last_name="Okafor", country="US"
    )
    result = create_organization(owner=user, name=f"Firm {email}", timezone="America/New_York")
    professional = create_legal_professional(
        organization=result.organization,
        user=user,
        professional_type=ProfessionalType.objects.get(code="GENERAL_PRACTICE_ATTORNEY"),
    )
    LegalProfessional.objects.filter(id=professional.id).update(
        is_public_listed=True, timezone="America/New_York"
    )
    verify_lawyer(professional)
    profile = get_or_create_scheduling_profile(result.membership)
    defaults = {
        "timezone": "America/New_York",
        "accepts_online_booking": True,
        "zoom_link": "https://zoom.us/j/123456789",
    }
    SchedulingProfile.objects.filter(id=profile.id).update(**{**defaults, **profile_fields})
    return user, result, professional


def _profile(membership) -> SchedulingProfile:
    return SchedulingProfile.objects.prefetch_related("windows").get(membership=membership)


def _client_user(email="client@example.com"):
    user, _ = register_user(email=email, password=PASSWORD, first_name="Sam", country="US")
    return user


# --- availability engine ----------------------------------------------------------------------


@pytest.mark.django_db
def test_default_hours_produce_slots_and_busy_time_plus_buffer_is_excluded() -> None:
    user, result, _ = _lawyer(minimum_notice_hours=0)
    CalendarEvent.objects.create(
        organization=result.organization,
        owner=result.membership,
        created_by=user,
        title="Partner meeting",
        start_at=datetime(2026, 12, 7, 10, 0, tzinfo=NY),
        end_at=datetime(2026, 12, 7, 11, 0, tzinfo=NY),
    )

    slots = bookable_slots(_profile(result.membership), MONDAY, 1, now=EARLY_MONDAY)

    local = [slot.astimezone(NY).time() for slot in slots]
    # 30-min slots in 09-12 and 13-17; 10:00-11:00 meeting padded by the 10-minute buffer.
    assert local[:2] == [time(9, 0), time(11, 30)]
    assert time(13, 0) in local and time(16, 30) in local and time(17, 0) not in local
    assert time(12, 0) not in local  # lunch gap


@pytest.mark.django_db
def test_court_events_on_led_matters_block_booking() -> None:
    user, result, _ = _lawyer(minimum_notice_hours=0)
    client = create_client(organization=result.organization, created_by=user, display_name="C")
    matter = create_matter(
        organization=result.organization,
        created_by=user,
        client=client,
        lead_lawyer=result.membership,
        title="State v. Doe",
    )
    CourtEvent.objects.create(
        organization=result.organization,
        matter=matter,
        scheduled_at=datetime(2026, 12, 7, 13, 0, tzinfo=NY),
        created_by=user,
    )

    local = [
        slot.astimezone(NY).time()
        for slot in bookable_slots(_profile(result.membership), MONDAY, 1, now=EARLY_MONDAY)
    ]

    assert time(13, 0) not in local and time(14, 30) not in local
    assert time(15, 30) in local


@pytest.mark.django_db
def test_minimum_notice_weekends_and_daily_limit_are_respected() -> None:
    _, result, _ = _lawyer(minimum_notice_hours=48, daily_booking_limit=1)
    profile = _profile(result.membership)

    slots = bookable_slots(profile, MONDAY, 7, now=EARLY_MONDAY)

    days = {slot.astimezone(NY).date() for slot in slots}
    assert min(days) == date(2026, 12, 9)  # 48h notice from Monday 07:00
    assert not {date(2026, 12, 12), date(2026, 12, 13)} & days  # weekend


# --- booking flow (API) -----------------------------------------------------------------------


def _first_slot(professional_id) -> str:
    response = APIClient().get(
        reverse("scheduling-public-availability", kwargs={"professional_id": professional_id}),
        {"days": 31},
    )
    assert response.status_code == 200
    assert response.data["slots"], "expected at least one free slot"
    return response.data["slots"][0]


@pytest.mark.django_db
def test_client_books_a_slot_and_the_schedule_and_todo_update_themselves() -> None:
    lawyer, result, professional = _lawyer()
    availability = APIClient().get(
        reverse("scheduling-public-availability", kwargs={"professional_id": professional.id})
    )
    assert availability.data["locations"] == ["ZOOM", "TEAMS", "GOOGLE_MEET", "PHONE"]
    assert set(availability.data) == {
        "accepts_online_booking",
        "timezone",
        "duration_minutes",
        "locations",
        "booking_window_ends",
        "slots",
    }  # free times only — nothing about what the lawyer is busy with
    slot = _first_slot(professional.id)
    client_api = _signed_in(_client_user())
    url = reverse("scheduling-booking-create", kwargs={"professional_id": professional.id})

    response = client_api.post(
        url,
        {
            "start_at": slot,
            "location_type": "ZOOM",
            "name": "Sam Client",
            "message": "Lease dispute",
            "client_timezone": "Africa/Douala",
        },
        format="json",
    )

    assert response.status_code == 201, response.data
    assert response.data["meeting_url"] == "https://zoom.us/j/123456789"
    booking = ConsultationBooking.objects.get()
    assert booking.event.kind == CalendarEvent.Kind.CONSULTATION
    assert booking.inquiry is not None  # existing "convert inquiry to client" flow still works
    titles = sorted(booking.tasks.values_list("title", flat=True))
    assert titles == [
        "Follow up after consultation: Sam Client",
        "Prepare for consultation: Sam Client",
        "Run conflict check: Sam Client",
    ]
    assert all(task.assignee_id == result.membership.id for task in booking.tasks.all())

    # The slot is gone and cannot be double-booked.
    assert (
        slot
        not in APIClient()
        .get(
            reverse("scheduling-public-availability", kwargs={"professional_id": professional.id}),
            {"days": 31},
        )
        .data["slots"]
    )
    again = _signed_in(_client_user("other@example.com")).post(
        url, {"start_at": slot, "location_type": "ZOOM", "name": "Other"}, format="json"
    )
    assert again.status_code == 409


@pytest.mark.django_db
def test_missing_video_link_creates_an_urgent_send_link_task() -> None:
    _, _, professional = _lawyer(teams_link="")
    client_api = _signed_in(_client_user())

    response = client_api.post(
        reverse("scheduling-booking-create", kwargs={"professional_id": professional.id}),
        {"start_at": _first_slot(professional.id), "location_type": "TEAMS", "name": "Sam"},
        format="json",
    )

    assert response.status_code == 201
    urgent = Task.objects.get(priority=Task.Priority.URGENT)
    assert urgent.title == "Send Microsoft Teams link to Sam"


@pytest.mark.django_db
def test_phone_bookings_require_a_number_and_unoffered_locations_are_rejected() -> None:
    _, _, professional = _lawyer(offered_locations=["PHONE"])
    client_api = _signed_in(_client_user())
    url = reverse("scheduling-booking-create", kwargs={"professional_id": professional.id})
    slot = _first_slot(professional.id)

    no_phone = client_api.post(
        url, {"start_at": slot, "location_type": "PHONE", "name": "Sam"}, format="json"
    )
    zoom = client_api.post(
        url, {"start_at": slot, "location_type": "ZOOM", "name": "Sam"}, format="json"
    )
    ok = client_api.post(
        url,
        {"start_at": slot, "location_type": "PHONE", "name": "Sam", "phone": "+12025550101"},
        format="json",
    )

    assert no_phone.status_code == 409 and zoom.status_code == 409
    assert ok.status_code == 201
    assert "+12025550101" in ok.data["location_detail"]


@pytest.mark.django_db
def test_booking_requires_opt_in_and_an_account() -> None:
    _, _, professional = _lawyer(accepts_online_booking=False)
    url = reverse("scheduling-booking-create", kwargs={"professional_id": professional.id})

    availability = APIClient().get(
        reverse("scheduling-public-availability", kwargs={"professional_id": professional.id})
    )
    anonymous = APIClient().post(url, {}, format="json")

    assert availability.data == {"accepts_online_booking": False, "slots": []}
    assert anonymous.status_code in (401, 403)


@pytest.mark.django_db
def test_cancellation_frees_the_slot_and_cancels_the_automatic_tasks() -> None:
    _, _, professional = _lawyer()
    client_user = _client_user()
    client_api = _signed_in(client_user)
    slot = _first_slot(professional.id)
    booking_id = client_api.post(
        reverse("scheduling-booking-create", kwargs={"professional_id": professional.id}),
        {"start_at": slot, "location_type": "ZOOM", "name": "Sam"},
        format="json",
    ).data["id"]

    response = client_api.post(
        reverse("scheduling-booking-cancel", kwargs={"booking_id": booking_id}),
        {"reason": "Resolved"},
        format="json",
    )

    assert response.status_code == 200
    booking = ConsultationBooking.objects.get(id=booking_id)
    assert booking.event.status == CalendarEvent.Status.CANCELLED
    assert set(booking.tasks.values_list("status", flat=True)) == {Task.Status.CANCELLED}
    assert slot == _first_slot(professional.id)


@pytest.mark.django_db
def test_ics_invite_is_only_available_to_the_two_parties() -> None:
    lawyer, result, professional = _lawyer()
    client_api = _signed_in(_client_user())
    booking_id = client_api.post(
        reverse("scheduling-booking-create", kwargs={"professional_id": professional.id}),
        {"start_at": _first_slot(professional.id), "location_type": "ZOOM", "name": "Sam"},
        format="json",
    ).data["id"]
    url = reverse("scheduling-booking-ics", kwargs={"booking_id": booking_id})

    as_client = client_api.get(url)
    as_lawyer = _signed_in(lawyer).get(url)
    as_stranger = _signed_in(_client_user("stranger@example.com")).get(url)

    assert as_client.status_code == 200 and as_lawyer.status_code == 200
    assert as_client["Content-Type"].startswith("text/calendar")
    body = as_client.content.decode()
    assert "BEGIN:VCALENDAR" in body and "zoom.us" in body
    assert as_stranger.status_code == 404


# --- tasks & auto-planning --------------------------------------------------------------------


@pytest.mark.django_db
def test_auto_plan_time_blocks_by_due_date_and_flags_tasks_that_cannot_fit() -> None:
    user, result, _ = _lawyer()
    membership = result.membership
    later = create_task(
        membership=membership,
        user=user,
        title="Draft motion",
        estimated_minutes=120,
        due_at=datetime(2026, 12, 10, 17, 0, tzinfo=NY),
    )
    sooner = create_task(
        membership=membership,
        user=user,
        title="Review contract",
        estimated_minutes=60,
        due_at=datetime(2026, 12, 7, 12, 0, tzinfo=NY),
        priority=Task.Priority.HIGH,
    )
    impossible = create_task(
        membership=membership,
        user=user,
        title="Huge brief",
        estimated_minutes=480,
        due_at=datetime(2026, 12, 7, 11, 0, tzinfo=NY),
    )

    result_plan = auto_plan_tasks(membership=membership, user=user, now=EARLY_MONDAY)

    sooner.refresh_from_db()
    later.refresh_from_db()
    assert sooner.scheduled_event.start_at.astimezone(NY) == datetime(2026, 12, 7, 9, 0, tzinfo=NY)
    assert later.scheduled_event.start_at > sooner.scheduled_event.end_at
    assert later.scheduled_event.kind == CalendarEvent.Kind.TASK_BLOCK
    assert [task.id for task in result_plan.at_risk] == [impossible.id]


@pytest.mark.django_db
def test_completing_a_task_early_releases_its_focus_block() -> None:
    user, result, _ = _lawyer()
    task = create_task(membership=result.membership, user=user, title="Call opposing counsel")
    auto_plan_tasks(membership=result.membership, user=user, days=14)
    task.refresh_from_db()
    event = task.scheduled_event
    assert event is not None

    update_task(task=task, membership=result.membership, status=Task.Status.DONE)

    event.refresh_from_db()
    task.refresh_from_db()
    assert event.status == CalendarEvent.Status.CANCELLED
    assert task.completed_at is not None and task.scheduled_event is None


@pytest.mark.django_db
def test_task_api_delegation_and_tenant_isolation() -> None:
    owner, result, _ = _lawyer()
    other_owner, other_result, _ = _lawyer("rival@example.com")
    api_client = _signed_in(owner)
    _activate(api_client, result.organization)
    url = reverse("scheduling-tasks")

    created = api_client.post(
        url,
        {"title": "File response", "priority": "URGENT", "estimated_minutes": 45},
        format="json",
    )
    cross_tenant = api_client.post(
        url, {"title": "Sneaky", "assignee_id": str(other_result.membership.id)}, format="json"
    )

    assert created.status_code == 201 and created.data["priority"] == "URGENT"
    assert cross_tenant.status_code == 400
    listing = api_client.get(url)
    assert [row["title"] for row in listing.data] == ["File response"]
    rival_api = _signed_in(other_owner)
    _activate(rival_api, other_result.organization)
    hidden = rival_api.patch(
        reverse("scheduling-task", kwargs={"task_id": created.data["id"]}),
        {"status": "DONE"},
        format="json",
    )
    assert hidden.status_code == 404


@pytest.mark.django_db
def test_calendar_feed_merges_events_court_dates_and_deadlines() -> None:
    user, result, _ = _lawyer()
    client = create_client(organization=result.organization, created_by=user, display_name="C")
    matter = create_matter(
        organization=result.organization,
        created_by=user,
        client=client,
        lead_lawyer=result.membership,
        title="Acme v. Beta",
    )
    start = datetime(2026, 12, 7, tzinfo=NY)
    CourtEvent.objects.create(
        organization=result.organization,
        matter=matter,
        scheduled_at=start + timedelta(hours=10),
        created_by=user,
    )
    Deadline.objects.create(
        organization=result.organization,
        matter=matter,
        title="Answer due",
        due_at=start + timedelta(days=1, hours=17),
        created_by=user,
    )
    api_client = _signed_in(user)
    _activate(api_client, result.organization)
    api_client.post(
        reverse("scheduling-calendar"),
        {
            "title": "Client lunch",
            "kind": "MEETING",
            "start_at": (start + timedelta(hours=12)).isoformat(),
            "end_at": (start + timedelta(hours=13)).isoformat(),
            "matter_id": str(matter.id),
        },
        format="json",
    )

    feed = api_client.get(
        reverse("scheduling-calendar"),
        {"start": start.isoformat(), "end": (start + timedelta(days=7)).isoformat()},
    )

    assert [(row["type"], row["kind"]) for row in feed.data] == [
        ("court", "COURT"),
        ("event", "MEETING"),
        ("deadline", "DEADLINE"),
    ]
