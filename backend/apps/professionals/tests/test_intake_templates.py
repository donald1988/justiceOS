"""Jurisdiction-aware intake templates."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.ai.triage import _inquiry_document
from apps.jurisdictions.models import Country, Jurisdiction
from apps.organizations.models import Organization
from apps.professionals.intake import resolve_template, validate_answers
from apps.professionals.models import DirectoryInquiry, IntakeTemplate, PracticeArea
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _firm_client,
    _listed_professional,
    _reset_throttles,  # noqa: F401 - autouse fixture
    _user,
)
from apps.professionals.tests.test_professional_profile import _authenticated_client

api = APIClient()


def _questions(country, area="FAMILY_LAW", lang="en"):
    data = api.get(
        reverse("intake-template"), {"country": country, "practice_area": area, "lang": lang}
    ).data
    return {q["id"]: q for q in data["questions"]}


@pytest.mark.django_db
def test_divorce_questions_differ_between_texas_and_cameroon() -> None:
    us = _questions("US")
    cm = _questions("CM")

    assert "county" in us and "time_in_state" in us
    assert "marriage_type" in cm and "marriage_regime" in cm
    assert "county" not in cm and "marriage_type" not in us
    assert {o["value"] for o in cm["marriage_type"]["options"]} >= {"civil", "customary"}


@pytest.mark.django_db
def test_template_labels_are_localized_and_conditions_exposed() -> None:
    cm_fr = _questions("CM", lang="fr")
    assert cm_fr["marriage_type"]["label"] == "Comment vous êtes-vous marié(e) ?"
    assert cm_fr["marriage_regime"]["show_if"] == {"question": "marriage_type", "equals": "civil"}


@pytest.mark.django_db
def test_most_specific_template_wins_and_area_wide_fallback() -> None:
    family = PracticeArea.objects.get(code="FAMILY_LAW")
    employment = PracticeArea.objects.get(code="EMPLOYMENT")
    cm = Country.objects.get(code="CM")
    IntakeTemplate.objects.create(name="CM generic", country=cm, practice_area=None, questions=[])

    assert resolve_template(cm, family).name.endswith("Cameroun")  # country+area
    assert resolve_template(cm, employment).name == "Employment — all countries"  # area only
    assert resolve_template(cm, None).name == "CM generic"  # country only
    assert _questions("GB", area="TAX") == {}  # nothing applies


@pytest.mark.django_db
def test_answer_validation_rules() -> None:
    template = resolve_template(
        Country.objects.get(code="CM"), PracticeArea.objects.get(code="FAMILY_LAW")
    )

    cleaned = validate_answers(
        template,
        {
            "marriage_type": "customary",
            "marriage_regime": "community",  # hidden: only asked for civil marriages
            "children_under_18": True,
            "injected_field": "<script>",
        },
    )
    assert cleaned == {"marriage_type": "customary", "children_under_18": True}

    with pytest.raises(ValidationError):
        validate_answers(template, {"marriage_type": "elopement"})  # not an option
    with pytest.raises(ValidationError):
        validate_answers(template, {"children_under_18": True})  # required question missing
    with pytest.raises(ValidationError):
        validate_answers(template, {"marriage_type": "civil", "children_under_18": "maybe"})


@pytest.mark.django_db
def test_inquiry_stores_jurisdiction_and_answers_and_firm_sees_labels() -> None:
    owner, result, profile = _listed_professional("cm@firm.test", "Douala Avocats")
    Organization.objects.filter(id=result.organization.id).update(country_id="CM")
    client_api = _authenticated_client(_user("pat@example.test"))

    response = client_api.post(
        reverse("professional-directory-inquiry-create", args=[profile.id]),
        {
            "name": "Pat",
            "message": "Separation",
            "practice_area": "FAMILY_LAW",
            "matter_jurisdiction": "CM",
            "answers": {"marriage_type": "civil", "marriage_regime": "separation"},
            "notice_acknowledged": True,
        },
        format="json",
    )
    assert response.status_code == 201, response.data

    inquiry = DirectoryInquiry.objects.get()
    assert inquiry.matter_jurisdiction.code == "CM"
    assert inquiry.intake_answers == {"marriage_type": "civil", "marriage_regime": "separation"}
    assert inquiry.intake_template_version == 1

    rows = (
        _firm_client(owner, result.organization)
        .get(reverse("directory-inquiry-list"), {"lang": "fr"})
        .data
    )
    answers = {row["id"]: row["value"] for row in rows[0]["intake_answers"]}
    assert answers["marriage_regime"] == "Séparation de biens"
    assert rows[0]["matter_jurisdiction_name"] == "Cameroon"

    document = _inquiry_document(inquiry)
    assert "Governing jurisdiction given: Cameroon" in document
    assert "Separate property" in document  # triage reuses the answers instead of re-asking


@pytest.mark.django_db
def test_invalid_answers_are_rejected_by_the_api() -> None:
    _owner, result, profile = _listed_professional("cm@firm.test", "Douala Avocats")
    Organization.objects.filter(id=result.organization.id).update(country_id="CM")
    client_api = _authenticated_client(_user("pat@example.test"))

    response = client_api.post(
        reverse("professional-directory-inquiry-create", args=[profile.id]),
        {
            "name": "Pat",
            "message": "Separation",
            "practice_area": "FAMILY_LAW",
            "answers": {"marriage_type": "elopement"},
            "notice_acknowledged": True,
        },
        format="json",
    )
    assert response.status_code == 400
    assert not DirectoryInquiry.objects.exists()


@pytest.mark.django_db
def test_template_schema_is_validated_on_save() -> None:
    template = IntakeTemplate(
        name="Broken",
        practice_area=PracticeArea.objects.get(code="TAX"),
        questions=[{"id": "q1", "type": "select", "label": {"en": "Pick"}}],  # no options
    )
    with pytest.raises(ValidationError):
        template.full_clean()
    template.questions = [
        {"id": "q1", "type": "text", "label": {"en": "Ok"}, "show_if": {"question": "zz"}}
    ]
    with pytest.raises(ValidationError):
        template.full_clean()


@pytest.mark.django_db
def test_booking_records_the_governing_jurisdiction() -> None:
    from datetime import timedelta

    from django.utils import timezone

    from apps.scheduling.models import ConsultationBooking, SchedulingProfile
    from apps.scheduling.services import book_consultation, get_or_create_scheduling_profile

    _owner, result, profile = _listed_professional("tx@firm.test", "Texas Law")
    scheduling = get_or_create_scheduling_profile(result.membership)
    SchedulingProfile.objects.filter(id=scheduling.id).update(
        accepts_online_booking=True, offered_locations=["PHONE"], minimum_notice_hours=0
    )
    from apps.scheduling.availability import bookable_slots

    scheduling.refresh_from_db()
    start_day = timezone.localdate() + timedelta(days=1)
    slots = []
    for offset in range(14):
        slots = bookable_slots(scheduling, start_day + timedelta(days=offset), 1)
        if slots:
            break
    assert slots, "test setup: no bookable slot found"

    booking = book_consultation(
        professional=profile,
        requested_by=_user("client@example.test"),
        start_at=slots[0],
        location_type="PHONE",
        name="Client",
        phone="+1 555 0100",
        matter_jurisdiction="us-tx",
    )

    assert booking.matter_jurisdiction == Jurisdiction.objects.get(code="US-TX")
    assert booking.inquiry.matter_jurisdiction.code == "US-TX"
    assert ConsultationBooking.objects.count() == 1
