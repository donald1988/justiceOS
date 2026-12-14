"""Subscription billing: each paid period is a charge, unpaid charges make a firm past due, and
only a platform administrator can record a payment or waive a charge."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import MFAConfiguration
from apps.ai.tests.test_ai_security import _authenticated_client
from apps.audit.models import AuditEvent
from apps.billing.models import OrganizationSubscription, SubscriptionCharge, SubscriptionPlan
from apps.billing.services import subscribe_organization
from apps.billing.subscriptions import add_interval, mark_paid, run_subscription_billing, waive
from apps.organizations.services import create_organization
from apps.staff.services import set_roles

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _quiet_email():
    with (
        patch("apps.organizations.services.send_email"),
        patch("apps.accounts.services.send_email"),
    ):
        yield


def _staff(email, roles):
    user = get_user_model().objects.create_user(email, PASSWORD)
    set_roles(user, roles)
    MFAConfiguration.objects.create(user=user, encrypted_totp_secret="x", is_confirmed=True)
    return user


@pytest.fixture
def firm(db):
    owner = get_user_model().objects.create_user("owner@sub.test", PASSWORD)
    org = create_organization(owner=owner, name="Paying Firm", timezone="UTC").organization
    subscribe_organization(organization=org, plan_code="TEAM", actor=owner)
    return org


def _charge(org):
    return SubscriptionCharge.objects.get(organization=org)


def test_months_roll_over_short_months() -> None:
    plan = SubscriptionPlan(billing_interval="MONTH")
    assert add_interval(datetime(2026, 1, 31, tzinfo=UTC), plan).date().isoformat() == "2026-02-28"
    yearly = SubscriptionPlan(billing_interval="YEAR")
    assert (
        add_interval(datetime(2028, 2, 29, tzinfo=UTC), yearly).date().isoformat() == "2029-02-28"
    )


def test_paid_plan_opens_a_charge_and_free_plans_do_not(firm) -> None:
    charge = _charge(firm)
    assert charge.status == "DUE" and charge.amount_cents == 14900
    assert charge.due_date > timezone.localdate()
    other = create_organization(
        owner=get_user_model().objects.create_user("free@sub.test", PASSWORD),
        name="Free",
        timezone="UTC",
    ).organization
    assert not SubscriptionCharge.objects.filter(organization=other).exists()


def test_unpaid_charge_makes_the_firm_past_due_and_payment_clears_it(firm) -> None:
    charge = _charge(firm)
    charge.due_date = timezone.localdate() - timedelta(days=1)
    charge.save()
    run_subscription_billing()
    subscription = OrganizationSubscription.objects.get(organization=firm)
    assert subscription.status == "PAST_DUE"

    admin = _staff("admin@sub.test", {"superuser"})
    mark_paid(actor=admin, charge_id=charge.id, method="MOBILE_MONEY", reference="MTN-123")
    subscription.refresh_from_db()
    assert subscription.status == "ACTIVE"
    assert AuditEvent.objects.filter(
        action="billing.subscription_payment_recorded", organization_id=firm.id, actor=admin
    ).exists()
    with pytest.raises(ValidationError):
        mark_paid(actor=admin, charge_id=charge.id, method="CASH")  # already settled


def test_renewal_opens_the_next_period(firm) -> None:
    subscription = OrganizationSubscription.objects.get(organization=firm)
    run_subscription_billing(now=subscription.current_period_end + timedelta(hours=1))
    assert SubscriptionCharge.objects.filter(organization=firm).count() == 2


def test_only_platform_admins_settle_charges(firm) -> None:
    charge = _charge(firm)
    auditor = _staff("auditor@sub.test", {"platform_auditor"})
    with pytest.raises(PermissionError):
        mark_paid(actor=auditor, charge_id=charge.id, method="CASH")
    api = _authenticated_client(auditor)
    assert api.get(reverse("insights-platform-subscriptions")).status_code == 200
    url = reverse("staff-charge-paid", args=[charge.id])
    assert api.post(url, {"method": "CASH"}, format="json").status_code == 403

    admin = _staff("admin@sub.test", {"superuser"})
    with pytest.raises(ValidationError):
        waive(actor=admin, charge_id=charge.id, note="  ")
    admin_api = _authenticated_client(admin)
    response = admin_api.post(
        reverse("staff-charge-waive", args=[charge.id]), {"note": "Launch offer"}, format="json"
    )
    assert response.status_code == 200
    charge.refresh_from_db()
    assert charge.status == "WAIVED"


def test_report_lists_who_owes(firm) -> None:
    charge = _charge(firm)
    charge.due_date = timezone.localdate() - timedelta(days=5)
    charge.save()
    run_subscription_billing()
    admin = _authenticated_client(_staff("admin@sub.test", {"superuser"}))
    data = admin.get(reverse("insights-platform-subscriptions")).json()
    row = next(f for f in data["firms"] if f["name"] == "Paying Firm")
    assert (
        row["status"] == "PAST_DUE" and row["overdue_cents"] == 14900 and row["days_overdue"] == 5
    )
    assert row["owners"] == ["owner@sub.test"]
    assert data["kpis"]["past_due_firms"]["value"] >= 1 and data["kpis"]["mrr"]["value"] >= 14900
    plan_url = reverse("staff-firm-plan", args=[firm.id])
    assert admin.post(plan_url, {"plan_code": "SOLO"}, format="json").status_code == 200
