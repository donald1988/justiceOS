"""Discovery phase G8: localized transactional emails, intake-template review, configurable
matching weights and validated country hierarchy settings."""

import re
import string
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import RequestFactory, override_settings

from apps.accounts.services import create_password_reset, register_user
from apps.common.emails import EMAILS, LANGUAGES, format_when, render_email, send_email
from apps.jurisdictions.models import City, Country
from apps.professionals.intake import resolve_template
from apps.professionals.models import IntakeTemplate, MatchingWeights, MatchRequest, PracticeArea
from apps.professionals.tests.test_directory_trust_and_inquiries import (
    _reset_throttles,  # noqa: F401 - autouse fixture
    _user,
)
from apps.professionals.tests.test_matching import _lawyer, _match, _ranked

STRONG = "Strong-password-2026"

# --- localized emails ---------------------------------------------------------------------------


def _fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


@pytest.mark.parametrize("key", sorted(EMAILS))
def test_every_email_exists_in_every_language_with_the_same_placeholders(key: str) -> None:
    english = EMAILS[key]["en"]
    for language in LANGUAGES:
        subject, body = EMAILS[key][language]
        assert _fields(subject) == _fields(english[0]), (key, language)
        assert _fields(body) == _fields(english[1]), (key, language)


def test_render_falls_back_to_english_and_fills_values() -> None:
    subject, body = render_email("task.assigned", "de", title="Draft", assigner="a@b.test")
    assert subject == "New task assigned: Draft"
    assert "a@b.test" in body


def test_dates_use_the_readers_language() -> None:
    moment = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    paris = format_when(moment, "Europe/Paris", "fr")
    assert paris == "lundi 7 décembre 2026, 10:00 (Europe/Paris)"
    assert format_when(moment, "Europe/Madrid", "es").startswith("lunes 7 diciembre 2026")
    assert format_when(moment, "Nowhere/Bad", "en").endswith("(UTC)")


@pytest.mark.django_db
def test_emails_follow_the_recipients_profile_language(django_capture_on_commit_callbacks) -> None:
    with (
        patch("apps.common.emails.dispatch_email") as sent,
        django_capture_on_commit_callbacks(execute=True),
    ):
        user, _token = register_user(email="marie@example.test", password=STRONG, language="fr")
        create_password_reset(email=user.email)
    subjects = {call.kwargs["subject"] for call in sent.call_args_list}
    assert subjects == {
        "Vérifiez votre adresse e-mail JusticeOS",
        "Réinitialisez votre mot de passe JusticeOS",
    }


@pytest.mark.django_db
def test_recipient_known_only_by_address_gets_their_accounts_language() -> None:
    register_user(email="pablo@example.test", password=STRONG, language="es")
    with patch("apps.common.emails.dispatch_email") as sent:
        send_email(key="inquiry.declined", recipient="PABLO@example.test", firm="Bufete")
        send_email(key="inquiry.declined", recipient="nobody@example.test", firm="Firm")
    assert sent.call_args_list[0].kwargs["subject"] == "Su solicitud de consulta a Bufete"
    assert sent.call_args_list[1].kwargs["subject"] == "Your consultation request to Firm"


# --- intake template review ---------------------------------------------------------------------


def _template(**extra) -> IntakeTemplate:
    return IntakeTemplate.objects.create(
        name="Test",
        country=Country.objects.get(code="FR"),
        practice_area=PracticeArea.objects.get(code="FAMILY_LAW"),
        version=99,
        questions=[{"id": "q1", "type": "text", "label": {"en": "Q1"}}],
        **extra,
    )


@pytest.mark.django_db
def test_editing_questions_withdraws_the_review_but_other_edits_keep_it() -> None:
    reviewer = _user("reviewer@example.test", is_staff=True)
    template = _template(reviewed=True, reviewed_by=reviewer)
    template.is_active = True
    template.name = "Renamed"
    template.save()
    template.refresh_from_db()
    assert template.reviewed and template.reviewed_by == reviewer

    template.questions = [{"id": "q2", "type": "text", "label": {"en": "Q2"}}]
    template.save()
    template.refresh_from_db()
    assert not template.reviewed and template.reviewed_by is None


@pytest.mark.django_db
def test_production_only_serves_reviewed_templates() -> None:
    template = _template()
    france = Country.objects.get(code="FR")
    area = PracticeArea.objects.get(code="FAMILY_LAW")
    assert resolve_template(france, area) == template
    with override_settings(INTAKE_REQUIRE_REVIEWED_TEMPLATES=True):
        assert resolve_template(france, area) != template
        template.reviewed = True
        template.save()
        assert resolve_template(france, area) == template


@pytest.mark.django_db
def test_admin_review_action_records_who_and_when() -> None:
    reviewer = _user("lawyer-reviewer@example.test", is_staff=True, is_superuser=True)
    template = _template()
    model_admin = admin.site._registry[IntakeTemplate]
    request = RequestFactory().post("/")
    request.user = reviewer
    with patch.object(model_admin, "message_user"):
        model_admin.mark_reviewed(request, IntakeTemplate.objects.filter(id=template.id))
    template.refresh_from_db()
    assert template.reviewed and template.reviewed_by == reviewer and template.reviewed_at
    assert "reviewed" in model_admin.readonly_fields  # only the action can grant it


# --- matching weights ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_country_weights_change_ranking_and_are_recorded() -> None:
    _lawyer("a@f.test", "Austin Veteran", licensed_in="US-TX", city="Austin", years=20)
    _lawyer("b@f.test", "Dallas Spanish", licensed_in="US-TX", city="Dallas", languages=("es",))
    dallas = City.objects.get(country_id="US", name="Dallas")

    assert _ranked(_match(language="es", city_id=str(dallas.id))) == [
        "Dallas Spanish",
        "Austin Veteran",
    ]

    MatchingWeights.objects.create(country_id="US", speaks_language=0, same_city=0)
    MatchingWeights.objects.create(country=None, experience_per_decade=10)  # not used for US
    response = _match(language="es", city_id=str(dallas.id))
    assert _ranked(response) == ["Austin Veteran", "Dallas Spanish"]
    assert MatchRequest.objects.order_by("-created_at").first().weights["speaks_language"] == 0


@pytest.mark.django_db
def test_matching_weights_validation() -> None:
    MatchingWeights.objects.create(country=None)
    with pytest.raises(ValidationError) as error:
        MatchingWeights(country=None, speaks_language=-1, ai_shortlist=40).full_clean()
    assert {"country", "speaks_language", "ai_shortlist"} <= set(error.value.message_dict)


# --- country hierarchy configuration ------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changes", "field", "message"),
    [
        ({"division_levels": ["STATE", "SHIRE"]}, "division_levels", "Unknown level"),
        ({"division_levels": ["STATE", "STATE"]}, "division_levels", "only once"),
        ({"search_levels": ["COUNTY"]}, "search_levels", "also be in division levels"),
        (
            {"division_levels": ["STATE", "COUNTY"], "search_levels": ["COUNTY", "STATE"]},
            "search_levels",
            "same order",
        ),
        ({"supranational_bodies": ["NAFTA"]}, "supranational_bodies", "SUPRANATIONAL"),
    ],
)
def test_country_hierarchy_settings_are_validated(changes, field, message) -> None:
    country = Country.objects.get(code="US")
    for name, value in changes.items():
        setattr(country, name, value)
    with pytest.raises(ValidationError) as error:
        country.clean()
    assert re.search(message, str(error.value.message_dict[field]))


@pytest.mark.django_db
def test_seeded_countries_have_valid_hierarchy_settings() -> None:
    for country in Country.objects.all():
        country.clean()


# --- admin pages render -------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        "/admin/jurisdictions/country/US/change/",
        "/admin/jurisdictions/country/",
        "/admin/jurisdictions/administrativedivision/",
        "/admin/jurisdictions/city/",
        "/admin/professionals/intaketemplate/",
        "/admin/professionals/matchingweights/add/",
        "/admin/ai/legalsource/",
        "/admin/ai/legalsource/add/",
    ],
)
def test_admin_pages_render_for_staff(client, path) -> None:
    from django.contrib.auth import get_user_model

    staff = get_user_model().objects.create_superuser("admin@example.test", STRONG)
    client.force_login(staff)
    from apps.accounts.models import UserSession

    # Without a session row the revocation middleware treats the login as revoked.
    UserSession.objects.create(user=staff, session_key=client.session.session_key)
    response = client.get(path)
    assert response.status_code == 200, path
    if "country/US/change" in path:
        assert b"Geography loaded" in response.content
