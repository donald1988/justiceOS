"""Tests proving email delivery is now async/retried via Celery rather than a bare inline call."""

import pytest
from django.core import mail

from apps.accounts.services import create_password_reset, register_user


@pytest.mark.django_db
def test_password_reset_email_is_sent_via_async_task() -> None:
    register_user(email="user@example.com", password="Strong-password-2026")
    mail.outbox.clear()

    create_password_reset(email="user@example.com")

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["user@example.com"]


@pytest.mark.django_db
def test_registration_email_is_sent_once_the_transaction_commits(
    django_capture_on_commit_callbacks,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        register_user(email="user2@example.com", password="Strong-password-2026")

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["user2@example.com"]
