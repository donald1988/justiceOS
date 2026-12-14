"""Invoiced, collected, outstanding and overdue amounts, kept apart per currency: a firm that
bills in EUR and XAF must never see the two added together."""

from __future__ import annotations

from django.db.models import F, QuerySet, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.billing.models import Invoice, Payment

from .metrics import Window, in_previous, in_window, merge_series, rate, series

OPEN_STATUSES = (Invoice.Status.ISSUED, Invoice.Status.PARTIALLY_PAID)
BILLED_STATUSES = (Invoice.Status.ISSUED, Invoice.Status.PARTIALLY_PAID, Invoice.Status.PAID)


def _sum(queryset: QuerySet, column) -> int:
    return int(queryset.aggregate(total=Sum(column))["total"] or 0)


def settled_payments(payments: QuerySet) -> QuerySet:
    return payments.filter(status=Payment.Status.SUCCEEDED).annotate(
        paid_on=Coalesce("received_at", "created_at")
    )


def summary(invoices: QuerySet, payments: QuerySet, win: Window) -> list[dict]:
    today = timezone.localdate()
    billed = invoices.filter(status__in=BILLED_STATUSES)
    paid = settled_payments(payments)
    unpaid = invoices.filter(status__in=OPEN_STATUSES)
    balance = F("total_minor") - F("amount_paid_minor")
    currencies = set(invoices.values_list("currency_code", flat=True).distinct())
    rows = []
    for currency in currencies:
        cur_billed = billed.filter(currency_code=currency)
        cur_paid = paid.filter(currency_code=currency)
        cur_unpaid = unpaid.filter(currency_code=currency)
        invoiced = _sum(in_window(cur_billed, "issued_at", win), "total_minor")
        collected = _sum(in_window(cur_paid, "paid_on", win), "amount_minor")
        rows.append(
            {
                "currency": currency,
                "invoiced": {
                    "value": invoiced,
                    "previous": _sum(in_previous(cur_billed, "issued_at", win), "total_minor"),
                },
                "collected": {
                    "value": collected,
                    "previous": _sum(in_previous(cur_paid, "paid_on", win), "amount_minor"),
                },
                "outstanding": _sum(cur_unpaid, balance),
                "overdue": _sum(cur_unpaid.filter(due_date__lt=today), balance),
                "overdue_invoices": cur_unpaid.filter(due_date__lt=today).count(),
                "collection_rate": rate(collected, invoiced),
            }
        )
    rows.sort(key=lambda row: row["invoiced"]["value"] + row["outstanding"], reverse=True)
    return rows


def revenue_series(invoices: QuerySet, payments: QuerySet, win: Window, currency: str | None):
    if currency is None:
        return []
    return merge_series(
        invoiced=series(
            invoices.filter(status__in=BILLED_STATUSES, currency_code=currency),
            "issued_at",
            win,
            total="total_minor",
        ),
        collected=series(
            settled_payments(payments).filter(currency_code=currency),
            "paid_on",
            win,
            total="amount_minor",
        ),
    )
