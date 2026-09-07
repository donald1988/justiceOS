import pytest
from django.test import Client
from django.urls import reverse


@pytest.mark.django_db
def test_liveness_returns_ok(client: Client) -> None:
    response = client.get(reverse("health-live"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_readiness_returns_ok(client: Client) -> None:
    response = client.get(reverse("health-ready"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
