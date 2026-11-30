"""Client invoicing: drafts, numbering, issuing, voiding and payments.

Rules enforced here (not in views), so every caller gets them:
- Every object stays inside one organization; the client and matter must belong to it, and the
  matter (when given) must be the client's.
- Only DRAFT invoices can be edited; ISSUED invoices are frozen and visible in the client portal.
- Numbers are sequential per organization and year (INV-2026-0001), assigned under a row lock.
- Payments never exceed the balance, never use another currency, and are idempotent per
  organization (`idempotency_key`), so a retried request can't record a payment twice.
- Members walled off from a matter never see that matter's invoices.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.clients.models import Client, ClientPortalAccess
from apps.common.services import dispatch_email
from apps.matters.models import EthicalWallMembership, Matter
from apps.organizations.policies import has_permission

from .models import Invoice, InvoiceLineItem, InvoiceSequence, Payment
from .money import line_amounts, minor_exponent
from .providers import get_payment_provider

MAX_LINES = 100
VIEW_PERMISSION = "billing.invoice_view"
MANAGE_PERMISSION = "billing.invoice_manage"


@dataclass(frozen=True)
class LineInput:
    description: str
    quantity: Decimal
    unit_price_minor: int
    tax_rate_bps: int = 0
    kind: str = InvoiceLineItem.Kind.FEE


# --- access -----------------------------------------------------------------------------------


def can_view_invoices(membership) -> bool:
    return has_permission(membership=membership, permission_code=VIEW_PERMISSION) or (
        has_permission(membership=membership, permission_code=MANAGE_PERMISSION)
    )


def can_manage_invoices(membership) -> bool:
    return has_permission(membership=membership, permission_code=MANAGE_PERMISSION)


def invoices_visible_to(membership) -> QuerySet[Invoice]:
    walled_matters = EthicalWallMembership.objects.filter(
        membership=membership, ethical_wall__is_active=True
    ).values("ethical_wall__matter_id")
    return (
        Invoice.objects.filter(organization_id=membership.organization_id)
        .exclude(matter_id__in=walled_matters)
        .select_related("client", "matter")
        .prefetch_related("lines", "payments")
    )


def portal_invoices_for(*, user, client_id) -> QuerySet[Invoice]:
    """Issued (non-draft, non-void) invoices of a client the user has active portal access to."""
    has_access = ClientPortalAccess.objects.filter(
        user=user, client_id=client_id, is_active=True
    ).exists()
    if not has_access:
        return Invoice.objects.none()
    return (
        Invoice.objects.filter(client_id=client_id)
        .exclude(status__in=[Invoice.Status.DRAFT, Invoice.Status.VOID])
        .select_related("organization", "matter")
        .prefetch_related("lines", "payments")
    )


# --- drafts -----------------------------------------------------------------------------------


def _validate_scope(*, organization, client: Client, matter: Matter | None) -> None:
    if client.organization_id != organization.id:
        raise ValidationError("Client not found.")
    if matter is not None:
        if matter.organization_id != organization.id:
            raise ValidationError("Matter not found.")
        if matter.client_id != client.id:
            raise ValidationError("The matter belongs to a different client.")


def _replace_lines(invoice: Invoice, lines: list[LineInput]) -> None:
    if not lines:
        raise ValidationError("Add at least one line item.")
    if len(lines) > MAX_LINES:
        raise ValidationError(f"An invoice can have at most {MAX_LINES} lines.")
    invoice.lines.all().delete()
    subtotal = tax_total = 0
    for position, line in enumerate(lines):
        if line.quantity <= 0:
            raise ValidationError("Quantities must be greater than zero.")
        if line.unit_price_minor < 0:
            raise ValidationError("Prices cannot be negative.")
        if not 0 <= line.tax_rate_bps <= 10_000:
            raise ValidationError("Tax rates must be between 0% and 100%.")
        net, tax = line_amounts(
            quantity=line.quantity,
            unit_price_minor=line.unit_price_minor,
            tax_rate_bps=line.tax_rate_bps,
        )
        InvoiceLineItem.objects.create(
            invoice=invoice,
            position=position,
            kind=line.kind,
            description=line.description.strip()[:500],
            quantity=line.quantity,
            unit_price_minor=line.unit_price_minor,
            tax_rate_bps=line.tax_rate_bps,
            amount_minor=net,
            tax_minor=tax,
        )
        subtotal += net
        tax_total += tax
    invoice.subtotal_minor = subtotal
    invoice.tax_minor = tax_total
    invoice.total_minor = subtotal + tax_total


@transaction.atomic
def create_invoice(
    *,
    organization,
    client: Client,
    created_by,
    lines: list[LineInput],
    matter: Matter | None = None,
    currency_code: str = "",
    due_date: date | None = None,
    notes: str = "",
) -> Invoice:
    _validate_scope(organization=organization, client=client, matter=matter)
    invoice = Invoice.objects.create(
        organization=organization,
        client=client,
        matter=matter,
        currency_code=(currency_code or organization.currency_code or "USD").upper(),
        due_date=due_date,
        notes=notes,
        created_by=created_by,
    )
    _replace_lines(invoice, lines)
    invoice.save(update_fields=["subtotal_minor", "tax_minor", "total_minor"])
    record_audit_event(
        action="billing.invoice_created",
        resource_type="invoice",
        resource_id=invoice.id,
        organization_id=organization.id,
        actor_id=created_by.id,
        metadata={"total_minor": invoice.total_minor, "currency": invoice.currency_code},
    )
    return invoice


def _locked(invoice: Invoice) -> Invoice:
    return Invoice.objects.select_for_update().get(pk=invoice.pk)


@transaction.atomic
def update_draft(
    *,
    invoice: Invoice,
    updated_by,
    lines: list[LineInput] | None = None,
    due_date: date | None = None,
    notes: str | None = None,
) -> Invoice:
    invoice = _locked(invoice)
    if invoice.status != Invoice.Status.DRAFT:
        raise ValidationError("Only draft invoices can be edited.")
    if lines is not None:
        _replace_lines(invoice, lines)
    if due_date is not None:
        invoice.due_date = due_date
    if notes is not None:
        invoice.notes = notes
    invoice.save()
    record_audit_event(
        action="billing.invoice_updated",
        resource_type="invoice",
        resource_id=invoice.id,
        organization_id=invoice.organization_id,
        actor_id=updated_by.id,
    )
    return invoice


# --- lifecycle --------------------------------------------------------------------------------


def _next_number(organization_id, year: int) -> str:
    sequence, _ = InvoiceSequence.objects.select_for_update().get_or_create(
        organization_id=organization_id, year=year
    )
    sequence.last_number += 1
    sequence.save(update_fields=["last_number"])
    return f"INV-{year}-{sequence.last_number:04d}"


def _portal_recipients(client_id) -> list[str]:
    return list(
        ClientPortalAccess.objects.filter(client_id=client_id, is_active=True)
        .values_list("user__email", flat=True)
        .distinct()
    )


def format_amount(amount_minor: int, currency_code: str) -> str:
    exponent = minor_exponent(currency_code)
    value = Decimal(amount_minor) / (Decimal(10) ** exponent)
    return f"{value:,.{exponent}f} {currency_code}"


@transaction.atomic
def issue_invoice(*, invoice: Invoice, issued_by) -> Invoice:
    invoice = _locked(invoice)
    if invoice.status != Invoice.Status.DRAFT:
        raise ValidationError("This invoice has already been issued.")
    if invoice.total_minor <= 0:
        raise ValidationError("An invoice must have a total greater than zero.")
    today = timezone.localdate()
    if invoice.due_date and invoice.due_date < today:
        raise ValidationError("The due date is in the past.")
    invoice.number = _next_number(invoice.organization_id, today.year)
    invoice.status = Invoice.Status.ISSUED
    invoice.issue_date = today
    invoice.issued_at = timezone.now()
    invoice.save(update_fields=["number", "status", "issue_date", "issued_at", "updated_at"])
    record_audit_event(
        action="billing.invoice_issued",
        resource_type="invoice",
        resource_id=invoice.id,
        organization_id=invoice.organization_id,
        actor_id=issued_by.id,
        metadata={"number": invoice.number, "total_minor": invoice.total_minor},
    )
    from apps.notifications.services import notify_client_portal_users

    amount = format_amount(invoice.total_minor, invoice.currency_code)
    firm = invoice.organization.name
    notify_client_portal_users(
        client_id=invoice.client_id,
        kind="INVOICE_ISSUED",
        params={
            "number": invoice.number,
            "firm": firm,
            "amount": amount,
            "due": invoice.due_date.isoformat() if invoice.due_date else "",
        },
        title=f"New invoice {invoice.number} from {firm}",
        body=f"Amount due: {amount}"
        + (f", due {invoice.due_date:%d %b %Y}" if invoice.due_date else ""),
        link=f"/portal/clients/{invoice.client_id}",
        resource_type="invoice",
        resource_id=invoice.id,
    )
    for recipient in _portal_recipients(invoice.client_id):
        dispatch_email(
            recipient=recipient,
            subject=f"Invoice {invoice.number} from {firm}",
            body=(
                f"{firm} has issued invoice {invoice.number} for {amount}. "
                "Sign in to the JusticeOS client portal to view and pay it."
            ),
        )
    return invoice


@transaction.atomic
def void_invoice(*, invoice: Invoice, voided_by, reason: str = "") -> Invoice:
    invoice = _locked(invoice)
    if invoice.status == Invoice.Status.VOID:
        raise ValidationError("This invoice is already void.")
    if invoice.payments.filter(status=Payment.Status.SUCCEEDED).exists():
        raise ValidationError("An invoice with payments cannot be voided; issue a credit instead.")
    invoice.status = Invoice.Status.VOID
    invoice.voided_at = timezone.now()
    invoice.void_reason = reason[:255]
    invoice.save(update_fields=["status", "voided_at", "void_reason", "updated_at"])
    record_audit_event(
        action="billing.invoice_voided",
        resource_type="invoice",
        resource_id=invoice.id,
        organization_id=invoice.organization_id,
        actor_id=voided_by.id,
        metadata={"reason": reason[:255]} if reason else {},
    )
    return invoice


# --- payments ---------------------------------------------------------------------------------


def _apply_payment(invoice: Invoice, payment: Payment) -> None:
    invoice.amount_paid_minor += payment.amount_minor
    invoice.status = (
        Invoice.Status.PAID
        if invoice.amount_paid_minor >= invoice.total_minor
        else Invoice.Status.PARTIALLY_PAID
    )
    invoice.save(update_fields=["amount_paid_minor", "status", "updated_at"])


def _validate_payment(invoice: Invoice, amount_minor: int, currency_code: str) -> None:
    if invoice.status not in (Invoice.Status.ISSUED, Invoice.Status.PARTIALLY_PAID):
        raise ValidationError("Only an issued, unpaid invoice can receive payments.")
    if currency_code.upper() != invoice.currency_code:
        raise ValidationError("The payment currency must match the invoice currency.")
    if amount_minor <= 0:
        raise ValidationError("The payment amount must be greater than zero.")
    if amount_minor > invoice.balance_minor:
        raise ValidationError("The payment is larger than the balance due.")


def _existing(invoice: Invoice, idempotency_key: str) -> Payment | None:
    return Payment.objects.filter(
        organization_id=invoice.organization_id, idempotency_key=idempotency_key
    ).first()


@transaction.atomic
def record_manual_payment(
    *,
    invoice: Invoice,
    recorded_by,
    amount_minor: int,
    method: str,
    idempotency_key: str,
    reference: str = "",
    received_at=None,
) -> Payment:
    """A payment the firm received outside JusticeOS (bank transfer, cash, mobile money...)."""
    invoice = _locked(invoice)
    if existing := _existing(invoice, idempotency_key):
        if existing.invoice_id != invoice.id:
            raise ValidationError("This idempotency key was already used for another invoice.")
        return existing
    _validate_payment(invoice, amount_minor, invoice.currency_code)
    try:
        with transaction.atomic():
            payment = Payment.objects.create(
                organization_id=invoice.organization_id,
                invoice=invoice,
                amount_minor=amount_minor,
                currency_code=invoice.currency_code,
                method=method,
                status=Payment.Status.SUCCEEDED,
                provider="manual",
                idempotency_key=idempotency_key,
                reference=reference[:128],
                recorded_by=recorded_by,
                received_at=received_at or timezone.now(),
            )
    except IntegrityError:
        return _existing(invoice, idempotency_key)  # concurrent retry won the race
    _apply_payment(invoice, payment)
    record_audit_event(
        action="billing.payment_recorded",
        resource_type="payment",
        resource_id=payment.id,
        organization_id=invoice.organization_id,
        actor_id=recorded_by.id,
        metadata={"invoice": invoice.number, "amount_minor": amount_minor, "method": method},
    )
    _notify_paid(invoice, payment)
    return payment


@transaction.atomic
def pay_invoice_online(
    *, invoice: Invoice, payer, amount_minor: int, method: str, idempotency_key: str
) -> Payment:
    """Client-initiated payment through the configured provider. The caller must already have
    checked portal access (see `portal_invoices_for`)."""
    invoice = _locked(invoice)
    if existing := _existing(invoice, idempotency_key):
        if existing.invoice_id != invoice.id:
            raise ValidationError("This idempotency key was already used for another invoice.")
        return existing
    _validate_payment(invoice, amount_minor, invoice.currency_code)
    provider = get_payment_provider()
    result = provider.collect_invoice_payment(
        invoice_id=invoice.id,
        amount_minor=amount_minor,
        currency_code=invoice.currency_code,
        method=method,
    )
    succeeded = result.status == Payment.Status.SUCCEEDED
    payment = Payment.objects.create(
        organization_id=invoice.organization_id,
        invoice=invoice,
        amount_minor=amount_minor,
        currency_code=invoice.currency_code,
        method=method,
        status=Payment.Status.SUCCEEDED if succeeded else Payment.Status.PENDING,
        provider=type(provider).__name__,
        external_id=result.external_id,
        idempotency_key=idempotency_key,
        paid_by=payer,
        received_at=timezone.now() if succeeded else None,
    )
    if succeeded:
        _apply_payment(invoice, payment)
        _notify_paid(invoice, payment)
    record_audit_event(
        action="billing.online_payment",
        resource_type="payment",
        resource_id=payment.id,
        organization_id=invoice.organization_id,
        actor_id=payer.id,
        metadata={
            "invoice": invoice.number,
            "amount_minor": amount_minor,
            "status": payment.status,
        },
    )
    return payment


def _notify_paid(invoice: Invoice, payment: Payment) -> None:
    from apps.notifications.services import notify_organization

    notify_organization(
        organization_id=invoice.organization_id,
        permission_code=VIEW_PERMISSION,
        kind="PAYMENT_RECEIVED",
        params={
            "number": invoice.number,
            "amount": format_amount(payment.amount_minor, payment.currency_code),
            "client": invoice.client.display_name,
            "paid_in_full": invoice.status == Invoice.Status.PAID,
        },
        title=f"Payment received for {invoice.number}",
        body=(
            f"{format_amount(payment.amount_minor, payment.currency_code)} from "
            f"{invoice.client.display_name}"
            + (" — invoice paid in full." if invoice.status == Invoice.Status.PAID else ".")
        ),
        link="/billing",
        resource_type="invoice",
        resource_id=invoice.id,
        exclude_matter_id=invoice.matter_id,
    )
