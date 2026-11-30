"""Client invoicing, payments, portal access and the notifications they raise."""

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.billing.invoicing import (
    LineInput,
    create_invoice,
    issue_invoice,
    record_manual_payment,
    void_invoice,
)
from apps.billing.models import Invoice, Payment
from apps.billing.money import line_amounts, minor_exponent
from apps.clients.services import create_client, grant_portal_access
from apps.matters.services import create_ethical_wall, create_matter
from apps.notifications.models import Notification
from apps.organizations.models import Role
from apps.organizations.services import create_firm_member, create_organization
from apps.professionals.tests.test_professional_profile import _authenticated_client

PASSWORD = "Strong-password-2026"  # noqa: S105 - test fixture


@pytest.fixture(autouse=True)
def _reset_throttles():
    cache.clear()
    yield
    cache.clear()


def _user(email):
    return get_user_model().objects.create_user(email, PASSWORD, first_name="Pat", last_name="X")


def _firm(email="owner@firm.test", name="Ada Law", country=None):
    owner = _user(email)
    result = create_organization(owner=owner, name=name, timezone="UTC", country=country)
    client = create_client(organization=result.organization, created_by=owner, display_name="Dana")
    matter = create_matter(
        organization=result.organization,
        created_by=owner,
        client=client,
        lead_lawyer=result.membership,
        title="Lease dispute",
    )
    return owner, result, client, matter


def _api(user, organization=None):
    api = _authenticated_client(user)
    if organization is not None:
        api.put(
            reverse("organization-active"), {"organization_id": str(organization.id)}, format="json"
        )
    return api


LINES = [
    LineInput(description="Consultation", quantity=Decimal("1.5"), unit_price_minor=20000),
    LineInput(
        description="Filing fee", quantity=Decimal("1"), unit_price_minor=5000, tax_rate_bps=1925
    ),
]


# --- money ------------------------------------------------------------------------------------


def test_minor_units_and_rounding() -> None:
    assert minor_exponent("XAF") == 0
    assert minor_exponent("usd") == 2
    assert minor_exponent("KWD") == 3
    assert line_amounts(quantity=Decimal("1.5"), unit_price_minor=20000, tax_rate_bps=0) == (
        30000,
        0,
    )
    # 19.25% of 5000 = 962.5 -> half-up 963
    assert line_amounts(quantity=Decimal("1"), unit_price_minor=5000, tax_rate_bps=1925) == (
        5000,
        963,
    )


# --- lifecycle --------------------------------------------------------------------------------


@pytest.mark.django_db
def test_create_issue_and_pay_in_full() -> None:
    owner, result, client, matter = _firm()
    invoice = create_invoice(
        organization=result.organization,
        client=client,
        matter=matter,
        created_by=owner,
        lines=LINES,
    )
    assert invoice.status == Invoice.Status.DRAFT
    assert invoice.number is None
    assert (invoice.subtotal_minor, invoice.tax_minor, invoice.total_minor) == (35000, 963, 35963)

    issue_invoice(invoice=invoice, issued_by=owner)
    invoice.refresh_from_db()
    year = timezone.localdate().year
    assert invoice.number == f"INV-{year}-0001"

    second = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )
    issue_invoice(invoice=second, issued_by=owner)
    second.refresh_from_db()
    assert second.number == f"INV-{year}-0002"

    record_manual_payment(
        invoice=invoice,
        recorded_by=owner,
        amount_minor=10000,
        method="BANK_TRANSFER",
        idempotency_key="pay-0001-aaaa",
    )
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.PARTIALLY_PAID
    record_manual_payment(
        invoice=invoice,
        recorded_by=owner,
        amount_minor=invoice.balance_minor,
        method="MOBILE_MONEY",
        idempotency_key="pay-0002-bbbb",
    )
    invoice.refresh_from_db()
    assert invoice.status == Invoice.Status.PAID
    assert invoice.balance_minor == 0


@pytest.mark.django_db
def test_payment_rules_and_idempotency() -> None:
    owner, result, client, _matter = _firm()
    invoice = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )

    with pytest.raises(ValidationError):  # drafts can't be paid
        record_manual_payment(
            invoice=invoice,
            recorded_by=owner,
            amount_minor=100,
            method="CASH",
            idempotency_key="k-draft-1",
        )
    issue_invoice(invoice=invoice, issued_by=owner)
    with pytest.raises(ValidationError):  # overpayment
        record_manual_payment(
            invoice=invoice,
            recorded_by=owner,
            amount_minor=invoice.total_minor + 1,
            method="CASH",
            idempotency_key="k-over-1",
        )

    first = record_manual_payment(
        invoice=invoice,
        recorded_by=owner,
        amount_minor=500,
        method="CASH",
        idempotency_key="same-key-1",
    )
    retry = record_manual_payment(
        invoice=invoice,
        recorded_by=owner,
        amount_minor=500,
        method="CASH",
        idempotency_key="same-key-1",
    )
    assert first.id == retry.id
    invoice.refresh_from_db()
    assert invoice.amount_paid_minor == 500
    assert Payment.objects.count() == 1


@pytest.mark.django_db
def test_drafts_only_editable_and_paid_invoices_not_voidable() -> None:
    owner, result, client, _matter = _firm()
    invoice = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )
    issue_invoice(invoice=invoice, issued_by=owner)
    api = _api(owner, result.organization)

    edit = api.patch(
        reverse("invoice-detail", args=[invoice.id]),
        {"notes": "changed"},
        format="json",
    )
    assert edit.status_code == 400

    record_manual_payment(
        invoice=invoice,
        recorded_by=owner,
        amount_minor=100,
        method="CASH",
        idempotency_key="void-test-1",
    )
    with pytest.raises(ValidationError):
        void_invoice(invoice=invoice, voided_by=owner)


@pytest.mark.django_db
def test_zero_decimal_currency_uses_whole_units() -> None:
    owner, result, client, _matter = _firm(country="CM")
    assert result.organization.currency_code == "XAF"
    invoice = create_invoice(
        organization=result.organization,
        client=client,
        created_by=owner,
        lines=[
            LineInput(description="Consultation", quantity=Decimal("1"), unit_price_minor=50000)
        ],
    )
    assert invoice.currency_code == "XAF"
    data = _api(owner, result.organization).get(reverse("invoice-detail", args=[invoice.id])).data
    assert data["currency_exponent"] == 0
    assert data["total_minor"] == 50000


# --- API & access -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_invoice_api_create_issue_record_payment() -> None:
    owner, result, client, matter = _firm()
    api = _api(owner, result.organization)

    created = api.post(
        reverse("invoice-list"),
        {
            "client_id": str(client.id),
            "matter_id": str(matter.id),
            "due_date": str(timezone.localdate() + timedelta(days=30)),
            "lines": [{"description": "Advice", "quantity": "2", "unit_price_minor": 15000}],
        },
        format="json",
    )
    assert created.status_code == 201, created.data
    invoice_id = created.data["id"]
    issued = api.post(reverse("invoice-issue", args=[invoice_id]))
    paid = api.post(
        reverse("invoice-payment", args=[invoice_id]),
        {"amount_minor": 30000, "method": "CHECK", "idempotency_key": str(uuid.uuid4())},
        format="json",
    )

    assert issued.data["status"] == "ISSUED"
    assert paid.data["status"] == "PAID"
    assert [row["id"] for row in api.get(reverse("invoice-list")).data["results"]] == [invoice_id]


@pytest.mark.django_db
def test_other_firm_and_walled_members_cannot_see_invoices() -> None:
    owner, result, client, matter = _firm()
    invoice = create_invoice(
        organization=result.organization,
        client=client,
        matter=matter,
        created_by=owner,
        lines=LINES,
    )
    other_owner, other, _c, _m = _firm("b@firm.test", "Other Firm")
    attorney_role = Role.objects.get(organization=result.organization, key="attorney")
    associate_membership, _token = create_firm_member(
        organization=result.organization,
        created_by=owner,
        email="assoc@firm.test",
        first_name="Ann",
        last_name="Assoc",
        role=attorney_role,
    )
    create_ethical_wall(
        matter=matter, reason="screen", created_by=owner, membership_ids=[associate_membership.id]
    )

    foreign = _api(other_owner, other.organization).get(
        reverse("invoice-detail", args=[invoice.id])
    )
    walled = _api(associate_membership.user, result.organization).get(
        reverse("invoice-detail", args=[invoice.id])
    )

    assert foreign.status_code == 404
    assert walled.status_code == 404


@pytest.mark.django_db
def test_client_cannot_use_firm_billing_api() -> None:
    owner, result, client, _matter = _firm()
    prospect = _user("client@example.test")
    grant_portal_access(client=client, user=prospect, granted_by=owner)

    response = _api(prospect).get(reverse("invoice-list"))

    assert response.status_code == 403


@pytest.mark.django_db
def test_portal_sees_only_issued_invoices_and_can_pay() -> None:
    owner, result, client, _matter = _firm()
    portal_user = _user("client@example.test")
    grant_portal_access(client=client, user=portal_user, granted_by=owner)
    draft = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )
    issued = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )
    issue_invoice(invoice=issued, issued_by=owner)
    api = _api(portal_user)

    listing = api.get(reverse("portal-invoice-list", args=[client.id]))
    assert [row["id"] for row in listing.data] == [str(issued.id)]

    pay_draft = api.post(
        reverse("portal-invoice-pay", args=[client.id, draft.id]),
        {"amount_minor": 100, "method": "CARD", "idempotency_key": str(uuid.uuid4())},
        format="json",
    )
    paid = api.post(
        reverse("portal-invoice-pay", args=[client.id, issued.id]),
        {
            "amount_minor": issued.total_minor,
            "method": "MOBILE_MONEY",
            "idempotency_key": str(uuid.uuid4()),
        },
        format="json",
    )

    assert pay_draft.status_code == 404
    assert paid.status_code == 201
    assert paid.data["invoice"]["status"] == "PAID"


@pytest.mark.django_db
def test_portal_user_of_another_client_gets_nothing() -> None:
    owner, result, client, _matter = _firm()
    other_client = create_client(
        organization=result.organization, created_by=owner, display_name="Eve"
    )
    stranger = _user("eve@example.test")
    grant_portal_access(client=other_client, user=stranger, granted_by=owner)
    invoice = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )
    issue_invoice(invoice=invoice, issued_by=owner)

    response = _api(stranger).get(reverse("portal-invoice-list", args=[client.id]))

    assert response.status_code == 200
    assert response.data == []


# --- notifications ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_issue_and_payment_raise_notifications_for_the_right_people(
    django_capture_on_commit_callbacks,
) -> None:
    owner, result, client, _matter = _firm()
    portal_user = _user("client@example.test")
    grant_portal_access(client=client, user=portal_user, granted_by=owner)
    invoice = create_invoice(
        organization=result.organization, client=client, created_by=owner, lines=LINES
    )

    with django_capture_on_commit_callbacks(execute=True):
        issue_invoice(invoice=invoice, issued_by=owner)
        record_manual_payment(
            invoice=invoice,
            recorded_by=owner,
            amount_minor=100,
            method="CASH",
            idempotency_key="notif-pay-1",
        )

    issued_notice = Notification.objects.get(kind="INVOICE_ISSUED")
    assert issued_notice.recipient == portal_user
    assert issued_notice.params["number"] == invoice.__class__.objects.get(id=invoice.id).number
    payment_notice = Notification.objects.get(kind="PAYMENT_RECEIVED")
    assert payment_notice.recipient == owner
    assert payment_notice.link == "/billing"
