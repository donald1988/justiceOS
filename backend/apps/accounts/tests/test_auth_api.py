import pyotp
import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import UserSession
from apps.accounts.services import begin_totp_enrollment, confirm_totp_enrollment
from apps.audit.models import AuditEvent


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_registration_verification_login_and_logout() -> None:
    client = APIClient()
    registration = client.post(
        reverse("register"),
        {
            "email": "lawyer@example.com",
            "password": "A-strong-password-2026",
            "first_name": "Sarah",
        },
        format="json",
    )

    assert registration.status_code == 201
    verification = client.post(
        reverse("verify-email"), {"token": registration.data["verification_token"]}, format="json"
    )
    assert verification.status_code == 200
    login = client.post(
        reverse("login"),
        {"email": "lawyer@example.com", "password": "A-strong-password-2026"},
        format="json",
    )
    assert login.status_code == 200
    assert UserSession.objects.filter(
        user__email="lawyer@example.com", revoked_at__isnull=True
    ).exists()

    logout = client.post(reverse("logout"))
    assert logout.status_code == 204
    assert not UserSession.objects.filter(
        user__email="lawyer@example.com", revoked_at__isnull=True
    ).exists()


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_revoked_session_loses_authenticated_access() -> None:
    client = APIClient()
    client.post(
        reverse("register"),
        {"email": "lawyer@example.com", "password": "A-strong-password-2026"},
        format="json",
    )
    client.post(
        reverse("login"),
        {"email": "lawyer@example.com", "password": "A-strong-password-2026"},
        format="json",
    )
    UserSession.objects.update(revoked_at="2026-01-01T00:00:00Z")

    response = client.post(reverse("mfa-enroll"))

    assert response.status_code == 403


@pytest.mark.django_db
def test_recovery_code_authenticates_once() -> None:
    user = get_user_model().objects.create_user("mfa@example.com", "A-strong-password-2026")
    client = APIClient()
    code = pyotp.TOTP(begin_totp_enrollment(user=user)).now()
    recovery_code = confirm_totp_enrollment(user=user, code=code)[0]

    first_login = client.post(
        reverse("login"),
        {"email": user.email, "password": "A-strong-password-2026", "recovery_code": recovery_code},
        format="json",
    )
    client.logout()
    second_login = client.post(
        reverse("login"),
        {"email": user.email, "password": "A-strong-password-2026", "recovery_code": recovery_code},
        format="json",
    )

    assert first_login.status_code == 200
    assert second_login.status_code == 401
    assert AuditEvent.objects.filter(action="auth.recovery_code_used", actor=user).exists()
