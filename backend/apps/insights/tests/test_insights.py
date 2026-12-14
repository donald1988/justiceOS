"""Reports and audit insights: who may see which scope, that numbers stay inside their firm,
that currencies are never mixed, and that exports are safe and themselves audited."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.ai.tests.test_ai_security import _activate, _authenticated_client
from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event
from apps.billing.models import Invoice, Payment, SubscriptionPlan
from apps.clients.services import create_client
from apps.insights.metrics import window
from apps.matters.services import create_matter
from apps.organizations.models import Role
from apps.organizations.services import create_firm_member, create_organization
from apps.scheduling.models import Task

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _quiet_email():
    with (
        patch("apps.organizations.services.send_email"),
        patch("apps.accounts.services.send_email"),
    ):
        yield


def _firm(name: str, email: str):
    owner = get_user_model().objects.create_user(
        email, PASSWORD, first_name="Olivia", last_name=name
    )
    result = create_organization(owner=owner, name=name, timezone="UTC")
    attorney, _ = create_firm_member(
        organization=result.organization,
        created_by=owner,
        email=f"lawyer.{email}",
        first_name="Ari",
        last_name="Lawyer",
        role=Role.objects.get(organization=result.organization, key="attorney"),
    )
    return result.organization, result.membership, attorney


def _api(membership):
    api = _authenticated_client(membership.user)
    _activate(api, membership.organization_id)
    return api


def _invoice(org, client, matter, user, *, currency: str, total: int, paid: int = 0, overdue=False):
    today = timezone.localdate()
    invoice = Invoice.objects.create(
        organization=org,
        client=client,
        matter=matter,
        number=f"INV-{currency}-{total}",
        status=Invoice.Status.PARTIALLY_PAID if paid else Invoice.Status.ISSUED,
        currency_code=currency,
        issue_date=today,
        due_date=today - timedelta(days=5) if overdue else today + timedelta(days=30),
        total_minor=total,
        subtotal_minor=total,
        amount_paid_minor=paid,
        created_by=user,
        issued_at=timezone.now(),
    )
    if paid:
        Payment.objects.create(
            organization=org,
            invoice=invoice,
            amount_minor=paid,
            currency_code=currency,
            method=Payment.Method.CASH,
            status=Payment.Status.SUCCEEDED,
            idempotency_key=f"k-{invoice.id}",
            received_at=timezone.now(),
        )
    return invoice


@pytest.fixture
def setup(db):
    SubscriptionPlan.objects.filter(code="FREE").update(seat_limit=None)
    org, owner, attorney = _firm("Atlas", "owner@atlas.test")
    other_org, other_owner, _ = _firm("Other", "owner@other.test")
    client = create_client(organization=org, created_by=owner.user, display_name="Acme")
    matter = create_matter(
        organization=org, created_by=owner.user, client=client, lead_lawyer=attorney, title="Lease"
    )
    _invoice(
        org, client, matter, owner.user, currency="EUR", total=10_000, paid=4_000, overdue=True
    )
    _invoice(org, client, matter, owner.user, currency="XAF", total=500_000)
    Task.objects.create(
        organization=org,
        assignee=attorney,
        created_by=owner.user,
        title="File the brief",
        due_at=timezone.now() - timedelta(days=1),
    )
    other_client = create_client(
        organization=other_org, created_by=other_owner.user, display_name="X"
    )
    create_matter(
        organization=other_org,
        created_by=other_owner.user,
        client=other_client,
        lead_lawyer=other_owner,
        title="Not yours",
    )
    return {
        "org": org,
        "owner": owner,
        "attorney": attorney,
        "other_org": other_org,
        "other_owner": other_owner,
    }


def test_window_falls_back_to_thirty_days_for_unknown_values() -> None:
    assert window("abc").days == 30
    assert window("12").days == 30
    assert window("365").days == 365 and window("365").monthly


def test_firm_report_is_for_administrators_only(setup) -> None:
    assert _api(setup["attorney"]).get(reverse("insights-firm")).status_code == 403
    response = _api(setup["owner"]).get(reverse("insights-firm"), {"days": 90})
    assert response.status_code == 200
    data = response.json()
    assert data["period"]["days"] == 90
    assert data["kpis"]["matters_open"]["value"] == 1  # the other firm's matter is not counted
    assert data["kpis"]["tasks_overdue"]["value"] == 1
    assert data["kpis"]["members"]["value"] == 2


def test_money_is_reported_per_currency_and_never_summed_across(setup) -> None:
    money = {
        row["currency"]: row
        for row in _api(setup["owner"]).get(reverse("insights-firm")).json()["money"]
    }
    assert set(money) == {"EUR", "XAF"}
    assert money["EUR"]["invoiced"]["value"] == 10_000
    assert money["EUR"]["collected"]["value"] == 4_000
    assert money["EUR"]["outstanding"] == 6_000
    assert money["EUR"]["overdue"] == 6_000
    assert money["EUR"]["collection_rate"] == 0.4
    assert money["XAF"]["outstanding"] == 500_000 and money["XAF"]["overdue"] == 0


def test_people_rows_and_audit_findings(setup) -> None:
    data = _api(setup["owner"]).get(reverse("insights-firm")).json()
    lawyer = next(p for p in data["people"] if p["email"] == setup["attorney"].user.email)
    assert lawyer["open_matters"] == 1 and lawyer["overdue_tasks"] == 1
    findings = {item["key"] for item in data["attention"]}
    assert {"members_without_mfa", "overdue_tasks", "overdue_invoices"} <= findings
    inventory = {item["key"]: item for item in data["inventory"]}
    assert inventory["matters"]["total"] == 1 and inventory["clients"]["active"] == 1


def test_firm_activity_feed_stays_inside_the_firm(setup) -> None:
    record_audit_event(
        action="matter.secret", resource_type="matter", organization_id=setup["other_org"].id
    )
    api = _api(setup["owner"])
    page = api.get(
        reverse("insights-firm-activity"), {"organization": str(setup["other_org"].id)}
    ).json()
    assert page["count"] > 0
    assert all(row["action"] != "matter.secret" for row in page["results"])
    only_matters = api.get(reverse("insights-firm-activity"), {"area": "matter"}).json()["results"]
    assert only_matters and all(row["action"].startswith("matter.") for row in only_matters)


def test_firm_feed_shows_members_sign_ins_but_not_outsiders(setup) -> None:
    member, outsider = setup["attorney"].user, setup["other_owner"].user
    record_audit_event(action="auth.login_succeeded", resource_type="user", actor_id=member.id)
    record_audit_event(action="auth.login_succeeded", resource_type="user", actor_id=outsider.id)
    rows = (
        _api(setup["owner"])
        .get(reverse("insights-firm-activity"), {"area": "auth"})
        .json()["results"]
    )
    assert {row["actor_id"] for row in rows} == {str(member.id)}


def test_csv_export_escapes_formulas_and_is_audited(setup) -> None:
    record_audit_event(
        action="matter.note",
        resource_type="matter",
        organization_id=setup["org"].id,
        success=False,
        failure_reason='=HYPERLINK("http://evil")',
    )
    api = _api(setup["owner"])
    response = api.get(reverse("insights-firm-export", args=["activity"]))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    body = b"".join(response.streaming_content).decode("utf-8")
    assert "'=HYPERLINK" in body and ",=HYPERLINK" not in body
    assert AuditEvent.objects.filter(
        action="insights.export_downloaded", actor=setup["owner"].user, metadata__kind="activity"
    ).exists()
    assert api.get(reverse("insights-firm-export", args=["nope"])).status_code == 404
    for kind in ("people", "matters", "inventory"):
        assert api.get(reverse("insights-firm-export", args=[kind])).status_code == 200


def test_my_report_covers_only_my_own_work(setup) -> None:
    api = _api(setup["attorney"])
    data = api.get(reverse("insights-me")).json()
    assert data["kpis"]["matters_open"]["value"] == 1
    assert [m["title"] for m in data["matters"]] == ["Lease"]
    assert data["tasks"][0]["overdue"] is True
    record_audit_event(
        action="matter.viewed",
        resource_type="matter",
        organization_id=setup["org"].id,
        actor_id=setup["owner"].user.id,
    )
    feed = api.get(reverse("insights-me-activity")).json()["results"]
    assert all(row["actor_id"] == str(setup["attorney"].user.id) for row in feed)
    assert api.get(reverse("insights-me-export", args=["matters"])).status_code == 200


def test_platform_report_is_staff_only(setup) -> None:
    assert _api(setup["owner"]).get(reverse("insights-platform")).status_code == 403
    staff = get_user_model().objects.create_superuser("root@justiceos.test", PASSWORD)
    api = _authenticated_client(staff)
    data = api.get(reverse("insights-platform")).json()
    assert data["kpis"]["organizations"]["value"] >= 2
    feed = api.get(
        reverse("insights-platform-activity"), {"organization": str(setup["other_org"].id)}
    ).json()
    assert feed["count"] > 0 and {row["organization"] for row in feed["results"]} == {"Other"}
    users_csv = b"".join(
        api.get(reverse("insights-platform-export", args=["users"])).streaming_content
    )
    assert b"owner@atlas.test" in users_csv
    assert AuditEvent.objects.filter(
        action="insights.export_downloaded", metadata__scope="platform"
    ).exists()
