import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.jurisdictions.models import CountryWaitlistEntry
from apps.organizations.models import Organization
from apps.scheduling.models import ConsultationBooking, Task


@pytest.mark.django_db
def test_global_demo_seed_populates_every_new_system_and_is_idempotent() -> None:
    call_command("seed_global_demo")

    countries = set(Organization.objects.values_list("country_id", flat=True))
    assert {"CM", "SN", "FR", "CA", "GB", "KE", "MX", "US"} <= countries
    assert ConsultationBooking.objects.filter(status="CONFIRMED").exists()
    assert ConsultationBooking.objects.filter(status="CANCELLED").count() == 1
    assert Task.objects.filter(source=Task.Source.BOOKING).exists()
    assert Task.objects.filter(scheduled_event__isnull=False).exists()  # auto-planned
    assert CountryWaitlistEntry.objects.filter(country_id="DE").count() == 2

    users = get_user_model().objects.count()
    call_command("seed_global_demo")  # second run is a no-op
    assert get_user_model().objects.count() == users
