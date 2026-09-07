import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_email_is_the_user_login_identifier() -> None:
    user = get_user_model().objects.create_user(
        email="LAWYER@EXAMPLE.COM",
        password="A-strong-password-2026",
    )

    assert user.email == "lawyer@example.com"
    assert user.check_password("A-strong-password-2026")
