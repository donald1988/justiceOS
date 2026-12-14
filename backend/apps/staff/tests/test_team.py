"""Only a platform administrator can grant platform access, never to themselves, and the platform
always keeps one administrator. Each role opens exactly its own pages."""

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse

from apps.accounts.models import MFAConfiguration, UserSession
from apps.ai.tests.test_ai_security import _authenticated_client
from apps.audit.models import AuditEvent
from apps.staff.roles import roles_of
from apps.staff.services import set_roles

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _quiet_email():
    with patch("apps.staff.services.send_email") as sent:
        yield sent


def _person(email: str, roles: set[str] | None = None, *, mfa: bool = True):
    user = get_user_model().objects.create_user(email, PASSWORD)
    if roles:
        set_roles(user, roles)
    if mfa:
        MFAConfiguration.objects.create(user=user, encrypted_totp_secret="x", is_confirmed=True)
    return user


@pytest.fixture
def admin(db):
    return _person("admin@platform.test", {"superuser"})


def test_only_platform_admins_reach_the_team(admin) -> None:
    for roles in ({"verification_reviewer"}, {"platform_auditor"}, None):
        outsider = _person(f"user-{len(roles or [])}-{id(roles)}@platform.test", roles)
        api = _authenticated_client(outsider)
        assert api.get(reverse("staff-team")).status_code == 403
        body = {"email": "x@platform.test", "roles": ["superuser"]}
        assert api.post(reverse("staff-team"), body, format="json").status_code == 403
    assert _authenticated_client(admin).get(reverse("staff-team")).status_code == 200


@override_settings(PLATFORM_ADMIN_REQUIRE_MFA=True)
def test_admin_needs_two_factor_to_grant_access(db) -> None:
    admin = _person("nomfa@platform.test", {"superuser"}, mfa=False)
    body = {"email": "new@platform.test", "roles": ["platform_auditor"]}
    response = _authenticated_client(admin).post(reverse("staff-team"), body, format="json")
    assert response.status_code == 403
    assert not get_user_model().objects.filter(email="new@platform.test").exists()


def test_admin_adds_a_new_person_with_a_role(admin, _quiet_email) -> None:
    api = _authenticated_client(admin)
    body = {"email": "New@Platform.test", "first_name": "Nia", "roles": ["platform_auditor"]}
    response = api.post(reverse("staff-team"), body, format="json")
    assert response.status_code == 200, response.json()
    new = get_user_model().objects.get(email="new@platform.test")
    assert new.is_staff and not new.is_superuser
    assert roles_of(new) == ["platform_auditor"]
    assert AuditEvent.objects.filter(action="platform.staff_added", resource_id=new.id).exists()
    bad = {"email": "y@platform.test", "roles": ["god_mode"]}
    assert api.post(reverse("staff-team"), bad, format="json").status_code == 400


def test_no_one_changes_their_own_roles_and_one_admin_always_remains(admin) -> None:
    api = _authenticated_client(admin)
    own = reverse("staff-team-member", args=[admin.id])
    assert api.patch(own, {"roles": ["platform_auditor"]}, format="json").status_code == 400
    assert api.delete(own).status_code == 400
    admin.refresh_from_db()
    assert admin.is_superuser

    second = _person("second@platform.test", {"superuser"})
    url = reverse("staff-team-member", args=[second.id])
    assert api.patch(url, {"roles": ["verification_reviewer"]}, format="json").status_code == 200
    second.refresh_from_db()
    assert not second.is_superuser and roles_of(second) == ["verification_reviewer"]


def test_removing_someone_takes_every_role_and_signs_them_out(admin) -> None:
    reviewer = _person("rev@platform.test", {"verification_reviewer"})
    UserSession.objects.create(user=reviewer, session_key="abc")
    response = _authenticated_client(admin).delete(reverse("staff-team-member", args=[reviewer.id]))
    assert response.status_code == 200
    reviewer.refresh_from_db()
    assert not reviewer.is_staff and roles_of(reviewer) == []
    assert not UserSession.objects.filter(user=reviewer, revoked_at__isnull=True).exists()
    assert AuditEvent.objects.filter(
        action="platform.staff_removed", resource_id=reviewer.id
    ).exists()


def test_each_role_opens_only_its_own_pages(admin) -> None:
    reviewer = _authenticated_client(_person("r@platform.test", {"verification_reviewer"}))
    auditor = _authenticated_client(_person("a@platform.test", {"platform_auditor"}))
    queue = reverse("verification-staff-queue")
    assert reviewer.get(queue).status_code == 200
    assert reviewer.get(reverse("insights-platform")).status_code == 403
    assert auditor.get(reverse("insights-platform")).status_code == 200
    assert auditor.get(queue).status_code == 403
    admin_api = _authenticated_client(admin)
    assert admin_api.get(queue).status_code == 200
    assert admin_api.get(reverse("insights-platform")).status_code == 200
    me = admin_api.get(reverse("session")).json()["user"]
    assert "superuser" in me["platform_roles"]
